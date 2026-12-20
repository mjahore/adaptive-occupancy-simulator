"""Phone requests use fake HA notify services; no transport reaches a device."""

import asyncio
import json
import threading
from copy import deepcopy
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

import pytest
from homeassistant.components.notify.const import NOTIFY_SERVICE_SCHEMA
from homeassistant.const import EVENT_HOMEASSISTANT_STOP
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import storage
from homeassistant.util.file import WriteError

from custom_components.adaptive_occupancy_simulator import phone_status
from custom_components.adaptive_occupancy_simulator.model import Action
from custom_components.adaptive_occupancy_simulator.phone_status import PhoneStatus, activity_windows

PHONE = "notify.mobile_app_test_phone"
OTHER = "notify.mobile_app_other_phone"


@pytest.fixture(autouse=True)
def short_phone_intervals(monkeypatch):
    monkeypatch.setattr(phone_status, "COALESCE_SECONDS", 0.01)
    monkeypatch.setattr(phone_status, "MIN_UPDATE_SECONDS", 0.08)
    monkeypatch.setattr(phone_status, "REQUEST_TIMEOUT", 0.08)
    monkeypatch.setattr(phone_status, "FAILURE_COOLDOWN_SECONDS", 0.18)


def live(runtime):
    runtime.enabled = True
    runtime.dry_run = False
    runtime.model = SimpleNamespace(ready=True, days=7)
    runtime.plan_day = runtime.now().astimezone(runtime.tz).date().isoformat()
    now = int(runtime.now().timestamp())
    runtime.plan = [
        Action(now + 60, "light.kitchen", True, "bootstrap"),
        Action(now + 600, "light.kitchen", False, "bootstrap"),
    ]
    runtime.cursor = 0


async def configure(runtime, *, targets=(PHONE,), enabled=True, countdown=False):
    await runtime.preferences.async_update(
        expected_revision=runtime.preferences.revision,
        phone_status={
            "enabled": enabled,
            "targets": list(targets),
            "dashboard_path": "/aos/overview",
            "countdown": countdown,
        },
    )


def register(hass, calls, *, target=PHONE, handler=None):
    async def record(call):
        calls.append((f"notify.{call.service}", deepcopy(dict(call.data))))
        if handler:
            await handler(call)

    hass.services.async_register("notify", target.partition(".")[2], record, schema=NOTIFY_SERVICE_SCHEMA)


def normal(calls):
    return [item for item in calls if item[1]["message"] != "clear_notification"]


def clears(calls):
    return [item for item in calls if item[1]["message"] == "clear_notification"]


async def eventually(predicate, timeout=2):
    async with asyncio.timeout(timeout):
        while not predicate():
            await asyncio.sleep(0.002)


async def completed(runtime, target=PHONE):
    await eventually(
        lambda: any(
            row["id"] == target and row["last_completed"]
            for row in runtime.phone_status.snapshot()["targets"]
        )
    )
    await asyncio.sleep(0.01)  # let the confirmed ledger write finish


def test_windows_merge_before_cap_and_ignore_already_off_initial_commands():
    hour = 3600
    plan = [Action(0, "light.a", False, "bootstrap")]
    for start in (hour, 4 * hour, 7 * hour):
        plan.extend(
            [
                Action(start, "light.a", True, "bootstrap"),
                Action(start + 2 * hour, "light.a", False, "bootstrap"),
            ]
        )
    windows = activity_windows(plan, ["light.a"], 180)
    assert windows == [{"start": -900, "end": 24300}]
    # The midnight OFF joins a genuinely active group only because its gap to
    # the first ON is <=90 minutes. Alone it does not create a window.
    assert activity_windows(plan[:1], ["light.a"], 180) == []
    assert activity_windows(plan[:1], ["light.a"], 180, reported_on=["light.a"]) == [
        {"start": -900, "end": 600}
    ]
    assert activity_windows([Action(5 * hour, "light.a", True, "bootstrap")], ["light.a"], 60) == [
        {"start": 5 * hour - 900, "end": 6 * hour + 600}
    ]


async def test_default_opt_out_discovery_and_read_only_preview(runtime, hass):
    live(runtime)
    calls = []
    register(hass, calls)
    hass.services.async_register("notify", "notify", lambda call: calls.append(call))
    hass.services.async_register("notify", "send_message", lambda call: calls.append(call))
    for _ in range(10):
        snapshot = runtime.phone_status.snapshot()
        runtime.publish()
    assert snapshot["preview"]["next_action"]["planned"]
    assert snapshot["preview"]["timezone"] == "America/New_York"
    assert not snapshot["enabled"] and not snapshot["eligible"]
    assert [row["id"] for row in runtime.phone_status.candidates()] == [PHONE]
    await asyncio.sleep(0.04)
    assert not calls


