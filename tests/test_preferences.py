"""Persistent stochastic preferences never become device authorization."""

import asyncio
import threading
from types import SimpleNamespace

import pytest
from homeassistant.core import CoreState
from homeassistant.util.file import WriteError

from custom_components.adaptive_occupancy_simulator.model import Action
from custom_components.adaptive_occupancy_simulator.preferences import (
    DashboardPreferences,
    PreferencesConflict,
    default_phone_settings,
)
from custom_components.adaptive_occupancy_simulator.runtime import Runtime


async def test_save_preserves_live_plan_learning_and_authorization(runtime, hass):
    runtime.enabled = True
    runtime.dry_run = False
    runtime.model = SimpleNamespace(ready=True)
    runtime.plan = [Action(int(runtime.now().timestamp()) + 3600, "light.kitchen", True, "bootstrap")]
    runtime.plan_day = runtime.now().astimezone(runtime.tz).date().isoformat()
    runtime.cursor = 1
    runtime.visual_cache = ("old preview",)
    before = runtime.snapshot()
    model, plan, generation = runtime.model, runtime.plan, runtime.generation
    frames = await hass.async_add_executor_job(runtime.archive.read)
    calls = []
    for domain in ("light", "switch", "cover", "lock"):
        hass.services.async_register(domain, "turn_on", lambda call: calls.append(call))
    saved = await runtime.preferences.async_update(
        expected_revision=0,
        light_biases={"light.kitchen": 0.7, "light.living_room": -0.4},
        door_sensors=["binary_sensor.front_door"],
    )
    assert saved["revision"] == 1
    assert runtime.snapshot() == before
    assert runtime.model is model and runtime.plan is plan
    assert runtime.generation == generation
    assert await hass.async_add_executor_job(runtime.archive.read) == frames
    assert runtime.visual_cache is None
    assert not calls
    assert runtime.plan_light_biases == {}


async def test_preferences_restore_by_entity_and_zero_is_neutral(runtime, hass):
    prefs = runtime.preferences
    assert prefs.snapshot()["light_biases"] == {"light.kitchen": 0.0, "light.living_room": 0.0}
    assert not prefs.door_sensors
    unchanged = await prefs.async_update(expected_revision=0, light_biases={"light.kitchen": 0.0})
    assert unchanged["revision"] == 0
    await prefs.async_update(
        expected_revision=0,
        light_biases={"light.kitchen": 0.6, "light.living_room": -0.3},
        door_sensors=["cover.unavailable_garage"],
    )
    new_config = {**runtime.config, "lights": ["light.living_room", "light.new_lamp"]}
    replacement = SimpleNamespace(hass=hass, entry=runtime.entry, config=new_config)
    restored = DashboardPreferences(replacement)
    await restored.async_load()
    assert restored.snapshot() == {
        "revision": 1,
        "light_biases": {"light.living_room": -0.3, "light.new_lamp": 0.0},
        "door_sensors": ["cover.unavailable_garage"],
        "phone_status": default_phone_settings(),
        "phone_error": "",
        "error": "",
    }
    await prefs.async_update(expected_revision=1, light_biases={"light.kitchen": 0.0})
    assert prefs.light_biases == {"light.living_room": -0.3}
    assert prefs.door_sensors == ["cover.unavailable_garage"]


@pytest.mark.parametrize("value", [True, "0.5", None, float("nan"), float("inf"), -1.1, 1.1, 10**500])
async def test_rejects_invalid_bias_before_any_write(runtime, value):
    before = runtime.preferences.snapshot()
    with pytest.raises(ValueError):
        await runtime.preferences.async_update(expected_revision=0, light_biases={"light.kitchen": value})
    assert runtime.preferences.snapshot() == before
    assert await runtime.preferences.store.async_load() is None


