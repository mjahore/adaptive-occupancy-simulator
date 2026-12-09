"""Device failures, delayed reports and cancellation use actual HA services/events."""

import asyncio
from datetime import timedelta
from types import SimpleNamespace

import pytest
from homeassistant.core import Context
from homeassistant.exceptions import HomeAssistantError

from custom_components.adaptive_occupancy_simulator import execution
from custom_components.adaptive_occupancy_simulator.model import Action


@pytest.fixture(autouse=True)
def fast_delivery(monkeypatch):
    """Exercise the actual waits with a short deterministic test budget."""
    monkeypatch.setattr(execution, "SERVICE_TIMEOUT", 0.12)
    monkeypatch.setattr(execution, "CONFIRM_TIMEOUT", 0.04)
    monkeypatch.setattr(execution, "RETRY_DELAYS", (0.01, 0.02))
    monkeypatch.setattr(execution, "COOLDOWN_SECONDS", 900)
    monkeypatch.setattr(execution, "RECONCILE_SECONDS", 30)


def live(runtime):
    runtime.enabled = True
    runtime.dry_run = False
    runtime.model = SimpleNamespace(ready=True, days=7)
    runtime.plan_day = runtime.now().astimezone(runtime.tz).date().isoformat()


def action(runtime, entity="light.kitchen", on=True, source="bootstrap"):
    return Action(int(runtime.now().timestamp()), entity, on, source)


def report(hass, call):
    hass.states.async_set(
        call.data["entity_id"], "on" if call.service == "turn_on" else "off", context=call.context
    )


async def eventually(predicate):
    async with asyncio.timeout(2):
        while not predicate():
            await asyncio.sleep(0.001)


def results(runtime, entity=None):
    return [item["result"] for item in runtime.log if entity is None or item.get("entity") == entity]


async def test_transient_service_failure_retries_and_confirms(runtime, hass):
    live(runtime)
    calls = []

    async def turn_on(call):
        calls.append(call)
        if len(calls) == 1:
            raise HomeAssistantError("device did not respond")
        report(hass, call)

    hass.services.async_register("light", "turn_on", turn_on)
    await runtime.dispatch(action(runtime), runtime.generation)
    await runtime.executor.wait_idle()
    assert len(calls) == 2
    assert hass.states.get("light.kitchen").state == "on"
    assert "retry" in results(runtime)
    assert "confirmed" in results(runtime)
    assert "device_failed" not in results(runtime)
    assert not runtime.error and runtime.status == "simulating"


@pytest.mark.parametrize("error_type", [HomeAssistantError, RuntimeError])
async def test_permanent_failure_isolated_and_cooldown_prevents_hammering(runtime, hass, error_type):
    live(runtime)
    calls = []

    async def turn_on(call):
        entity = call.data["entity_id"]
        calls.append(entity)
        if entity == "light.kitchen":
            raise error_type("device did not respond")
        report(hass, call)

    hass.services.async_register("light", "turn_on", turn_on)
    await runtime.dispatch(action(runtime), runtime.generation)
    await runtime.dispatch(action(runtime, "light.living_room"), runtime.generation)
    await runtime.executor.wait_idle()
    assert calls.count("light.kitchen") == 3
    assert calls.count("light.living_room") == 1
    assert hass.states.get("light.living_room").state == "on"
    assert "device_failed" in results(runtime, "light.kitchen")
    assert not runtime.error and runtime.status == "simulating"
    count = len(calls)
    runtime.executor.reconcile()
    await runtime.executor.wait_idle()
    assert len(calls) == count


async def test_successful_service_without_report_is_not_counted_as_confirmation(runtime, hass):
    live(runtime)
    calls = []
    hass.services.async_register("light", "turn_on", lambda call: calls.append(call))
    await runtime.dispatch(action(runtime), runtime.generation)
    await runtime.executor.wait_idle()
    assert len(calls) == 3
    assert "device_failed" in results(runtime, "light.kitchen")
    assert "confirmed" not in results(runtime, "light.kitchen")
    assert hass.states.get("light.kitchen").state == "off"
    assert not runtime.error


async def test_delayed_report_after_handler_return_is_confirmed(runtime, hass):
    live(runtime)
    calls, reports = [], []

    async def delayed_report(call):
        await asyncio.sleep(0.015)
        report(hass, call)

    async def turn_on(call):
        calls.append(call)
        reports.append(asyncio.create_task(delayed_report(call)))

    hass.services.async_register("light", "turn_on", turn_on)
    await runtime.dispatch(action(runtime), runtime.generation)
    await runtime.executor.wait_idle()
    await asyncio.gather(*reports)
    assert len(calls) == 1
    assert "confirmed" in results(runtime)
    assert "light.kitchen" not in runtime.overrides