@pytest.mark.parametrize("dry_run,paused", [(False, False), (True, False), (False, True)])
async def test_valid_quiet_same_tag_payload_and_safe_countdown(runtime, hass, dry_run, paused):
    live(runtime)
    runtime.dry_run = dry_run
    runtime.error = "maintenance" if paused else ""
    calls = []
    register(hass, calls)
    await configure(runtime, countdown=True)
    await completed(runtime)
    target, payload = normal(calls)[0]
    assert target == PHONE and payload["title"] == "AOS · Lighting status"
    assert "Next planned:" in payload["message"] and "America/New_York" in payload["message"]
    assert "reported on" in payload["message"]
    data = payload["data"]
    assert data["live_update"] is True and data["tag"] == "aos_status_test_entry"
    assert data["url"] == data["clickAction"] == "/aos/overview"
    assert data["channel"] == "AOS status" and data["importance"] == "low"
    assert data["silent"] is True and data["alert_once"] is True
    assert data["critical_text"] == ("Paused" if paused else "Dry run" if dry_run else "0 on")
    assert "actions" not in data and "target" not in payload
    if not dry_run and not paused:
        assert data["chronometer"] is True
        assert data["when"] == runtime.plan[0].ts and data["when_relative"] is False
    else:
        assert "chronometer" not in data and "when" not in data
        assert "no light commands" in payload["message"] or "paused" in payload["message"].lower()
    assert all(person not in json.dumps(payload) for person in runtime.config["persons"])


async def test_future_action_is_found_after_past_cursor_while_paused(runtime):
    live(runtime)
    runtime.error = "paused"
    past = Action(int(runtime.now().timestamp()) - 60, "light.kitchen", False, "bootstrap")
    runtime.plan = [past, *runtime.plan]
    preview = runtime.phone_status.snapshot()["preview"]
    assert preview["next_action"]["time"] == runtime.plan[1].ts
    assert "cursor" not in preview["message"] and "paused" in preview["message"].lower()


async def test_bursts_coalesce_deduplicate_and_throttle_latest_status(runtime, hass):
    live(runtime)
    calls = []
    register(hass, calls)
    await configure(runtime)
    for _ in range(20):
        runtime.publish()
    hass.states.async_set("light.kitchen", "on")
    hass.states.async_set("light.living_room", "on")
    await completed(runtime)
    assert len(normal(calls)) == 1
    assert "2 of 2 lights reported on" in normal(calls)[0][1]["message"]
    for _ in range(20):
        runtime.publish()
    await asyncio.sleep(0.1)
    assert len(normal(calls)) == 1
    hass.states.async_set("light.living_room", "off")
    await eventually(lambda: len(normal(calls)) == 2)
    hass.states.async_set("light.kitchen", "off")
    await asyncio.sleep(0.025)
    assert len(normal(calls)) == 2
    await eventually(lambda: len(normal(calls)) == 3)
    assert "0 of 2 lights reported on" in normal(calls)[-1][1]["message"]


@pytest.mark.parametrize("stop", ["stop", "person.resident_one", "person.resident_two", "opt_out"])
async def test_stop_return_and_opt_out_clear_without_late_updates(runtime, hass, stop):
    live(runtime)
    calls = []
    register(hass, calls)
    await configure(runtime)
    await completed(runtime)
    hass.states.async_set("light.kitchen", "on")  # a throttled update is now pending
    if stop == "stop":
        await runtime.set_enabled(False)
    elif stop == "opt_out":
        await configure(runtime, enabled=False)
    else:
        hass.states.async_set(stop, "home")
    await eventually(lambda: len(clears(calls)) == 1)
    await asyncio.sleep(0.12)
    assert len(normal(calls)) == 1
    assert clears(calls)[0][1] == {"message": "clear_notification", "data": {"tag": "aos_status_test_entry"}}


async def test_target_change_clears_old_target_before_new_status(runtime, hass):
    live(runtime)
    calls = []
    register(hass, calls)
    register(hass, calls, target=OTHER)
    await configure(runtime)
    await completed(runtime)
    await configure(runtime, targets=(OTHER,))
    await completed(runtime, OTHER)
    assert [(target, payload["message"] == "clear_notification") for target, payload in calls] == [
        (PHONE, False),
        (PHONE, True),
        (OTHER, False),
    ]


