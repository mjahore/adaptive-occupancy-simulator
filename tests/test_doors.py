"""Door history follows real HA events without taking control of the home."""

import asyncio
import threading
from copy import deepcopy
from datetime import UTC, datetime
from types import SimpleNamespace

import pytest
from homeassistant.const import EVENT_HOMEASSISTANT_FINAL_WRITE
from homeassistant.core import CoreState, callback
from homeassistant.helpers import storage
from homeassistant.util.file import WriteError

from custom_components.adaptive_occupancy_simulator.doors import DOOR_EVENT_LIMIT, DoorActivity
from custom_components.adaptive_occupancy_simulator.model import Action, Frame
from custom_components.adaptive_occupancy_simulator.runtime import Runtime

FRONT = "binary_sensor.front_door"
BACK = "binary_sensor.back_door"
GARAGE = "cover.garage"


async def state(hass, entity, value, attributes=None):
    hass.states.async_set(entity, value, attributes)
    await hass.async_block_till_done()


async def select(runtime, *entities):
    await runtime.preferences.async_update(
        expected_revision=runtime.preferences.revision, door_sensors=list(entities)
    )
    await runtime.hass.async_block_till_done()


async def enable(runtime, *, dry_run=True):
    await runtime.set_dry_run(dry_run)
    await runtime.set_enabled(True)
    await runtime.hass.async_block_till_done()


def events(runtime):
    return runtime.door_activity.snapshot()["events"]


async def stored_events(runtime):
    reader = DoorActivity(runtime)
    await reader.async_load()
    return reader.snapshot()["events"]


@pytest.mark.parametrize("dry_run", [False, True])
@pytest.mark.parametrize("safety_pause", [False, True])
async def test_enabled_logs_reported_open_close_in_live_dry_run_and_pause(
    runtime, hass, dry_run, safety_pause
):
    await state(hass, FRONT, "off", {"device_class": "door", "friendly_name": "Front door"})
    await select(runtime, FRONT)
    await enable(runtime, dry_run=dry_run)
    if safety_pause:
        await state(hass, runtime.config["alarm"], "triggered")
        assert runtime.reason() and runtime.enabled
    before = datetime.now(UTC)
    await state(hass, FRONT, "on")
    await state(hass, FRONT, "off")
    after = datetime.now(UTC)
    journal = runtime.door_activity.snapshot()
    assert journal["logging"]
    assert [(item["entity"], item["state"], item["dry_run"]) for item in journal["events"]] == [
        (FRONT, "closed", dry_run),
        (FRONT, "open", dry_run),
    ]
    assert all(before <= datetime.fromisoformat(item["time"]) <= after for item in journal["events"])
    assert journal["sensors"][0]["state"] == "closed"


async def test_disabled_and_unselected_sensors_do_not_log(runtime, hass):
    await state(hass, FRONT, "off")
    await state(hass, BACK, "off")
    await select(runtime, FRONT)
    await state(hass, FRONT, "on")
    await state(hass, FRONT, "off")
    assert not events(runtime) and not runtime.door_activity.snapshot()["logging"]
    await enable(runtime)
    await state(hass, BACK, "on")
    await state(hass, BACK, "off")
    assert not events(runtime)


async def test_initial_unknown_reconnect_removal_and_attribute_changes_are_not_events(runtime, hass):
    await select(runtime, FRONT)
    await enable(runtime)
    await state(hass, FRONT, "off")  # First report is a baseline, not a closure.
    await state(hass, FRONT, "off", {"battery_level": 90})
    await state(hass, FRONT, "off", {"battery_level": 85})
    await state(hass, FRONT, "unknown")
    await state(hass, FRONT, "on")
    await state(hass, FRONT, "unavailable")
    await state(hass, FRONT, "off")
    hass.states.async_remove(FRONT)
    await hass.async_block_till_done()
    await state(hass, FRONT, "on")
    assert not events(runtime)
    await state(hass, FRONT, "off")
    assert [(item["entity"], item["state"]) for item in events(runtime)] == [(FRONT, "closed")]


async def test_cover_movement_logs_only_completed_open_and_close(runtime, hass):
    await state(hass, GARAGE, "closed", {"device_class": "garage", "current_position": 0})
    await select(runtime, GARAGE)
    await enable(runtime)
    await state(hass, GARAGE, "opening", {"current_position": 25})
    await state(hass, GARAGE, "opening", {"current_position": 60})
    assert not events(runtime)
    await state(hass, GARAGE, "open", {"current_position": 100})
    await state(hass, GARAGE, "closing", {"current_position": 50})
    assert [item["state"] for item in events(runtime)] == ["open"]
    await state(hass, GARAGE, "closed", {"current_position": 0})
    assert [item["state"] for item in events(runtime)] == ["closed", "open"]
    await state(hass, GARAGE, "opening")
    await state(hass, GARAGE, "closed")  # Aborted movement never reached open.
    assert [item["state"] for item in events(runtime)] == ["closed", "open"]
    await state(hass, GARAGE, "opening")
    await state(hass, GARAGE, "unavailable")
    await state(hass, GARAGE, "open")
    assert [item["state"] for item in events(runtime)] == ["closed", "open"]


