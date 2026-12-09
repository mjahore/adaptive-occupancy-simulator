"""Independent, cancellable delivery of current lighting intentions.

The plan remains immutable. Only an action consumed by the scheduler establishes
an intention; this module never reconstructs or replays missed plan actions.
Confirmation means Home Assistant's reported state, not physical illumination.
"""

import asyncio
from collections import Counter
from dataclasses import dataclass

from homeassistant.core import Context

from .model import Action

# Execution policy is deliberately separate from configuration/model defaults:
# upgrading must not invalidate the existing archive, plan or authorization.
SERVICE_TIMEOUT = 30.0
CONFIRM_TIMEOUT = 15.0
RETRY_DELAYS = (5.0, 15.0)
COOLDOWN_SECONDS = 900.0
RECONCILE_SECONDS = 30.0
MAX_CONCURRENT_CALLS = 4

CONTROL_ATTRIBUTES = (
    "brightness",
    "color_temp_kelvin",
    "color_temp",
    "hs_color",
    "rgb_color",
    "rgbw_color",
    "rgbww_color",
    "xy_color",
    "effect",
)


@dataclass
class Intent:
    action: Action
    generation: int
    revision: int
    expires: float | None
    confirmed: bool = False
    attempts: int = 0


class DeviceExecutor:
    """One worker per device; no slow device holds up the plan cursor."""

    def __init__(self, runtime):
        self.runtime = runtime
        self.desired = {}
        self.workers = {}
        self.events = {}
        self.response_windows = {}
        self.cooldown_until = {}
        self.not_before = {}
        self.details = {}
        self.counters = Counter(attempts=0, confirmed=0, retries=0, failures=0, recovered=0)
        self.revision = 0
        self.slots = asyncio.Semaphore(MAX_CONCURRENT_CALLS)

    def _now(self):
        return self.runtime.now().timestamp()

    def _state(self, entity):
        state = self.runtime.hass.states.get(entity)
        return state.state if state else "unavailable"

    def _detail(self, entity, **values):
        self.details.setdefault(entity, {}).update(values)

    def _current(self, intent):
        r = self.runtime
        return (
            not r.closed
            and not r.dry_run
            and not r.reason()
            and intent.generation == r.generation
            and self.desired.get(intent.action.entity_id) is intent
            and (intent.expires is None or self._now() < intent.expires)
            and r.overrides.get(intent.action.entity_id, 0) <= self._now()
        )

    def submit(self, action, token):
        """Install a new intention and start its worker without awaiting I/O."""
        r = self.runtime
        if r.closed or r.reason() or token != r.generation:
            return
        entity = action.entity_id
        if r.dry_run:
            if r.overrides.get(entity, 0) > self._now():
                r.record("skipped_override", action)
            elif self._state(entity) not in {"on", "off"}:
                r.record("skipped_unavailable", action)
            else:
                r.record("would_call", action)
            return
        previous = self.desired.get(entity)
        self.cancel_entity(entity)
        # A later opposite action must not inherit an ON failure's cooldown.
        if previous is None or previous.action.on != action.on:
            self.cooldown_until.pop(entity, None)
            self.not_before.pop(entity, None)
        now = self._now()
        future = [
            a.ts for a in r.plan if a.entity_id == entity and a.on != action.on and a.ts > max(action.ts, now)
        ]
        expires = min(future) if future else None
        self.revision += 1
        intent = Intent(action, token, self.revision, expires)
        self.desired[entity] = intent
        self._detail(entity, status="queued", attempt=0, last_error="")
        if r.overrides.get(entity, 0) > now:
            self._detail(entity, status="override")
            r.record("skipped_override", action)
            return
        self._launch(intent)

    def _launch(self, intent):
        entity = intent.action.entity_id
        if not self._current(intent) or entity in self.workers:
            return
        if self.cooldown_until.get(entity, 0) > self._now():
            self._detail(entity, status="cooldown")
            return
        if self.not_before.get(entity, 0) > self._now():
            return
        self.workers[entity] = self.runtime.spawn(self._run(intent), f"device {entity}")

    def cancel_entity(self, entity):
        worker = self.workers.pop(entity, None)
        if worker and worker is not asyncio.current_task():
            worker.cancel()
        event = self.events.get(entity)
        if event:
            event.set()

    def cancel_all(self):
        """No cleanup calls: return/disable/unsafe state relinquishes control."""
        for entity in list(self.workers):
            self.cancel_entity(entity)
        for entity in self.desired:
            self._detail(entity, status="stopped")
        self.desired.clear()
        self.not_before.clear()

    def manual_override(self, entity):
        self.cancel_entity(entity)
        self._detail(entity, status="override")

    def state_changed(self, entity, old, new):
        """Wake confirmation and distinguish device feedback from human input."""
        if event := self.events.get(entity):
            event.set()
        if new is not None and new.state in {"on", "off"} and (old is None or old.state not in {"on", "off"}):
            self.not_before.pop(entity, None)
        if old is None or new is None:
            return False
        r = self.runtime
        if new.context.id in r.own_contexts or new.context.parent_id in r.own_contexts:
            return False
        # Reconnection and telemetry are not a manual lighting decision.
        if old.state not in {"on", "off"} or new.state not in {"on", "off"}:
            return False
        changed = old.state != new.state or any(
            old.attributes.get(k) != new.attributes.get(k) for k in CONTROL_ATTRIBUTES
        )
        if not changed:
            return False
        expected = self.response_windows.get(entity, {}).get(new.state == "on", 0)
        if new.context.user_id is None and expected and self._now() <= expected:
            # Some integrations drop service context. Only a matching report in
            # this bounded response window is accepted as an acknowledgement.
            return False
        return True

    def enforce_limits(self):
        """An elapsed maximum-on duration replaces, never retries, an ON goal."""
        r = self.runtime
        if r.closed or r.reason() or r.dry_run:
            return
        now = self._now()
        for entity, since in list(r.live_on_since.items()):
            if now - since < r.config["maximum_on_minutes"] * 60:
                continue
            intent = self.desired.get(entity)
            if intent and not intent.action.on:
                continue  # do not reset an OFF worker's retries or cooldown
            self.submit(Action(int(now), entity, False, "maximum_on_limit"), r.generation)

    def reconcile(self):
        """Retry only current, previously scheduled targets with authorization."""
        r = self.runtime
        if r.closed or r.reason() or r.dry_run:
            return
        self.enforce_limits()
        now = self._now()
        for entity, intent in list(self.desired.items()):
            if intent.expires is not None and now >= intent.expires:
                self.cancel_entity(entity)
                self.desired.pop(entity, None)
                self._detail(entity, status="expired")
                continue
            if r.overrides.get(entity, 0) > now:
                self._detail(entity, status="override")
                continue
            if entity in self.workers:
                continue
            if self._state(entity) == ("on" if intent.action.on else "off"):
                if not intent.confirmed:
                    self._confirm(intent, recovered=bool(intent.attempts))
                continue
            intent.confirmed = False
            self._launch(intent)

    def _defer(self, intent, status, result, until=0):
        entity = intent.action.entity_id
        if self.details.get(entity, {}).get("status") != status:
            self.runtime.record(result, intent.action)
        self._detail(entity, status=status)
        if until:
            self.not_before[entity] = until

    def _gate(self, intent, *, check_dwell=True):
        """Recheck limits immediately before every attempt, including retries."""
        if not self._current(intent):
            return False
        r = self.runtime
        entity = intent.action.entity_id
        now = self._now()
        if self._state(entity) not in {"on", "off"}:
            self._defer(intent, "unavailable", "skipped_unavailable", now + RECONCILE_SECONDS)
            return False
        if intent.action.on:
            since = r.live_on_since.get(entity)
            if since is not None and now - since >= r.config["maximum_on_minutes"] * 60:
                self.enforce_limits()
                return False
            active = {e for e in r.config["lights"] if self._state(e) == "on"} | set(r.live_on_since)
            if self._state(entity) != "on" and len(active - {entity}) >= r.config["maximum_lights_on"]:
                self._defer(intent, "limit", "skipped_limit")
                return False
        # Repeating the SAME request is not a new on/off transition. A newer
        # opposite request still waits for minimum dwell, unless max-on expired.
        if check_dwell and not intent.attempts and intent.action.source != "maximum_on_limit":
            previous = r.last_commands.get(entity)
            if previous is not None and now - previous < r.config["minimum_dwell_minutes"] * 60:
                self._defer(
                    intent, "dwell", "skipped_dwell", previous + r.config["minimum_dwell_minutes"] * 60
                )
                return False
        return True

    def _confirm(self, intent, *, recovered=False):
        if not self._current(intent):
            return
        r = self.runtime
        entity = intent.action.entity_id
        if not intent.confirmed:
            self.counters["confirmed"] += 1
            if recovered:
                self.counters["recovered"] += 1
            r.record("confirmed", intent.action, "Home Assistant reports the requested state")
        intent.confirmed = True
        self.cooldown_until.pop(entity, None)
        self.not_before.pop(entity, None)
        self._detail(entity, status="confirmed", last_error="", confirmed_at=self._now())
        if not intent.action.on:
            r.live_on_since.pop(entity, None)
            r.limit_retry.pop(entity, None)
        r.save_later()
        r.publish()

    async def _wait_for_state(self, intent):
        entity = intent.action.entity_id
        event = self.events.setdefault(entity, asyncio.Event())
        async with asyncio.timeout(CONFIRM_TIMEOUT):
            while self._current(intent):
                event.clear()
                if self._state(entity) == ("on" if intent.action.on else "off"):
                    return True
                await event.wait()
        return False

    async def _run(self, intent):
        r = self.runtime
        entity = intent.action.entity_id
        task = asyncio.current_task()
        had_failure = False
        try:
            for attempt in range(len(RETRY_DELAYS) + 1):
                if not self._current(intent):
                    return
                if self._state(entity) == ("on" if intent.action.on else "off"):
                    self._confirm(intent, recovered=had_failure)
                    return
                if attempt:
                    self.counters["retries"] += 1
                    self._detail(entity, status="retry_wait")
                    r.record(
                        "retry", intent.action, f"Attempt {attempt + 1} after {RETRY_DELAYS[attempt - 1]:g}s"
                    )
                    await asyncio.sleep(RETRY_DELAYS[attempt - 1])
                    if not self._current(intent):
                        return
                    if self._state(entity) == ("on" if intent.action.on else "off"):
                        self._confirm(intent, recovered=True)
                        return
                async with self.slots:
                    if not self._gate(intent):
                        return
                    now = self._now()
                    reserved = intent.action.on and entity not in r.live_on_since
                    if intent.action.on:
                        # Reserve capacity before any await. A timeout can mean
                        # uncertain delivery; retain this until confirmed OFF,
                        # an override, or relinquishing control on stop/return.
                        r.live_on_since.setdefault(entity, now)
                    previous_command = r.last_commands.get(entity)
                    r.last_commands[entity] = now
                    # Persist managed-on time before the actual device command.
                    # Storage failures remain fatal, unlike device failures.
                    await r.store.async_save(r.snapshot())
                    # Presence, manual control, availability and capacity can
                    # change while storage yields. Recheck all of them again.
                    if not self._gate(intent, check_dwell=False):
                        if reserved and r.live_on_since.get(entity) == now:
                            r.live_on_since.pop(entity, None)
                        if r.last_commands.get(entity) == now:
                            if previous_command is None:
                                r.last_commands.pop(entity, None)
                            else:
                                r.last_commands[entity] = previous_command
                        r.save_later()
                        return
                    intent.attempts += 1
                    self._detail(entity, status="sending", attempt=intent.attempts)
                    context = Context()
                    r.own_contexts.append(context.id)
                    # Preserve each direction's bounded feedback window when
                    # an opposite goal supersedes a request already in flight.
                    self.response_windows.setdefault(entity, {})[intent.action.on] = (
                        self._now() + SERVICE_TIMEOUT + CONFIRM_TIMEOUT
                    )
                    self.counters["attempts"] += 1
                    r.record("attempt", intent.action, f"Attempt {intent.attempts}")
                    r._refresh_action_timer()
                    error = None
                    try:
                        # No intervening await after the final authorization
                        # check. Core/device integration owns protocol timeouts.
                        if not self._current(intent):
                            return
                        async with asyncio.timeout(SERVICE_TIMEOUT):
                            await r.hass.services.async_call(
                                entity.partition(".")[0],
                                "turn_on" if intent.action.on else "turn_off",
                                {"entity_id": entity},
                                blocking=True,
                                context=context,
                            )
                    except Exception as err:
                        # Third-party integrations do not all wrap transport
                        # failures as HomeAssistantError. Only this narrow
                        # service boundary treats arbitrary errors as local.
                        # Cancellation remains a BaseException and propagates.
                        error = f"{type(err).__name__}: {err}"
                    if not self._current(intent):
                        return
                    if error is None:
                        r.record("called", intent.action, "Service completed; waiting for reported state")
                # Confirmation does not occupy a shared service slot.
                self._detail(entity, status="confirming")
                try:
                    confirmed = await self._wait_for_state(intent)
                except TimeoutError:
                    confirmed = False
                if not self._current(intent):
                    return
                if confirmed:
                    self._confirm(intent, recovered=had_failure or error is not None)
                    return
                had_failure = True
                error = error or "Requested state was not reported before confirmation timeout"
                self._detail(entity, last_error=error)
                r.record("attempt_failed", intent.action, error)
            if self._current(intent):
                self.counters["failures"] += 1
                self.cooldown_until[entity] = self._now() + COOLDOWN_SECONDS
                self._detail(entity, status="cooldown")
                r.record(
                    "device_failed",
                    intent.action,
                    f"{self.details[entity]['last_error']}; cooldown {COOLDOWN_SECONDS:g}s; other devices continue",
                )
        except asyncio.CancelledError:
            raise
        except Exception as err:
            # Programming, persistence and invariant errors still stop output.
            r.fail("execution_internal", err)
        finally:
            # A cancelled old worker must never erase its replacement.
            if self.workers.get(entity) is task:
                self.workers.pop(entity, None)
            r.publish()

    async def wait_idle(self):
        """Wait for active workers (not cooldown timers); useful for tests."""
        while tasks := list(self.workers.values()):
            await asyncio.gather(*tasks, return_exceptions=True)

    def diagnostics(self):
        now = self._now()
        devices = {}
        for entity in self.runtime.config["lights"]:
            intent = self.desired.get(entity)
            info = self.details.get(entity, {})
            devices[entity] = {
                "desired": intent.action.on if intent else None,
                "reported": self._state(entity),
                "status": info.get("status", "idle"),
                "attempt": info.get("attempt", 0),
                "cooldown_until": self.cooldown_until.get(entity)
                if self.cooldown_until.get(entity, 0) > now
                else None,
                "last_error": info.get("last_error", ""),
                "confirmed_at": info.get("confirmed_at"),
            }
        return {
            "counters": dict(self.counters),
            "devices": devices,
            "pending": len(self.workers),
            "cooldowns": sum(d["cooldown_until"] is not None for d in devices.values()),
            "mismatches": sum(
                d["desired"] is not None and d["reported"] != ("on" if d["desired"] else "off")
                for d in devices.values()
            ),
        }