async def test_readded_target_is_not_cleared_after_waiting_for_another_phone(runtime, hass, monkeypatch):
    live(runtime)
    monkeypatch.setattr(phone_status, "REQUEST_TIMEOUT", 1)
    entered, release = asyncio.Event(), asyncio.Event()
    calls = []

    async def hold_clear(call):
        if call.data["message"] == "clear_notification":
            entered.set()
            await release.wait()

    register(hass, calls)
    register(hass, calls, target=OTHER, handler=hold_clear)
    await configure(runtime, targets=(PHONE, OTHER))
    await completed(runtime)
    await completed(runtime, OTHER)
    await configure(runtime, targets=(), enabled=False)
    try:
        await asyncio.wait_for(entered.wait(), 2)
        await configure(runtime, targets=(PHONE,))
    finally:
        release.set()
    await eventually(lambda: all(row["id"] != OTHER for row in runtime.phone_status.snapshot()["targets"]))
    await asyncio.sleep(0.1)
    assert [target for target, _ in clears(calls)] == [OTHER]
    assert len([item for item in normal(calls) if item[0] == PHONE]) == 1


async def test_close_waits_for_inflight_update_before_clear(runtime, hass, monkeypatch):
    live(runtime)
    monkeypatch.setattr(phone_status, "REQUEST_TIMEOUT", 1)
    entered, release = asyncio.Event(), asyncio.Event()
    calls = []

    async def slow(call):
        if call.data["message"] != "clear_notification":
            entered.set()
            await release.wait()

    register(hass, calls, handler=slow)
    await configure(runtime)
    await asyncio.wait_for(entered.wait(), 2)
    close = asyncio.create_task(runtime.phone_status.async_close())
    try:
        await asyncio.sleep(0.02)
        assert not close.done() and not clears(calls)
    finally:
        release.set()
        await close
    assert [payload["message"] == "clear_notification" for _, payload in calls] == [False, True]
    runtime.publish()
    await asyncio.sleep(0.03)
    assert len(calls) == 2


@pytest.mark.parametrize("failure", ["exception", "timeout"])
async def test_notification_failure_is_isolated_and_cools_down(runtime, hass, failure):
    live(runtime)
    calls = []

    async def fail(call):
        if call.data["message"] == "clear_notification":
            return
        if failure == "timeout":
            await asyncio.Event().wait()
        raise HomeAssistantError("simulated phone failure")

    register(hass, calls, handler=fail)
    before, model, plan = deepcopy(runtime.snapshot()), runtime.model, list(runtime.plan)
    archive = await hass.async_add_executor_job(runtime.archive.read)
    await configure(runtime)
    await eventually(lambda: runtime.phone_status.snapshot()["targets"][0]["error"])
    assert len(normal(calls)) == 1
    assert runtime.snapshot() == before and runtime.model is model and runtime.plan == plan
    assert await hass.async_add_executor_job(runtime.archive.read) == archive
    assert runtime.error == "" and runtime.status == "simulating"
    for _ in range(10):
        runtime.publish()
    await asyncio.sleep(0.04)
    assert len(normal(calls)) == 1
    await configure(runtime, enabled=False)
    await eventually(lambda: len(clears(calls)) == 1)


async def test_slow_phone_does_not_block_lighting(runtime, hass, monkeypatch):
    live(runtime)
    monkeypatch.setattr(phone_status, "REQUEST_TIMEOUT", 1)
    entered, release = asyncio.Event(), asyncio.Event()
    calls, light_calls = [], []

    async def slow(call):
        if call.data["message"] != "clear_notification":
            entered.set()
            await release.wait()

    async def light(call):
        light_calls.append(call)
        hass.states.async_set(call.data["entity_id"], "on", context=call.context)

    register(hass, calls, handler=slow)
    hass.services.async_register("light", "turn_on", light)
    await configure(runtime)
    try:
        await asyncio.wait_for(entered.wait(), 2)
        await runtime.dispatch(
            Action(int(runtime.now().timestamp()), "light.kitchen", True, "bootstrap"), runtime.generation
        )
        await runtime.executor.wait_idle()
        assert len(light_calls) == 1 and hass.states.get("light.kitchen").state == "on"
        assert not runtime.error
    finally:
        release.set()