async def test_reported_success_despite_service_error_does_not_retry(runtime, hass):
    live(runtime)
    calls = []

    async def turn_on(call):
        calls.append(call)
        report(hass, call)
        raise HomeAssistantError("acknowledgement lost after state update")

    hass.services.async_register("light", "turn_on", turn_on)
    await runtime.dispatch(action(runtime), runtime.generation)
    await runtime.executor.wait_idle()
    assert len(calls) == 1
    assert "confirmed" in results(runtime)
    assert "device_failed" not in results(runtime)
    assert not runtime.error


async def test_slow_device_does_not_delay_another_scheduled_light(runtime, hass, monkeypatch):
    live(runtime)
    monkeypatch.setattr(execution, "SERVICE_TIMEOUT", 2)
    entered, release, other_done = asyncio.Event(), asyncio.Event(), asyncio.Event()

    async def turn_on(call):
        if call.data["entity_id"] == "light.kitchen":
            entered.set()
            await release.wait()
        report(hass, call)
        if call.data["entity_id"] == "light.living_room":
            other_done.set()

    hass.services.async_register("light", "turn_on", turn_on)
    runtime.plan = [action(runtime), action(runtime, "light.living_room")]
    await runtime._execute_due(runtime.generation)
    async with asyncio.timeout(1):
        await entered.wait()
        await other_done.wait()
    assert runtime.cursor == 2
    assert not release.is_set()
    release.set()
    await runtime.executor.wait_idle()
    assert not runtime.error


@pytest.mark.parametrize("person", ["person.resident_one", "person.resident_two"])
async def test_return_during_retry_cancels_all_delivery_without_cleanup(runtime, hass, monkeypatch, person):
    live(runtime)
    monkeypatch.setattr(execution, "RETRY_DELAYS", (1, 1))
    calls = []

    async def fail(call):
        calls.append((call.service, call.data["entity_id"]))
        raise HomeAssistantError("temporary failure")

    hass.services.async_register("light", "turn_on", fail)
    hass.services.async_register("light", "turn_off", fail)
    await runtime.dispatch(action(runtime), runtime.generation)
    await eventually(lambda: "retry" in results(runtime))
    hass.states.async_set(person, "home")
    await hass.async_block_till_done()
    await runtime.executor.wait_idle()
    assert not runtime.enabled
    assert not runtime.executor.workers and not runtime.executor.desired
    assert calls == [("turn_on", "light.kitchen")]
    assert hass.states.get("light.kitchen").state == "off"


@pytest.mark.parametrize(
    "entity,state",
    [
        ("person.resident_one", "unknown"),
        ("alarm_control_panel.test_alarm", "triggered"),
        ("automation.legacy", "on"),
    ],
)
async def test_unsafe_inputs_cancel_inflight_confirmation(runtime, hass, monkeypatch, entity, state):
    live(runtime)
    monkeypatch.setattr(execution, "CONFIRM_TIMEOUT", 1)
    calls = []
    hass.services.async_register("light", "turn_on", lambda call: calls.append(call))
    await runtime.dispatch(action(runtime), runtime.generation)
    await eventually(lambda: len(calls) == 1)
    hass.states.async_set(entity, state)
    await hass.async_block_till_done()
    await runtime.executor.wait_idle()
    assert len(calls) == 1
    assert runtime.reason()
    assert not runtime.executor.workers and not runtime.executor.desired


async def test_stop_during_blocked_service_never_sends_retry_or_off(runtime, hass, monkeypatch):
    live(runtime)
    monkeypatch.setattr(execution, "SERVICE_TIMEOUT", 2)
    entered, release = asyncio.Event(), asyncio.Event()
    calls = []

    async def service(call):
        calls.append(call.service)
        entered.set()
        await release.wait()

    hass.services.async_register("light", "turn_on", service)
    hass.services.async_register("light", "turn_off", service)
    await runtime.dispatch(action(runtime), runtime.generation)
    await entered.wait()
    await runtime.set_enabled(False)
    release.set()
    await runtime.executor.wait_idle()
    assert calls == ["turn_on"]
    assert not runtime.executor.workers and not runtime.executor.desired