@pytest.mark.parametrize(
    "update",
    [
        {"light_biases": {"light.unconfigured": 0.5}},
        {"door_sensors": ["light.kitchen"]},
        {"door_sensors": ["binary_sensor.door", "binary_sensor.door"]},
        {"door_sensors": ["binary_sensor.bad/path"]},
        {"door_sensors": [f"binary_sensor.door_{i}" for i in range(49)]},
        {},
    ],
)
async def test_invalid_selection_cannot_partially_apply(runtime, update):
    before = runtime.preferences.snapshot()
    with pytest.raises(ValueError):
        await runtime.preferences.async_update(expected_revision=0, **update)
    assert runtime.preferences.snapshot() == before


async def test_stale_revision_does_not_overwrite_another_dashboard(runtime):
    prefs = runtime.preferences
    await prefs.async_update(expected_revision=0, light_biases={"light.kitchen": 0.5})
    with pytest.raises(PreferencesConflict):
        await prefs.async_update(expected_revision=0, door_sensors=["binary_sensor.door"])
    with pytest.raises(PreferencesConflict):
        await prefs.async_update(expected_revision=True, door_sensors=[])
    assert prefs.light_biases == {"light.kitchen": 0.5}
    assert prefs.door_sensors == []
    await prefs.async_update(expected_revision=1, door_sensors=["binary_sensor.door"])
    assert prefs.light_biases == {"light.kitchen": 0.5}
    assert prefs.revision == 2


async def test_real_store_write_failure_keeps_previous_preferences(runtime, monkeypatch):
    prefs = runtime.preferences
    await prefs.async_update(expected_revision=0, light_biases={"light.kitchen": 0.4})
    before = prefs.snapshot()

    def disk_full(*args, **kwargs):
        raise WriteError("simulated full disk")

    with monkeypatch.context() as context:
        context.setattr("homeassistant.helpers.storage.write_utf8_file_atomic", disk_full)
        with pytest.raises(OSError, match="did not match"):
            await prefs.async_update(
                expected_revision=1, light_biases={"light.kitchen": 0.9}, door_sensors=["cover.garage"]
            )
    assert prefs.snapshot() == before
    assert runtime.door_activity.selected == []
    assert runtime.error == ""
    reloaded = DashboardPreferences(runtime)
    await reloaded.async_load()
    assert reloaded.snapshot() == before


async def test_bad_optional_preferences_do_not_fail_lighting(runtime):
    await runtime.preferences.store.async_save({"revision": 3, "light_biases": {"light.kitchen": "bad"}})
    loaded = DashboardPreferences(runtime)
    await loaded.async_load()
    assert loaded.error and loaded.light_biases == {} and loaded.door_sensors == []
    assert runtime.error == ""


async def test_generation_captures_preferences_and_restores_plan_metadata(runtime, hass):
    await runtime.preferences.async_update(expected_revision=0, light_biases={"light.kitchen": 0.4})
    runtime.model = SimpleNamespace(ready=True)
    entered, release = asyncio.Event(), threading.Event()
    observed = []
    future = int(runtime.now().timestamp()) + 3600

    def generate(day, seed, light_biases):
        observed.append(light_biases)
        hass.loop.call_soon_threadsafe(entered.set)
        assert release.wait(5)
        return [Action(future, "light.kitchen", True, "bootstrap")]

    runtime._make_plan = generate
    task = asyncio.create_task(runtime.generate_plan())
    try:
        await asyncio.wait_for(entered.wait(), 5)
        await runtime.preferences.async_update(expected_revision=1, light_biases={"light.kitchen": -0.8})
    finally:
        release.set()
        await task
    assert observed == [{"light.kitchen": 0.4}]
    assert runtime.plan_light_biases == {"light.kitchen": 0.4}
    assert runtime.preferences.light_biases == {"light.kitchen": -0.8}
    plan, fingerprint = runtime.plan.copy(), runtime.fingerprint
    await runtime.shutdown()
    restored = Runtime(hass, runtime.entry)
    await restored.initialize()
    try:
        assert restored.fingerprint == fingerprint
        assert restored.plan == plan
        assert restored.plan_light_biases == {"light.kitchen": 0.4}
        assert restored.preferences.light_biases == {"light.kitchen": -0.8}
    finally:
        await restored.shutdown()