async def test_missing_service_retries_after_registration_without_hammering(runtime, hass):
    live(runtime)
    calls = []
    await configure(runtime)
    await eventually(lambda: runtime.phone_status.snapshot()["targets"][0]["error"])
    assert runtime.phone_status.snapshot()["targets"][0]["requests_today"] == 0
    register(hass, calls)
    await completed(runtime)
    assert len(normal(calls)) == 1 and not runtime.error


async def test_uncertain_changed_request_invalidates_old_success_signature(runtime, hass):
    live(runtime)
    calls = []

    async def fail_b(call):
        if "1 of 2 lights reported on" in call.data["message"]:
            raise HomeAssistantError("may already have reached phone")

    register(hass, calls, handler=fail_b)
    await configure(runtime)
    await completed(runtime)
    hass.states.async_set("light.kitchen", "on")
    await eventually(lambda: len(normal(calls)) == 2)
    await eventually(lambda: runtime.phone_status.snapshot()["targets"][0]["error"])
    hass.states.async_set("light.kitchen", "off")
    await eventually(lambda: len(normal(calls)) == 3)
    assert normal(calls)[0][1] == normal(calls)[2][1]


async def test_daily_budget_limits_normal_updates_but_never_clear(runtime, hass, monkeypatch):
    live(runtime)
    monkeypatch.setattr(phone_status, "DAILY_REQUEST_LIMIT", 2)
    calls = []
    register(hass, calls)
    await configure(runtime)
    await completed(runtime)
    hass.states.async_set("light.kitchen", "on")
    await eventually(lambda: len(normal(calls)) == 2)
    hass.states.async_set("light.living_room", "on")
    await asyncio.sleep(0.13)
    assert len(normal(calls)) == 2
    assert runtime.phone_status.snapshot()["targets"][0]["requests_today"] == 2
    await configure(runtime, enabled=False)
    await eventually(lambda: len(clears(calls)) == 1)


async def test_utc_midnight_during_reservation_requires_new_day_budget(runtime, hass, monkeypatch):
    await runtime.phone_status.async_close()
    clock = [datetime(2026, 10, 8, 23, 59, 59, tzinfo=UTC)]
    monkeypatch.setattr(runtime, "now", lambda: clock[0])
    live(runtime)
    runtime.phone_status = PhoneStatus(runtime)
    await runtime.phone_status.async_load()
    calls = []
    register(hass, calls)
    await configure(runtime)
    entered, release = asyncio.Event(), asyncio.Event()
    original = runtime.phone_status.store.async_save

    async def held_save(data):
        entered.set()
        await release.wait()
        await original(data)

    with monkeypatch.context() as patch:
        patch.setattr(runtime.phone_status.store, "async_save", held_save)
        # Drive one batch without real wall-clock timers: the test advances the
        # UTC budget boundary while a real Store save is pending.
        task = asyncio.create_task(runtime.phone_status._sync())
        try:
            await asyncio.wait_for(entered.wait(), 2)
            clock[0] += timedelta(seconds=2)
        finally:
            release.set()
            await task
    assert not normal(calls)
    await runtime.phone_status._sync()
    assert len(normal(calls)) == 1
    saved = await runtime.phone_status.store.async_load()
    assert saved["day"] == "2026-10-09" and saved["counts"][PHONE] == 1


async def test_throttle_begins_at_request_after_slow_storage(runtime, hass, monkeypatch):
    await runtime.phone_status.async_close()
    clock = [datetime(2026, 10, 8, 20, 0, tzinfo=UTC)]
    monkeypatch.setattr(runtime, "now", lambda: clock[0])
    monkeypatch.setattr(phone_status, "MIN_UPDATE_SECONDS", 60)
    live(runtime)
    runtime.phone_status = PhoneStatus(runtime)
    await runtime.phone_status.async_load()
    calls = []
    register(hass, calls)
    await configure(runtime)
    entered, release = asyncio.Event(), asyncio.Event()
    original = runtime.phone_status.store.async_save

    async def held_save(data):
        entered.set()
        await release.wait()
        await original(data)

    with monkeypatch.context() as patch:
        patch.setattr(runtime.phone_status.store, "async_save", held_save)
        task = asyncio.create_task(runtime.phone_status._sync())
        try:
            await asyncio.wait_for(entered.wait(), 2)
            clock[0] += timedelta(minutes=2)
        finally:
            release.set()
            await task
    assert len(normal(calls)) == 1
    runtime.dry_run = True
    clock[0] += timedelta(seconds=1)
    await runtime.phone_status._sync()
    assert len(normal(calls)) == 1
    clock[0] += timedelta(seconds=60)
    await runtime.phone_status._sync()
    assert len(normal(calls)) == 2