async def test_new_off_supersedes_pending_on_retry(runtime, hass, monkeypatch):
    live(runtime)
    monkeypatch.setattr(execution, "RETRY_DELAYS", (1, 1))
    calls = []

    async def service(call):
        calls.append(call.service)
        if call.service == "turn_on":
            raise HomeAssistantError("no response")
        report(hass, call)

    hass.services.async_register("light", "turn_on", service)
    hass.services.async_register("light", "turn_off", service)
    await runtime.dispatch(action(runtime), runtime.generation)
    await eventually(lambda: "retry" in results(runtime))
    await runtime.dispatch(action(runtime, on=False), runtime.generation)
    await runtime.executor.wait_idle()
    runtime.executor.reconcile()
    await runtime.executor.wait_idle()
    assert calls.count("turn_on") == 1
    assert hass.states.get("light.kitchen").state == "off"
    assert not runtime.executor.workers


@pytest.mark.parametrize("contextless", [False, True])
async def test_late_dispatched_on_is_reconciled_to_newer_off(runtime, hass, monkeypatch, contextless):
    """An already-sent request may finish after its worker has been cancelled."""
    live(runtime)
    runtime.config["minimum_dwell_minutes"] = 0
    monkeypatch.setattr(execution, "SERVICE_TIMEOUT", 2)
    started, release, late_report = asyncio.Event(), asyncio.Event(), asyncio.Event()
    calls = []

    async def service(call):
        calls.append(call.service)
        if call.service == "turn_on":
            started.set()
            try:
                await release.wait()
            except asyncio.CancelledError:
                # A transport already handed to a device is not necessarily recallable.
                await release.wait()
            if contextless:
                hass.states.async_set(call.data["entity_id"], "on")
            else:
                report(hass, call)
            late_report.set()
        else:
            report(hass, call)

    hass.services.async_register("light", "turn_on", service)
    hass.services.async_register("light", "turn_off", service)
    try:
        await runtime.dispatch(action(runtime), runtime.generation)
        await started.wait()
        await runtime.dispatch(action(runtime, on=False), runtime.generation)
        await asyncio.sleep(0.01)
        release.set()
        async with asyncio.timeout(1):
            await late_report.wait()
        await hass.async_block_till_done()
        runtime.executor.reconcile()
        await runtime.executor.wait_idle()
        assert calls.count("turn_on") == 1
        assert calls.count("turn_off") >= 1
        assert hass.states.get("light.kitchen").state == "off"
        assert "light.kitchen" not in runtime.overrides
    finally:
        release.set()


async def test_external_state_change_cancels_retry_and_honors_override(runtime, hass, monkeypatch):
    live(runtime)
    monkeypatch.setattr(execution, "RETRY_DELAYS", (1, 1))
    calls = []

    async def fail(call):
        calls.append(call)
        raise HomeAssistantError("no response")

    hass.services.async_register("light", "turn_on", fail)
    await runtime.dispatch(action(runtime), runtime.generation)
    await eventually(lambda: "retry" in results(runtime))
    # An unrelated controller's context must remain a deliberate override.
    hass.states.async_set("light.kitchen", "on", context=Context(user_id="another_controller"))
    await hass.async_block_till_done()
    hass.states.async_set("light.kitchen", "off", context=Context(user_id="another_controller"))
    await hass.async_block_till_done()
    await runtime.executor.wait_idle()
    runtime.executor.reconcile()
    await runtime.executor.wait_idle()
    assert len(calls) == 1
    assert runtime.overrides["light.kitchen"] > runtime.now().timestamp()
    assert hass.states.get("light.kitchen").state == "off"


async def test_metadata_refresh_is_not_a_manual_override(runtime, hass):
    live(runtime)
    hass.states.async_set("light.kitchen", "off", {"linkquality": 100, "battery_level": 80})
    await hass.async_block_till_done()
    hass.states.async_set("light.kitchen", "off", {"linkquality": 87, "battery_level": 79})
    await hass.async_block_till_done()
    assert "light.kitchen" not in runtime.overrides


async def test_unavailable_device_recovers_without_false_override(runtime, hass, monkeypatch):
    hass.states.async_set("light.kitchen", "unavailable")
    await hass.async_block_till_done()
    live(runtime)
    calls = []

    async def turn_on(call):
        calls.append(call)
        report(hass, call)

    hass.services.async_register("light", "turn_on", turn_on)
    await runtime.dispatch(action(runtime), runtime.generation)
    await runtime.executor.wait_idle()
    assert not calls
    hass.states.async_set("light.kitchen", "off")
    await hass.async_block_till_done()
    later = runtime.now() + timedelta(seconds=31)
    monkeypatch.setattr(runtime, "now", lambda: later)
    runtime.executor.reconcile()
    await runtime.executor.wait_idle()
    assert len(calls) == 1
    assert "light.kitchen" not in runtime.overrides
    assert hass.states.get("light.kitchen").state == "on"