async def test_enable_rebaselines_changes_that_happened_while_disabled(runtime, hass):
    await state(hass, FRONT, "off")
    await state(hass, GARAGE, "closed")
    await select(runtime, FRONT, GARAGE)
    await enable(runtime)
    await state(hass, FRONT, "on")
    await runtime.set_enabled(False)
    await state(hass, FRONT, "off")
    await state(hass, FRONT, "on")
    await state(hass, GARAGE, "opening")
    before = events(runtime)
    await runtime.set_enabled(True)
    await state(hass, GARAGE, "open")  # The movement began before enabling.
    assert events(runtime) == before
    await state(hass, FRONT, "off")
    await state(hass, GARAGE, "closed")
    assert [(item["entity"], item["state"]) for item in events(runtime)] == [
        (GARAGE, "closed"),
        (FRONT, "closed"),
        (FRONT, "open"),
    ]


async def test_selection_update_preserves_retained_cover_movement_and_stops_deselected_sensor(runtime, hass):
    await state(hass, GARAGE, "closed")
    await state(hass, FRONT, "on")
    await select(runtime, GARAGE)
    await enable(runtime)
    await state(hass, GARAGE, "opening")
    await select(runtime, GARAGE, FRONT)
    assert not events(runtime)  # Adding an already-open door creates no event.
    await state(hass, GARAGE, "open")
    await state(hass, FRONT, "off")
    await select(runtime, FRONT)
    await state(hass, GARAGE, "closed")
    assert [(item["entity"], item["state"]) for item in events(runtime)] == [
        (FRONT, "closed"),
        (GARAGE, "open"),
    ]
    await select(runtime)
    await state(hass, FRONT, "on")
    assert len(events(runtime)) == 2
    assert runtime.door_activity.snapshot()["sensors"] == []


async def test_bias_only_save_does_not_reset_cover_movement(runtime, hass):
    await state(hass, GARAGE, "closed")
    await select(runtime, GARAGE)
    await enable(runtime)
    await state(hass, GARAGE, "opening")
    await runtime.preferences.async_update(
        expected_revision=runtime.preferences.revision,
        light_biases={runtime.config["lights"][0]: 0.5},
    )
    await state(hass, GARAGE, "open")
    assert [(item["entity"], item["state"]) for item in events(runtime)] == [(GARAGE, "open")]


async def test_reselection_handles_real_queued_events_per_sensor(runtime, hass):
    """Nested HA events retain their fire times while selection changes."""
    await state(hass, FRONT, "off")
    await state(hass, BACK, "off")
    await select(runtime, FRONT)
    await enable(runtime)

    @callback
    def reconfigure(_event):
        # HA queues these state events until this callback returns. The front
        # door was already selected; the back door was not yet monitored.
        hass.states.async_set(FRONT, "on")
        hass.states.async_set(BACK, "on")
        runtime.door_activity.configure([FRONT, BACK])

    remove = hass.bus.async_listen_once("aos_test_reconfigure_doors", reconfigure)
    try:
        hass.bus.async_fire("aos_test_reconfigure_doors")
        await hass.async_block_till_done()
        assert [(item["entity"], item["state"]) for item in events(runtime)] == [(FRONT, "open")]
        await state(hass, BACK, "off")
        assert events(runtime)[0]["entity"] == BACK and events(runtime)[0]["state"] == "closed"
    finally:
        remove()


@pytest.mark.parametrize("person", ["person.resident_one", "person.resident_two"])
async def test_return_home_stops_door_logging_immediately(runtime, hass, person):
    await state(hass, FRONT, "off")
    await select(runtime, FRONT)
    await enable(runtime)
    await state(hass, FRONT, "on")
    await state(hass, person, "home")
    before = events(runtime)
    assert not runtime.enabled and not runtime.door_activity.snapshot()["logging"]
    await state(hass, FRONT, "off")
    assert events(runtime) == before


async def test_journal_is_bounded_newest_first_and_reloads_from_real_store(runtime, hass):
    await state(hass, FRONT, "off")
    await select(runtime, FRONT)
    await enable(runtime)
    reported = []
    for index in range(DOOR_EVENT_LIMIT + 5):
        opened = index % 2 == 0
        hass.states.async_set(FRONT, "on" if opened else "off")
        reported.append("open" if opened else "closed")
    await hass.async_block_till_done()
    journal = runtime.door_activity.snapshot()
    assert journal["limit"] == 500 and len(journal["events"]) == 500
    assert [item["state"] for item in journal["events"]] == list(reversed(reported[-500:]))
    stamps = [datetime.fromisoformat(item["time"]) for item in journal["events"]]
    assert all(left >= right for left, right in zip(stamps, stamps[1:], strict=False))
    assert await runtime.door_activity.async_flush()
    assert await stored_events(runtime) == journal["events"]