async def test_unavailable_target_churn_keeps_a_bounded_reloadable_ledger(runtime, monkeypatch):
    await runtime.phone_status.async_close()
    monkeypatch.setattr(phone_status, "MAX_RECORDS", 8)
    live(runtime)
    runtime.phone_status = PhoneStatus(runtime)
    await runtime.phone_status.async_load()
    for index in range(20):
        await configure(runtime, targets=(f"notify.mobile_app_missing_{index}",))
        await runtime.phone_status._sync()
    assert await runtime.phone_status._save()
    saved = await runtime.phone_status.store.async_load()
    assert len(saved["records"]) <= 8 and saved["active"] == []
    restored = PhoneStatus(runtime)
    await restored.async_load()
    assert not restored.snapshot()["error"] and not runtime.error


async def test_full_pending_cleanup_ledger_blocks_new_activity_without_retry_loop(runtime, hass, monkeypatch):
    live(runtime)
    monkeypatch.setattr(phone_status, "MAX_ACTIVE_TARGETS", 2)
    third = "notify.mobile_app_third_phone"
    calls = []

    async def fail_clear(call):
        if call.data["message"] == "clear_notification":
            raise HomeAssistantError("cleanup unavailable")

    for target in (PHONE, OTHER, third):
        register(hass, calls, target=target, handler=fail_clear)
    await configure(runtime)
    await completed(runtime)
    await configure(runtime, targets=(OTHER,))
    await completed(runtime, OTHER)
    await configure(runtime, targets=(third,))
    await eventually(
        lambda: any(
            row["id"] == third and "limit" in row["error"]
            for row in runtime.phone_status.snapshot()["targets"]
        )
    )
    count = len(calls)
    await asyncio.sleep(0.04)
    assert len(calls) == count
    assert not [item for item in normal(calls) if item[0] == third]
    assert sum(row["active"] for row in runtime.phone_status.snapshot()["targets"]) == 2


async def test_reservation_write_failure_blocks_new_status_but_allows_cleanup(runtime, hass, monkeypatch):
    live(runtime)
    calls = []
    register(hass, calls)
    original = storage.write_utf8_file_atomic

    def fail_phone(path, *args, **kwargs):
        if path == runtime.phone_status.store.path:
            raise WriteError("simulated full disk")
        return original(path, *args, **kwargs)

    with monkeypatch.context() as patch:
        patch.setattr(storage, "write_utf8_file_atomic", fail_phone)
        await configure(runtime)
        await eventually(lambda: runtime.phone_status.snapshot()["error"])
        assert not normal(calls) and not runtime.error
        await configure(runtime, enabled=False)
        await eventually(lambda: len(clears(calls)) == 1)
    assert not normal(calls)


async def test_stop_during_reservation_write_prevents_normal_request(runtime, hass, monkeypatch):
    live(runtime)
    entered, release = asyncio.Event(), asyncio.Event()
    original = runtime.phone_status.store.async_save
    calls = []
    register(hass, calls)

    async def held_save(data):
        entered.set()
        await release.wait()
        await original(data)

    with monkeypatch.context() as patch:
        patch.setattr(runtime.phone_status.store, "async_save", held_save)
        await configure(runtime)
        try:
            await asyncio.wait_for(entered.wait(), 2)
            runtime.enabled = False
            runtime.publish()
        finally:
            release.set()
        await eventually(lambda: len(clears(calls)) == 1)
    assert not normal(calls)


async def test_reloaded_active_signature_recovers_once_with_preserved_budget(runtime, hass):
    live(runtime)
    calls = []
    register(hass, calls)
    await configure(runtime)
    await completed(runtime)
    saved = await runtime.phone_status.store.async_load()
    assert saved["records"][PHONE]["signature"]
    await runtime.phone_status.async_close()
    # Reproduce a crash after a clear reached the phone but before its ledger
    # update: the persisted state still says the previous signature succeeded.
    await runtime.phone_status.store.async_save(saved)
    restored = PhoneStatus(runtime)
    runtime.phone_status = restored
    await restored.async_load()
    restored.start()
    await eventually(lambda: len(normal(calls)) == 2)
    await asyncio.sleep(0.12)
    assert len(normal(calls)) == 2
    assert restored.snapshot()["targets"][0]["requests_today"] == 2