async def test_concurrent_on_requests_reserve_capacity_before_await(runtime, hass, monkeypatch):
    live(runtime)
    runtime.config["maximum_lights_on"] = 1
    monkeypatch.setattr(execution, "SERVICE_TIMEOUT", 2)
    entered, release = asyncio.Event(), asyncio.Event()
    calls = []

    async def turn_on(call):
        calls.append(call.data["entity_id"])
        entered.set()
        await release.wait()
        report(hass, call)

    hass.services.async_register("light", "turn_on", turn_on)
    await runtime.dispatch(action(runtime), runtime.generation)
    await runtime.dispatch(action(runtime, "light.living_room"), runtime.generation)
    await entered.wait()
    await eventually(lambda: "skipped_limit" in results(runtime))
    assert len(calls) == 1
    release.set()
    await runtime.executor.wait_idle()
    assert sum(hass.states.get(e).state == "on" for e in runtime.config["lights"]) == 1


async def test_capacity_is_rechecked_after_cursor_persistence(runtime, hass, monkeypatch):
    """Another controller may turn on a lamp while the cursor write yields."""
    live(runtime)
    runtime.config["maximum_lights_on"] = 1
    entered, release = asyncio.Event(), asyncio.Event()
    calls = []
    original_save = runtime.store.async_save

    async def blocked_save(data):
        entered.set()
        await release.wait()
        await original_save(data)

    async def turn_on(call):
        calls.append(call.data["entity_id"])
        report(hass, call)

    monkeypatch.setattr(runtime.store, "async_save", blocked_save)
    hass.services.async_register("light", "turn_on", turn_on)
    try:
        await runtime.dispatch(action(runtime), runtime.generation)
        await entered.wait()
        hass.states.async_set("light.living_room", "on", context=Context(user_id="resident"))
        await asyncio.sleep(0)
        release.set()
        await runtime.executor.wait_idle()
        assert not calls
        assert hass.states.get("light.kitchen").state == "off"
        assert "skipped_limit" in results(runtime, "light.kitchen")
    finally:
        release.set()
        monkeypatch.setattr(runtime.store, "async_save", original_save)


async def test_global_service_concurrency_is_bounded(runtime, hass, monkeypatch):
    runtime.config["lights"] = [f"light.room_{index}" for index in range(6)]
    runtime.config["maximum_lights_on"] = 6
    for entity in runtime.config["lights"]:
        hass.states.async_set(entity, "off")
    live(runtime)
    monkeypatch.setattr(execution, "SERVICE_TIMEOUT", 2)
    release = asyncio.Event()
    calls = []

    async def turn_on(call):
        calls.append(call.data["entity_id"])
        await release.wait()
        report(hass, call)

    hass.services.async_register("light", "turn_on", turn_on)
    try:
        for entity in runtime.config["lights"]:
            await runtime.dispatch(action(runtime, entity), runtime.generation)
        await eventually(lambda: len(calls) == execution.MAX_CONCURRENT_CALLS)
        await asyncio.sleep(0.01)
        assert len(calls) == execution.MAX_CONCURRENT_CALLS
        release.set()
        await runtime.executor.wait_idle()
        assert set(calls) == set(runtime.config["lights"])
    finally:
        release.set()


async def test_maximum_on_off_does_not_get_reconciled_back_on(runtime, hass):
    live(runtime)
    calls = []

    async def service(call):
        calls.append(call.service)
        report(hass, call)

    hass.services.async_register("light", "turn_on", service)
    hass.services.async_register("light", "turn_off", service)
    await runtime.dispatch(action(runtime), runtime.generation)
    await runtime.executor.wait_idle()
    runtime.live_on_since["light.kitchen"] = runtime.now().timestamp() - 200 * 60
    runtime.last_commands["light.kitchen"] = runtime.now().timestamp() - 200 * 60
    await runtime._execute_due(runtime.generation)
    await runtime.executor.wait_idle()
    runtime.executor.reconcile()
    await runtime.executor.wait_idle()
    assert calls == ["turn_on", "turn_off"]
    assert hass.states.get("light.kitchen").state == "off"


async def test_dry_run_records_intent_without_workers_or_device_calls(runtime, hass):
    live(runtime)
    runtime.dry_run = True
    calls = []
    hass.services.async_register("light", "turn_on", lambda call: calls.append(call))
    await runtime.dispatch(action(runtime), runtime.generation)
    runtime.executor.reconcile()
    await runtime.executor.wait_idle()
    assert not calls
    assert "would_call" in results(runtime)
    assert not runtime.executor.workers


