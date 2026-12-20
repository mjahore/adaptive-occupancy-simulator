"""Optional, bounded phone status requests; never authorizes home control."""

import asyncio
import hashlib
import json
import logging
import math
import re
from datetime import UTC, datetime, time, timedelta

from homeassistant.core import CoreState, callback
from homeassistant.helpers.event import async_track_point_in_utc_time
from homeassistant.helpers.storage import Store

from .const import DOMAIN
from .persistence import async_save_confirmed

_LOGGER = logging.getLogger(__name__)
PHONE_TARGET = re.compile(r"notify\.mobile_app_[a-z0-9_]+")
COALESCE_SECONDS = 3.0
MIN_UPDATE_SECONDS = 60.0
REQUEST_TIMEOUT = 15.0
FAILURE_COOLDOWN_SECONDS = 300.0
DAILY_REQUEST_LIMIT = 100
MAX_ACTIVE_TARGETS = 16
MAX_RECORDS = 128
WINDOW_LEAD_SECONDS = 15 * 60
WINDOW_TRAIL_SECONDS = 10 * 60
WINDOW_MERGE_SECONDS = 90 * 60
MAX_WINDOW_SECONDS = 7 * 60 * 60


def activity_windows(plan, lights, maximum_on_minutes, *, reported_on=()):
    """Return fixed windows around observed plan activity, never rolling expiry.

    Merge the original intervals before adding padding or imposing the seven
    hour cutoff. A long connected period therefore has one cutoff, including
    after reload. An OFF-only group matters only if its light is reported ON;
    generated initial OFF commands do not start an otherwise pointless display.
    """
    selected, on_since, spans = set(lights), {}, []
    maximum = maximum_on_minutes * 60
    for action in sorted(plan, key=lambda item: item.ts):
        entity, stamp = action.entity_id, action.ts
        if entity not in selected:
            continue
        if action.on:
            on_since.setdefault(entity, stamp)
        else:
            if entity in on_since:
                start = on_since.pop(entity)
                spans.append((start, min(stamp, start + maximum), True, set()))
            spans.append((stamp, stamp, False, {entity}))
    spans.extend((stamp, stamp + maximum, True, set()) for stamp in on_since.values())
    merged = []
    for start, end, has_on, off_entities in sorted(spans, key=lambda item: (item[0], item[1])):
        if merged and start <= merged[-1][1] + WINDOW_MERGE_SECONDS:
            previous = merged[-1]
            merged[-1] = (
                previous[0],
                max(previous[1], end),
                previous[2] or has_on,
                previous[3] | off_entities,
            )
        else:
            merged.append((start, end, has_on, off_entities))
    reported = set(reported_on)
    return [
        {
            "start": start - WINDOW_LEAD_SECONDS,
            "end": min(end + WINDOW_TRAIL_SECONDS, start - WINDOW_LEAD_SECONDS + MAX_WINDOW_SECONDS),
        }
        for start, end, has_on, off_entities in merged
        if has_on or off_entities & reported
    ]


def _iso(stamp):
    try:
        return datetime.fromtimestamp(stamp, UTC).isoformat() if stamp else None
    except OverflowError, OSError, ValueError:
        return None


def _target_name(target):
    return target.removeprefix("notify.mobile_app_").replace("_", " ")