async def test_long_period_stays_expired_after_reload(runtime, hass):
    live(runtime)
    now = runtime.now()
    base = int(now.timestamp()) - 8 * 3600
    runtime.plan = [
        Action(base + i * 3600, "light.kitchen", bool(i % 2 == 0), "bootstrap") for i in range(12)
    ]
    runtime.cursor = 0
    calls = []
    register(hass, calls)
    await configure(runtime)
    assert not runtime.phone_status.snapshot()["eligible"]
    await asyncio.sleep(0.03)
    assert not calls
    await runtime.phone_status.async_close()
    restored = PhoneStatus(runtime)
    runtime.phone_status = restored
    await restored.async_load()
    restored.start()
    assert not restored.snapshot()["eligible"]
    await asyncio.sleep(0.03)
    assert not calls


async def test_window_boundary_clears_without_a_runtime_publish(runtime, hass, monkeypatch):
    live(runtime)
    monkeypatch.setattr(phone_status, "WINDOW_LEAD_SECONDS", 1)
    monkeypatch.setattr(phone_status, "WINDOW_TRAIL_SECONDS", 0.03)
    now = runtime.now().timestamp()
    runtime.plan = [
        Action(now + 0.05, "light.kitchen", True, "bootstrap"),
        Action(now + 0.15, "light.kitchen", False, "bootstrap"),
    ]
    calls = []
    register(hass, calls)
    await configure(runtime)
    await completed(runtime)
    await eventually(lambda: len(clears(calls)) == 1)
    assert not runtime.phone_status.snapshot()["eligible"]
    assert len(normal(calls)) == 1


async def test_corrupt_optional_timestamp_cannot_break_snapshot(runtime):
    await runtime.phone_status.async_close()
    await runtime.phone_status.store.async_save(
        {
            "day": runtime.now().astimezone(UTC).date().isoformat(),
            "counts": {PHONE: 1},
            "active": [PHONE],
            "records": {PHONE: {"last_request": 1e100}},
        }
    )
    restored = PhoneStatus(runtime)
    runtime.phone_status = restored
    await restored.async_load()
    assert restored.snapshot()["error"] and not runtime.error


async def test_malformed_full_ledger_still_keeps_cleanup_cooldown(runtime, monkeypatch):
    await runtime.phone_status.async_close()
    monkeypatch.setattr(phone_status, "MAX_RECORDS", 4)
    await runtime.phone_status.store.async_save(
        {
            "day": runtime.now().astimezone(UTC).date().isoformat(),
            "counts": {},
            "active": [PHONE],
            "records": {
                f"notify.mobile_app_old_{index}": {"last_normal": runtime.now().timestamp()}
                for index in range(4)
            },
        }
    )
    runtime.phone_status = PhoneStatus(runtime)
    await runtime.phone_status.async_load()
    runtime.phone_status.start()
    await eventually(lambda: runtime.phone_status.snapshot()["targets"][0]["cooldown_until"])
    snapshot = runtime.phone_status.snapshot()
    assert snapshot["error"]
    assert datetime.fromisoformat(snapshot["next_update"]) >= datetime.fromisoformat(
        snapshot["targets"][0]["cooldown_until"]
    )
    assert not runtime.error


async def test_core_shutdown_drains_actual_reservation_write_before_cleanup(runtime, hass, monkeypatch):
    live(runtime)
    entered, release = asyncio.Event(), threading.Event()
    original = storage.write_utf8_file_atomic
    calls, writes = [], 0
    register(hass, calls)

    def blocked_first_write(path, *args, **kwargs):
        nonlocal writes
        if path == runtime.phone_status.store.path:
            writes += 1
            if writes == 1:
                hass.loop.call_soon_threadsafe(entered.set)
                if not release.wait(5):
                    raise WriteError("test write gate timed out")
        return original(path, *args, **kwargs)

    async def stop(_event):
        await runtime.shutdown()

    hass.bus.async_listen_once(EVENT_HOMEASSISTANT_STOP, stop)
    with monkeypatch.context() as patch:
        patch.setattr(storage, "write_utf8_file_atomic", blocked_first_write)
        await configure(runtime)
        task = None
        try:
            await asyncio.wait_for(entered.wait(), 2)
            task = asyncio.create_task(hass.async_stop(force=True))
            await asyncio.sleep(0.02)
            assert not task.done()
        finally:
            release.set()
            if task is not None:
                await asyncio.wait_for(task, 3)
    assert runtime.closed and not runtime.error
    assert not normal(calls) and len(clears(calls)) == 1
    stored = json.loads(Path(runtime.phone_status.store.path).read_text())["data"]
    assert stored["active"] == [] and stored["counts"][PHONE] == 1