async def test_door_events_have_no_device_schedule_or_training_effects(runtime, hass):
    await state(hass, FRONT, "off")
    await select(runtime, FRONT)
    runtime.model = SimpleNamespace(ready=True, days=7)
    runtime.plan_day = runtime.now().astimezone(runtime.tz).date().isoformat()
    runtime.plan = [Action(int(runtime.now().timestamp()) + 600, "light.kitchen", True, "bootstrap")]
    await enable(runtime, dry_run=False)
    historical = Frame(int(runtime.now().timestamp()) - 86400, 1, 1000, 0, -10)
    await hass.async_add_executor_job(runtime.archive.write, [historical])
    calls = []
    for domain, services in (
        ("light", ("turn_on", "turn_off")),
        ("switch", ("turn_on", "turn_off")),
        ("cover", ("open_cover", "close_cover")),
    ):
        for service in services:
            hass.services.async_register(domain, service, lambda call: calls.append(call))
    before = deepcopy(runtime.snapshot())
    plan, model = list(runtime.plan), runtime.model
    sample = (runtime.sample, runtime.sample_known, runtime.sample_baseline_ok, runtime.tainted)
    archive = await hass.async_add_executor_job(runtime.archive.read)
    await state(hass, FRONT, "on")
    await state(hass, FRONT, "off")
    assert len(events(runtime)) == 2 and not calls
    assert runtime.snapshot() == before and runtime.plan == plan and runtime.model is model
    assert (runtime.sample, runtime.sample_known, runtime.sample_baseline_ok, runtime.tainted) == sample
    assert await hass.async_add_executor_job(runtime.archive.read) == archive
    assert all(hass.states.get(entity).state == "off" for entity in runtime.config["lights"])


async def test_event_during_slow_flush_is_retained_for_next_flush(runtime, hass, monkeypatch):
    await state(hass, FRONT, "off")
    await select(runtime, FRONT)
    await enable(runtime)
    await state(hass, FRONT, "on")
    entered, release = asyncio.Event(), asyncio.Event()
    original = runtime.door_activity.store.async_save

    async def slow_save(data):
        entered.set()
        await release.wait()
        await original(data)

    with monkeypatch.context() as patch:
        patch.setattr(runtime.door_activity.store, "async_save", slow_save)
        task = asyncio.create_task(runtime.door_activity.async_flush())
        try:
            await entered.wait()
            await state(hass, FRONT, "off")
            release.set()
            assert await task
        finally:
            release.set()
            await asyncio.gather(task, return_exceptions=True)
    assert await runtime.door_activity.async_flush()
    assert await stored_events(runtime) == events(runtime)
    assert len(events(runtime)) == 2


async def test_cancelled_flush_can_be_retried_without_losing_event(runtime, hass, monkeypatch):
    await state(hass, FRONT, "off")
    await select(runtime, FRONT)
    await enable(runtime)
    await state(hass, FRONT, "on")
    entered = asyncio.Event()

    async def blocked_save(_data):
        entered.set()
        await asyncio.Event().wait()

    with monkeypatch.context() as patch:
        patch.setattr(runtime.door_activity.store, "async_save", blocked_save)
        task = asyncio.create_task(runtime.door_activity.async_flush())
        await entered.wait()
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
    assert await runtime.door_activity.async_flush()
    assert await stored_events(runtime) == events(runtime)
    assert len(events(runtime)) == 1 and not runtime.error


async def test_actual_store_write_failure_is_reported_and_recoverable(runtime, hass, monkeypatch):
    await state(hass, FRONT, "off")
    await select(runtime, FRONT)
    await enable(runtime)
    await state(hass, FRONT, "on")
    assert await runtime.door_activity.async_flush()
    saved = await stored_events(runtime)
    await state(hass, FRONT, "off")
    original = storage.write_utf8_file_atomic

    def fail_journal(path, *args, **kwargs):
        if path == runtime.door_activity.store.path:
            raise WriteError("disk full")
        return original(path, *args, **kwargs)

    with monkeypatch.context() as patch:
        patch.setattr(storage, "write_utf8_file_atomic", fail_journal)
        assert not await runtime.door_activity.async_flush()
        assert runtime.door_activity.snapshot()["error"]
        assert len(events(runtime)) == 2
        assert await stored_events(runtime) == saved
        assert runtime.enabled and not runtime.error
    # A retry without a new door event must persist the previously failed data.
    assert await runtime.door_activity.async_flush()
    assert not runtime.door_activity.snapshot()["error"]
    assert await stored_events(runtime) == events(runtime)