async def test_service_hang_times_out_without_fatal_runtime_error(runtime, hass):
    live(runtime)
    calls = []
    release = asyncio.Event()

    async def hang(call):
        calls.append(call)
        await release.wait()

    hass.services.async_register("light", "turn_on", hang)
    try:
        await runtime.dispatch(action(runtime), runtime.generation)
        async with asyncio.timeout(2):
            await runtime.executor.wait_idle()
        assert len(calls) == 3
        assert "device_failed" in results(runtime)
        assert not runtime.error
    finally:
        release.set()


async def test_reconciliation_does_not_replay_pre_enable_missed_action(runtime, hass):
    live(runtime)
    calls = []
    hass.services.async_register("light", "turn_on", lambda call: calls.append(call))
    now = int(runtime.now().timestamp())
    runtime.plan = [
        Action(now - 600, "light.kitchen", True, "bootstrap"),
        Action(now + 600, "light.kitchen", False, "bootstrap"),
    ]
    runtime._advance_cursor()
    runtime.executor.reconcile()
    await runtime.executor.wait_idle()
    assert runtime.cursor == 1
    assert not calls and not runtime.executor.desired


async def test_rearming_active_schedule_does_not_skip_a_late_due_action(runtime, hass, monkeypatch):
    live(runtime)
    runtime.resume_pending = False
    calls = []

    async def turn_on(call):
        calls.append(call.data["entity_id"])
        report(hass, call)

    hass.services.async_register("light", "turn_on", turn_on)
    now = int(runtime.now().timestamp())
    runtime.plan = [
        Action(now - 600, "light.kitchen", True, "bootstrap"),
        Action(now + 30, "light.living_room", True, "bootstrap"),
    ]
    runtime.cursor = 1
    later = runtime.now() + timedelta(seconds=45)
    monkeypatch.setattr(runtime, "now", lambda: later)
    runtime._arm_next()
    assert runtime.cursor == 1
    await runtime._execute_due(runtime.generation)
    await runtime.executor.wait_idle()
    assert calls == ["light.living_room"]
    assert runtime.cursor == 2


async def test_pending_retry_expires_at_next_opposite_plan_action(runtime, hass, monkeypatch):
    live(runtime)
    monkeypatch.setattr(execution, "RETRY_DELAYS", (0.1, 0.1))
    calls = []

    async def fail(call):
        calls.append(call)
        raise HomeAssistantError("device did not respond")

    on = action(runtime)
    runtime.plan = [on, Action(on.ts + 60, on.entity_id, False, "bootstrap")]
    hass.services.async_register("light", "turn_on", fail)
    await runtime.dispatch(on, runtime.generation)
    await eventually(lambda: "retry" in results(runtime))
    later = runtime.now() + timedelta(seconds=61)
    monkeypatch.setattr(runtime, "now", lambda: later)
    await runtime.executor.wait_idle()
    runtime.executor.reconcile()
    await runtime.executor.wait_idle()
    assert len(calls) == 1
    assert not runtime.executor.desired
    assert hass.states.get(on.entity_id).state == "off"


@pytest.mark.parametrize("through_scheduler", [False, True])
async def test_persistence_failure_remains_fatal_before_device_call(
    runtime, hass, monkeypatch, through_scheduler
):
    live(runtime)
    calls = []
    hass.services.async_register("light", "turn_on", lambda call: calls.append(call))

    async def fail_save(data):
        raise OSError("disk full")

    original_save = runtime.store.async_save
    monkeypatch.setattr(runtime.store, "async_save", fail_save)
    runtime.plan = [action(runtime)]
    try:
        if through_scheduler:
            await runtime._execute_due(runtime.generation)
        else:
            await runtime.dispatch(runtime.plan[0], runtime.generation)
        await runtime.executor.wait_idle()
        assert not calls
        assert runtime.status == "error" and "disk full" in runtime.error
    finally:
        monkeypatch.setattr(runtime.store, "async_save", original_save)


async def test_cooldown_can_recover_current_desire_after_time_advances(runtime, hass, monkeypatch):
    live(runtime)
    calls, recovered = [], False

    async def turn_on(call):
        calls.append(call)
        if not recovered:
            raise HomeAssistantError("device offline")
        report(hass, call)

    hass.services.async_register("light", "turn_on", turn_on)
    await runtime.dispatch(action(runtime), runtime.generation)
    await runtime.executor.wait_idle()
    assert len(calls) == 3
    recovered = True
    later = runtime.now() + timedelta(seconds=901)
    monkeypatch.setattr(runtime, "now", lambda: later)
    runtime.executor.reconcile()
    await runtime.executor.wait_idle()
    assert len(calls) == 4
    assert "confirmed" in results(runtime)
    assert not runtime.error