async def test_pre_feature_saved_plan_restores_as_baseline(runtime, hass):
    runtime.plan_day = runtime.now().astimezone(runtime.tz).date().isoformat()
    plan = [Action(int(runtime.now().timestamp()) + 3600, "light.kitchen", True, "bootstrap")]
    await runtime.plan_store.async_save(
        {
            "fingerprint": runtime.fingerprint,
            "seed": runtime.seed,
            "day": runtime.plan_day,
            "actions": [action.as_dict() for action in plan],
        }
    )
    await runtime.shutdown()
    restored = Runtime(hass, runtime.entry)
    await restored.initialize()
    try:
        assert restored.plan == plan
        assert restored.plan_light_biases == {}
        assert restored.preferences.revision == 0
    finally:
        await restored.shutdown()


async def test_shutdown_waits_for_preference_save_without_new_watchers(runtime, monkeypatch):
    entered, resume = asyncio.Event(), asyncio.Event()
    original = runtime.preferences.store.async_save

    async def slow_save(data):
        entered.set()
        await resume.wait()
        await original(data)

    monkeypatch.setattr(runtime.preferences.store, "async_save", slow_save)
    save = asyncio.create_task(
        runtime.preferences.async_update(expected_revision=0, door_sensors=["binary_sensor.front_door"])
    )
    await asyncio.wait_for(entered.wait(), 5)
    close = asyncio.create_task(runtime.shutdown())
    await asyncio.sleep(0)
    assert runtime.closed and not close.done()
    resume.set()
    with pytest.raises(RuntimeError, match="reloaded"):
        await save
    await close
    assert runtime.door_activity.unsubscribe is None
    loaded = DashboardPreferences(runtime)
    await loaded.async_load()
    assert loaded.door_sensors == ["binary_sensor.front_door"]


async def test_no_new_preference_save_during_ha_shutdown(runtime, hass):
    previous = hass.state
    hass.state = CoreState.stopping
    try:
        with pytest.raises(RuntimeError):
            await runtime.preferences.async_update(expected_revision=0, light_biases={"light.kitchen": 0.3})
    finally:
        hass.state = previous
    assert runtime.preferences.revision == 0


async def test_phone_preferences_persist_without_changing_lighting(runtime):
    before = runtime.snapshot()
    phone = {
        "enabled": True,
        "targets": ["notify.mobile_app_test_iphone", "notify.mobile_app_test_android"],
        "dashboard_path": "/dashboard-aos/activity",
        "countdown": False,
    }
    await runtime.preferences.async_update(expected_revision=0, phone_status=phone)
    assert runtime.snapshot() == before
    assert runtime.plan == [] and runtime.model is None
    restored = DashboardPreferences(runtime)
    await restored.async_load()
    assert restored.phone_status == phone
    await runtime.preferences.async_update(expected_revision=1, light_biases={"light.kitchen": 0.3})
    await runtime.preferences.async_update(expected_revision=2, door_sensors=["binary_sensor.front_door"])
    assert runtime.preferences.phone_status == phone
    with pytest.raises(PreferencesConflict):
        await runtime.preferences.async_update(expected_revision=1, phone_status=default_phone_settings())


async def test_old_preferences_upgrade_with_phone_opted_out(runtime):
    await runtime.preferences.store.async_save(
        {"revision": 7, "light_biases": {"light.kitchen": 0.5}, "door_sensors": ["cover.garage"]}
    )
    restored = DashboardPreferences(runtime)
    await restored.async_load()
    assert restored.revision == 7
    assert restored.phone_status == default_phone_settings()
    assert restored.light_biases == {"light.kitchen": 0.5}
    assert restored.door_sensors == ["cover.garage"]
    assert not restored.error and not restored.phone_error