async def test_invalid_saved_journal_keeps_session_events_without_overwriting_original(runtime, hass):
    await state(hass, FRONT, "off")
    await select(runtime, FRONT)
    invalid = {"events": "invalid saved data"}
    await runtime.door_activity.store.async_save(invalid)
    runtime.door_activity.stop()
    runtime.door_activity = DoorActivity(runtime)
    await runtime.door_activity.async_load()
    runtime.door_activity.configure([FRONT])
    await enable(runtime)
    await state(hass, FRONT, "on")
    assert len(events(runtime)) == 1
    assert runtime.door_activity.snapshot()["error"] and not runtime.error
    await runtime.door_activity.async_flush()
    reader = storage.Store(hass, 1, runtime.door_activity.store.key, read_only=True)
    assert await reader.async_load() == invalid


async def test_runtime_shutdown_flushes_journal_and_reload_rebaselines(runtime, hass):
    await state(hass, FRONT, "off")
    await select(runtime, FRONT)
    await enable(runtime)
    await state(hass, FRONT, "on")
    saved = events(runtime)
    await runtime.shutdown()
    assert await stored_events(runtime) == saved
    await state(hass, FRONT, "off")
    assert events(runtime) == saved
    restored = Runtime(hass, runtime.entry)
    try:
        await restored.initialize()
        assert events(restored) == saved
        assert [row["id"] for row in restored.door_activity.snapshot()["sensors"]] == [FRONT]
        await state(hass, FRONT, "on")
        assert len(events(restored)) == 2 and events(restored)[0]["state"] == "open"
    finally:
        await restored.shutdown()


async def test_shutdown_waits_for_actual_inflight_write_before_saving_newer_events(
    runtime, hass, monkeypatch
):
    await state(hass, FRONT, "off")
    await select(runtime, FRONT)
    await enable(runtime)
    entered, release = asyncio.Event(), threading.Event()
    original = storage.write_utf8_file_atomic
    writes = 0

    def blocked_first_write(path, *args, **kwargs):
        nonlocal writes
        if path == runtime.door_activity.store.path:
            writes += 1
            if writes == 1:
                hass.loop.call_soon_threadsafe(entered.set)
                if not release.wait(5):
                    raise WriteError("test write gate timed out")
        return original(path, *args, **kwargs)

    with monkeypatch.context() as patch:
        patch.setattr(storage, "write_utf8_file_atomic", blocked_first_write)
        task = None
        try:
            await state(hass, FRONT, "on")
            # Wait for the journal's normal debounce worker to reach a real
            # filesystem write, not just a cancellable async service mock.
            async with asyncio.timeout(3):
                await entered.wait()
            await state(hass, FRONT, "off")
            task = asyncio.create_task(runtime.shutdown())
            await asyncio.sleep(0.02)
            assert not task.done()
            release.set()
            async with asyncio.timeout(3):
                await task
        finally:
            release.set()
            if task is not None:
                await asyncio.gather(task, return_exceptions=True)
    restored = await stored_events(runtime)
    assert [item["state"] for item in restored] == ["closed", "open"]
    assert restored == events(runtime)
    assert not runtime.door_activity.snapshot()["error"]


async def test_ha_stopping_flush_is_written_at_final_write(runtime, hass, monkeypatch):
    await state(hass, FRONT, "off")
    await select(runtime, FRONT)
    await enable(runtime)
    await state(hass, FRONT, "on")
    saved = events(runtime)
    with monkeypatch.context() as patch:
        patch.setattr(hass, "state", CoreState.stopping)
        await runtime.shutdown()
        hass.bus.async_fire(EVENT_HOMEASSISTANT_FINAL_WRITE)
        await hass.async_block_till_done()
        assert await stored_events(runtime) == saved
        assert not runtime.door_activity.snapshot()["error"]


async def test_shutdown_write_failure_does_not_become_a_lighting_failure(runtime, hass, monkeypatch):
    await state(hass, FRONT, "off")
    await select(runtime, FRONT)
    await enable(runtime)
    await state(hass, FRONT, "on")
    original = storage.write_utf8_file_atomic

    def fail_journal(path, *args, **kwargs):
        if path == runtime.door_activity.store.path:
            raise WriteError("disk full")
        return original(path, *args, **kwargs)

    with monkeypatch.context() as patch:
        patch.setattr(storage, "write_utf8_file_atomic", fail_journal)
        await runtime.shutdown()
    assert runtime.closed and not runtime.error
    assert runtime.door_activity.snapshot()["error"]
    assert len(events(runtime)) == 1
    assert await stored_events(runtime) == []