class PhoneStatus:
    """Coalesce status, reserve a durable budget, and serialize phone requests.

    Service completion is not an acknowledgement from a phone. Reservations
    remain potentially active after uncertain requests so stop/reload can clear
    the same tag. The worker is deliberately outside Runtime.tasks: unload must
    await an in-flight request before sending its clear, never cancel and race it.
    """

    def __init__(self, runtime):
        self.runtime = runtime
        self.store = Store(
            runtime.hass, 1, f"{DOMAIN}.phone.{runtime.entry.entry_id}", private=True, atomic_writes=True
        )
        raw_tag = f"aos_status_{runtime.entry.entry_id}"
        self.tag = re.sub(r"[^a-zA-Z0-9_-]", "_", raw_tag)
        if len(self.tag) > 64:
            self.tag = self.tag[:47] + "_" + hashlib.sha256(raw_tag.encode()).hexdigest()[:16]
        self._active = set()
        self._day = runtime.now().astimezone(UTC).date().isoformat()
        self._counts = {}
        self._records = {}
        self._storage_ready = True
        self._storage_error = ""
        self._storage_retry = 0
        self._worker_error = ""
        self._worker = None
        self._timer = None
        self._timer_at = None
        self._requested = False
        self._started = False
        self._closing = False
        self._closed = False
        self._notifying = False
        self._window_cache = None

    def _now(self):
        return self.runtime.now().timestamp()

    def _preferences(self):
        return getattr(self.runtime.preferences, "phone_status", {})

    def _targets(self):
        return [
            target
            for target in self._preferences().get("targets", [])
            if isinstance(target, str) and PHONE_TARGET.fullmatch(target)
        ][:4]

    def _available(self, target):
        return self.runtime.hass.services.has_service("notify", target.partition(".")[2])

    def _record(self, target):
        if target not in self._records and len(self._records) >= MAX_RECORDS:
            keep, now = self._active | set(self._targets()), self._now()
            for old, record in list(self._records.items()):
                if old not in keep and record.get("last_normal", 0) + MIN_UPDATE_SECONDS <= now:
                    del self._records[old]
        if target not in self._records and len(self._records) >= MAX_RECORDS:
            return {"error": "Phone request ledger is full; new activities are paused."}
        return self._records.setdefault(target, {})

    def _roll_day(self):
        day = self.runtime.now().astimezone(UTC).date().isoformat()
        if day != self._day:
            self._day, self._counts = day, {}
            keep = self._active | set(self._targets())
            self._records = {target: record for target, record in self._records.items() if target in keep}

    def _stored(self):
        return {
            "day": self._day,
            "counts": self._counts.copy(),
            "active": sorted(self._active),
            "records": {target: record.copy() for target, record in self._records.items()},
        }

    async def async_load(self):
        try:
            saved = await self.store.async_load() or {}
            if not isinstance(saved, dict):
                raise ValueError("Invalid phone status storage")
            active = saved.get("active", [])
            if (
                not isinstance(active, list)
                or len(active) > MAX_ACTIVE_TARGETS
                or any(not isinstance(t, str) or not PHONE_TARGET.fullmatch(t) for t in active)
            ):
                raise ValueError("Invalid pending phone cleanup")
            # Keep independently valid cleanup reservations even if a later
            # budget field is malformed. Never send normal updates in that case.
            self._active = set(active)
            day = saved.get("day", self._day)
            if not isinstance(day, str) or datetime.strptime(day, "%Y-%m-%d").date().isoformat() != day:
                raise ValueError("Invalid phone budget day")
            counts, records = saved.get("counts", {}), saved.get("records", {})
            if not isinstance(counts, dict) or not isinstance(records, dict):
                raise ValueError("Invalid phone request budget")
            if len(counts) > MAX_RECORDS or len(records) > MAX_RECORDS:
                raise ValueError("Phone request ledger exceeds its bound")
            for target, count in counts.items():
                if (
                    not isinstance(target, str)
                    or not PHONE_TARGET.fullmatch(target)
                    or type(count) is not int
                    or not 0 <= count <= DAILY_REQUEST_LIMIT
                ):
                    raise ValueError("Invalid phone request count")
            clean_records = {}
            for target, record in records.items():
                if (
                    not isinstance(target, str)
                    or not PHONE_TARGET.fullmatch(target)
                    or not isinstance(record, dict)
                ):
                    raise ValueError("Invalid phone request record")
                cleaned = {}
                for key in ("last_request", "last_completed", "last_normal", "normal_retry", "clear_retry"):
                    value = record.get(key, 0)
                    if type(value) not in {int, float} or not math.isfinite(value) or value < 0:
                        raise ValueError("Invalid phone request time")
                    datetime.fromtimestamp(value, UTC)  # reject finite but unrepresentable stored dates
                    cleaned[key] = value
                for key, limit in (("signature", 64), ("error", 240)):
                    value = record.get(key, "")
                    if not isinstance(value, str) or len(value) > limit:
                        raise ValueError("Invalid phone request detail")
                    cleaned[key] = value
                clean_records[target] = cleaned
            if len(set(clean_records) | self._active) > MAX_RECORDS:
                raise ValueError("Phone cleanup records exceed their bound")
            for target in self._active:
                # A previous clear may have reached the phone before its disk
                # update completed. Recover once with the same tag, subject to
                # the existing interval, retry, daily-budget and window bounds.
                clean_records.setdefault(target, {})["signature"] = ""
            self._day, self._counts, self._records = day, dict(counts), clean_records
            self._roll_day()
        except Exception as err:
            self._storage_ready = False
            self._storage_error = f"Phone status storage could not be loaded ({type(err).__name__}). Reload after resolving the storage problem."
            _LOGGER.warning("AOS phone status storage could not be loaded: %s", type(err).__name__)

    def start(self):
        if self._started or self._closing or self._closed:
            return
        self._started = True
        self.runtime.listeners.add(self.request_update)
        self.request_update()

    def _view(self):
        r, now = self.runtime, self._now()
        preferences = self._preferences()
        on, unknown = [], 0
        for entity in r.config["lights"]:
            state = r.hass.states.get(entity)
            if state and state.state == "on":
                on.append(entity)
            elif state is None or state.state not in {"on", "off"}:
                unknown += 1
        current_plan = r.plan_day == r.now().astimezone(r.tz).date().isoformat()
        cache_key = (r.plan_day, r.config["maximum_on_minutes"], tuple(on), len(r.plan))
        if (
            self._window_cache is None
            or self._window_cache[0] is not r.plan
            or self._window_cache[1] != cache_key
        ):
            self._window_cache = (
                r.plan,
                cache_key,
                activity_windows(r.plan, r.config["lights"], r.config["maximum_on_minutes"], reported_on=on),
            )
        windows = self._window_cache[2] if current_plan else []
        window = next((w for w in windows if w["start"] <= now < w["end"]), None)
        following = next((w for w in windows if w["start"] > now), None)
        next_action = None
        if current_plan and 0 <= r.cursor < len(r.plan):
            action = next(
                (a for a in r.plan[r.cursor :] if a.ts > now and a.entity_id in r.config["lights"]), None
            )
            if action is not None:
                state = r.hass.states.get(action.entity_id)
                name = " ".join(str(state.name if state else action.entity_id).split())[:80]
                next_action = {
                    "time": action.ts,
                    "entity": action.entity_id,
                    "name": name,
                    "on": action.on,
                    "planned": True,
                }
        reason = r.reason()
        paused = bool(r.enabled and reason)
        # Companion may retain a Live Activity's initial title across updates.
        # Keep it static; changing state belongs in the message.
        title = "AOS · Lighting status"
        if not r.enabled:
            mode = "Simulation is off."
        elif paused:
            mode = (
                "Dry run paused; no light commands." if r.dry_run else "Lighting paused; see Home Assistant."
            )
        elif r.dry_run:
            mode = "Preview only; no light commands."
        else:
            mode = "Lighting simulation active."
        message = f"{mode} {len(on)} of {len(r.config['lights'])} lights reported on."
        if unknown:
            message += f" {unknown} unavailable or unknown."
        if next_action:
            local = datetime.fromtimestamp(next_action["time"], r.tz)
            message += (
                f" Next planned: {next_action['name']} {'on' if next_action['on'] else 'off'}"
                f" at {local.strftime('%H:%M')} ({r.tz})."
            )
        else:
            message += (
                " No more lighting changes planned today."
                if current_plan
                else " Waiting for today's lighting schedule."
            )
        enabled = preferences.get("enabled") is True
        eligible = bool(
            enabled
            and r.enabled
            and current_plan
            and window
            and self._targets()
            and not r.closed
            and not self._closing
            and not self._closed
            and r.hass.state not in {CoreState.stopping, CoreState.final_write}
        )
        preview = {
            "title": title,
            "message": message,
            "next_action": next_action,
            "reported_on": len(on),
            "unknown": unknown,
            "timezone": str(r.tz),
            "dry_run": r.dry_run,
        }
        data = {
            "live_update": True,
            "tag": self.tag,
            "url": preferences.get("dashboard_path", "/lovelace"),
            "clickAction": preferences.get("dashboard_path", "/lovelace"),
            "channel": "AOS status",
            "importance": "low",
            "alert_once": True,
            "silent": True,
            "critical_text": (
                "Dry run paused"
                if paused and r.dry_run
                else "Paused"
                if paused
                else "Dry run"
                if r.dry_run
                else f"{len(on)} on"
            ),
        }
        if preferences.get("countdown") is True and next_action and not paused and not r.dry_run:
            data.update(chronometer=True, when=int(next_action["time"]), when_relative=False)
        payload = {"title": title, "message": message, "data": data}
        signature = hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()
        return {
            "enabled": enabled,
            "eligible": eligible,
            "window": window,
            "next_window": following,
            "preview": preview,
            "payload": payload,
            "signature": signature,
        }

    @callback
    def request_update(self):
        if self._notifying or not self._started or self._closing or self._closed:
            return
        self._requested = True
        if self._worker and not self._worker.done():
            return
        try:
            view = self._view()
            desired = set(self._targets()) if view["eligible"] else set()
            delay = 0 if self._active - desired else COALESCE_SECONDS
            self._schedule(self._now() + delay)
        except Exception as err:
            self._worker_error = f"Phone status could not be prepared ({type(err).__name__})."
            _LOGGER.warning("AOS phone status preparation failed: %s", type(err).__name__)

    def _schedule(self, stamp):
        if self._closing or self._closed:
            return
        if self._timer and self._timer_at <= stamp:
            return
        if self._timer:
            self._timer()
        self._timer_at = stamp

        @callback
        def fire(_now):
            self._timer, self._timer_at = None, None
            if self._closing or self._closed:
                return
            if self._worker and not self._worker.done():
                self._requested = True
                return
            self._worker = self.runtime.hass.async_create_task(
                self._run(), "AOS phone status", eager_start=False
            )

        self._timer = async_track_point_in_utc_time(
            self.runtime.hass, fire, datetime.fromtimestamp(max(stamp, self._now() + 0.001), UTC)
        )

    def _notify(self):
        if self.runtime.closed or self._notifying:
            return
        self._notifying = True
        try:
            self.runtime.publish()
        except Exception as err:
            _LOGGER.debug("AOS phone status listener failed: %s", type(err).__name__)
        finally:
            self._notifying = False

    async def _save(self):
        if not self._storage_ready:
            return False
        try:
            if self.runtime.hass.state is CoreState.stopping:
                await self.store.async_save(self._stored())
            else:
                await async_save_confirmed(self.store, self._stored())
        except Exception as err:
            self._storage_error = f"Phone status storage could not be saved ({type(err).__name__}). New updates are paused; cleanup is still attempted."
            self._storage_retry = self._now() + FAILURE_COOLDOWN_SECONDS
            _LOGGER.warning("AOS phone status storage could not be saved: %s", type(err).__name__)
            return False
        self._storage_error, self._storage_retry = "", 0
        return True

    async def _request(self, target, payload, *, clear=False):
        record, now = self._record(target), self._now()
        retry_key = "clear_retry" if clear else "normal_retry"
        if not self._available(target):
            record["error"] = "Selected mobile notification service is unavailable."
            record[retry_key] = now + FAILURE_COOLDOWN_SECONDS
            return False
        record["last_request"] = now
        if not clear:
            # Throttle from the actual request, not a reservation that may
            # have waited on storage. The completed ledger write retains it.
            record["last_normal"] = now
        try:
            async with asyncio.timeout(REQUEST_TIMEOUT):
                await self.runtime.hass.services.async_call(
                    "notify", target.partition(".")[2], payload, blocking=True
                )
        except Exception as err:
            record["error"] = (
                f"Notification service request failed ({type(err).__name__}); phone delivery is unknown."
            )
            record[retry_key] = self._now() + FAILURE_COOLDOWN_SECONDS
            return False
        record["last_completed"] = self._now()
        record["error"], record[retry_key] = "", 0
        return True

    async def _clear(self, target, *, force=False, persist=True):
        if target not in self._active:
            return
        if not force and self._view()["eligible"] and target in self._targets():
            return  # a later enable/selection change superseded a queued clear
        if not force and self._record(target).get("clear_retry", 0) > self._now():
            return
        self._record(target)["signature"] = ""
        if await self._request(
            target, {"message": "clear_notification", "data": {"tag": self.tag}}, clear=True
        ):
            self._active.discard(target)
            self._record(target)["signature"] = ""
        if persist:
            await self._save()

    async def _normal(self, target):
        view, now = self._view(), self._now()
        if (
            not view["eligible"]
            or target not in self._targets()
            or self._closing
            or not self._storage_ready
            or self._storage_error
        ):
            return
        record = self._record(target)
        if target not in self._records:
            return
        if target in self._active and record.get("signature") == view["signature"]:
            return
        if max(record.get("normal_retry", 0), record.get("last_normal", 0) + MIN_UPDATE_SECONDS) > now:
            return
        if self._counts.get(target, 0) >= DAILY_REQUEST_LIMIT:
            record["error"] = "Daily phone update budget reached; waiting for the next UTC day."
            return
        if not self._available(target):
            record["error"] = "Selected mobile notification service is unavailable."
            record["normal_retry"] = now + FAILURE_COOLDOWN_SECONDS
            return
        if target not in self._active and len(self._active) >= MAX_ACTIVE_TARGETS:
            record["error"] = "Pending phone cleanup limit reached; new activities are paused."
            return
        if target not in self._counts and len(self._counts) >= MAX_RECORDS:
            record["error"] = "Phone request ledger is full for this UTC day."
            return
        # Reserve conservatively before I/O. A crash or changed authorization
        # may use a budget slot without sending; it can never exceed the cap.
        self._active.add(target)
        self._counts[target] = self._counts.get(target, 0) + 1
        record["last_normal"] = now
        # A failed request may have reached the phone. An older successful
        # signature cannot prove what is now displayed, including A→B→A changes.
        record["signature"] = ""
        reserved_day = self._day
        if not await self._save():
            return
        if reserved_day != self.runtime.now().astimezone(UTC).date().isoformat():
            # Never charge a request after midnight to yesterday's budget.
            # A later attempt reserves a slot for the new UTC day.
            self._roll_day()
            return
        latest = self._view()
        if not latest["eligible"] or target not in self._targets() or self._closing:
            return
        # Nothing is awaited between this latest authorization check and call.
        if await self._request(target, latest["payload"]):
            record["signature"] = latest["signature"]
        await self._save()

    async def _sync(self):
        self._roll_day()
        view = self._view()
        desired = set(self._targets()) if view["eligible"] else set()
        for target in sorted(self._active - desired):
            if self._closing:
                return
            await self._clear(target)
        if self._closing:
            return
        if self._storage_error and self._storage_ready and self._now() >= self._storage_retry:
            await self._save()
        if not self._storage_ready or self._storage_error:
            return
        for target in self._targets():
            if self._closing:
                return
            await self._normal(target)

    def _arm_next(self):
        if self._closing or self._closed:
            return
        now, view = self._now(), self._view()
        desired = set(self._targets()) if view["eligible"] else set()
        deadlines = []
        for key in ("window", "next_window"):
            if view[key]:
                deadlines.append(view[key]["end"] if key == "window" else view[key]["start"])
        for target in self._active - desired:
            deadlines.append(max(now + 0.001, self._record(target).get("clear_retry", 0)))
        if desired:
            utc = self.runtime.now().astimezone(UTC)
            midnight = datetime.combine(utc.date() + timedelta(days=1), time.min, UTC).timestamp()
            local = self.runtime.now().astimezone(self.runtime.tz)
            local_midnight = datetime.combine(
                local.date() + timedelta(days=1), time.min, self.runtime.tz
            ).timestamp()
            deadlines.append(local_midnight)
            for target in desired:
                record = self._record(target)
                if target in self._active and record.get("signature") == view["signature"]:
                    continue
                if self._counts.get(target, 0) >= DAILY_REQUEST_LIMIT:
                    deadlines.append(midnight)
                elif not self._storage_ready:
                    continue
                elif self._storage_error:
                    deadlines.append(max(now + COALESCE_SECONDS, self._storage_retry))
                elif target not in self._active and len(self._active) >= MAX_ACTIVE_TARGETS:
                    continue
                elif target not in self._counts and len(self._counts) >= MAX_RECORDS:
                    deadlines.append(midnight)
                elif target not in self._records:
                    continue
                else:
                    deadlines.append(
                        max(
                            now + COALESCE_SECONDS,
                            record.get("normal_retry", 0),
                            record.get("last_normal", 0) + MIN_UPDATE_SECONDS,
                        )
                    )
        if self._requested:
            deadlines.append(now + COALESCE_SECONDS)
        if deadlines:
            self._schedule(min(deadlines))

    async def _run(self):
        task = asyncio.current_task()
        try:
            while not self._closing:
                self._requested = False
                await self._sync()
                if not self._requested:
                    break
            self._worker_error = ""
        except asyncio.CancelledError:
            raise
        except Exception as err:
            self._worker_error = (
                f"Phone status update failed ({type(err).__name__}). Lighting continues independently."
            )
            _LOGGER.warning("AOS phone status worker failed: %s", type(err).__name__)
        finally:
            if self._worker is task:
                self._worker = None
            self._notify()
            try:
                self._arm_next()
            except Exception as err:
                _LOGGER.debug("AOS phone status scheduling failed: %s", type(err).__name__)

    async def async_close(self):
        if self._closed:
            return
        self._closing = True
        self.runtime.listeners.discard(self.request_update)
        if self._timer:
            self._timer()
            self._timer, self._timer_at = None, None
        if self._worker and self._worker is not asyncio.current_task():
            await asyncio.shield(self._worker)
        # No normal request can follow these clears. Different phones can be
        # cleared concurrently after the serial worker has drained; persist one
        # combined result to avoid racing confirmed Store writes.
        await asyncio.gather(*(self._clear(t, force=True, persist=False) for t in sorted(self._active)))
        if self._active or self._records:
            await self._save()
        self._closed = True

    def candidates(self):
        targets = set(self._targets())
        targets.update(
            f"notify.{name}"
            for name in self.runtime.hass.services.async_services_for_domain("notify")
            if PHONE_TARGET.fullmatch(f"notify.{name}")
        )
        return [
            {"id": target, "name": _target_name(target), "available": self._available(target)}
            for target in sorted(targets)
        ]

    def snapshot(self):
        view, now = self._view(), self._now()
        error = (
            self._storage_error or getattr(self.runtime.preferences, "phone_error", "") or self._worker_error
        )
        status = (
            "closed"
            if self._closed
            else "closing"
            if self._closing
            else "storage_error"
            if error
            else "disabled"
            if not view["enabled"]
            else "aos_disabled"
            if not self.runtime.enabled
            else "active"
            if view["eligible"]
            else "outside_window"
        )
        today = self.runtime.now().astimezone(UTC).date().isoformat()
        selected = set(self._targets())
        targets = []
        for target in sorted(selected | self._active):
            record = self._records.get(target, {})
            clearing = target in self._active and (target not in selected or not view["eligible"])
            cooldown = record.get("clear_retry" if clearing else "normal_retry", 0)
            targets.append(
                {
                    "id": target,
                    "name": _target_name(target),
                    "available": self._available(target),
                    "active": target in self._active,
                    "requests_today": self._counts.get(target, 0) if self._day == today else 0,
                    "last_request": _iso(record.get("last_request")),
                    "last_completed": _iso(record.get("last_completed")),
                    "error": record.get("error", ""),
                    "cooldown_until": _iso(cooldown) if cooldown > now else None,
                }
            )
        return {
            "enabled": view["enabled"],
            "eligible": view["eligible"],
            "status": status,
            "preview": view["preview"],
            "window": view["window"],
            "next_window": view["next_window"],
            "targets": targets,
            "daily_limit": DAILY_REQUEST_LIMIT,
            "error": error,
            "next_update": _iso(self._timer_at),
        }