async def test_invalid_stored_phone_settings_preserve_existing_preferences(runtime):
    runtime.preferences.phone_status = {
        **default_phone_settings(),
        "enabled": True,
        "targets": ["notify.mobile_app_previous_phone"],
    }
    await runtime.preferences.store.async_save(
        {
            "revision": 4,
            "light_biases": {"light.kitchen": 0.5},
            "door_sensors": ["cover.garage"],
            "phone_status": {**default_phone_settings(), "enabled": True, "targets": ["notify.notify"]},
        }
    )
    await runtime.preferences.async_load()
    assert runtime.preferences.light_biases == {"light.kitchen": 0.5}
    assert runtime.preferences.door_sensors == ["cover.garage"]
    assert runtime.preferences.phone_status == default_phone_settings()
    assert runtime.preferences.phone_error and not runtime.preferences.error
    assert runtime.error == ""
    await runtime.preferences.async_update(expected_revision=4, phone_status=default_phone_settings())
    assert runtime.preferences.revision == 5 and not runtime.preferences.phone_error


async def test_failed_preferences_reload_cannot_keep_an_earlier_phone_opt_in(runtime):
    runtime.preferences.phone_status = {
        **default_phone_settings(),
        "enabled": True,
        "targets": ["notify.mobile_app_previous_phone"],
    }
    await runtime.preferences.store.async_save({"revision": "invalid"})
    await runtime.preferences.async_load()
    assert runtime.preferences.phone_status == default_phone_settings()
    assert runtime.preferences.error
    assert not runtime.error


@pytest.mark.parametrize(
    "change",
    [
        {"enabled": 1},
        {"countdown": "false"},
        {"enabled": True},
        {"targets": "notify.mobile_app_phone"},
        {"targets": ["notify.notify"]},
        {"targets": ["notify.send_message"]},
        {"targets": ["light.mobile_app_phone"]},
        {"targets": ["notify.mobile_app_a", "notify.mobile_app_a"]},
        {"targets": [f"notify.mobile_app_phone_{i}" for i in range(5)]},
        {"dashboard_path": "https://example.com"},
        {"dashboard_path": "//example.com"},
        {"dashboard_path": "/dashboard-aos?token=private"},
        {"dashboard_path": "/dashboard-aos#secret"},
        {"dashboard_path": "/%2fexample.com"},
        {"dashboard_path": "/dashboard-aos/../config"},
        {"dashboard_path": "/dashboard-aos\\example"},
        {"dashboard_path": "/" + "a" * 256},
        {"arbitrary_action": "light.turn_on"},
    ],
)
async def test_invalid_phone_preferences_do_not_write_or_change_other_fields(runtime, change):
    before = runtime.preferences.snapshot()
    with pytest.raises(ValueError):
        await runtime.preferences.async_update(
            expected_revision=0,
            light_biases={"light.kitchen": 0.8},
            phone_status={**default_phone_settings(), **change},
        )
    assert runtime.preferences.snapshot() == before
    assert await runtime.preferences.store.async_load() is None


async def test_phone_opt_in_cannot_apply_after_swallowed_store_failure(runtime, monkeypatch):
    before = runtime.preferences.snapshot()

    def disk_full(*args, **kwargs):
        raise WriteError("simulated full disk")

    with monkeypatch.context() as patch:
        patch.setattr("homeassistant.helpers.storage.write_utf8_file_atomic", disk_full)
        with pytest.raises(OSError):
            await runtime.preferences.async_update(
                expected_revision=0,
                phone_status={
                    **default_phone_settings(),
                    "enabled": True,
                    "targets": ["notify.mobile_app_test_phone"],
                },
            )
    assert runtime.preferences.snapshot() == before
    assert runtime.error == ""
