"""Bounded, observational door journal while the AOS enable switch is on."""

import asyncio
import logging
from collections import deque
from datetime import UTC, datetime

from homeassistant.core import CoreState, callback
from homeassistant.helpers.event import async_track_state_change_event
from homeassistant.helpers.storage import Store

from .const import DOMAIN
from .entity import is_own_entity
from .persistence import async_save_confirmed
from .preferences import DOOR_ENTITY

_LOGGER = logging.getLogger(__name__)
DOOR_EVENT_LIMIT = 500
CONTACT_CLASSES = {"door", "garage_door", "opening", "window"}
COVER_CLASSES = {"door", "garage", "gate"}


def reported_door_state(entity, state):
    if state is None:
        return "unavailable"
    if entity.startswith("binary_sensor."):
        return {"on": "open", "off": "closed"}.get(state.state, state.state)
    return state.state


class DoorActivity:
    """Never calls a device service, alters interlocks, or enters training data."""

    def __init__(self, runtime):
        self.runtime = runtime
        self.store = Store(
            runtime.hass,
            1,
            f"{DOMAIN}.doors.{runtime.entry.entry_id}",
            private=True,
            atomic_writes=True,
        )
        self.events = deque(maxlen=DOOR_EVENT_LIMIT)
        self.selected = []
        self.stable = {}
        self.epochs = {}
        self.unsubscribe = None
        self.write_task = None
        self.dirty = False
        self.storage_ready = True
        self.error = ""

    async def async_load(self):
        try:
            saved = await self.store.async_load() or {}
            if not isinstance(saved, dict) or not isinstance(saved.get("events", []), list):
                raise ValueError("Invalid door activity journal")
            for item in saved.get("events", [])[:DOOR_EVENT_LIMIT]:
                if not isinstance(item, dict):
                    continue
                entity, state, stamp = item.get("entity"), item.get("state"), item.get("time")
                if not isinstance(entity, str) or not DOOR_ENTITY.fullmatch(entity):
                    continue
                if state not in {"open", "closed"} or not isinstance(stamp, str):
                    continue
                try:
                    parsed = datetime.fromisoformat(stamp)
                except ValueError:
                    continue
                if parsed.tzinfo is None or type(item.get("dry_run")) is not bool:
                    continue
                self.events.append(
                    {
                        "time": parsed.astimezone(UTC).isoformat(),
                        "entity": entity,
                        "state": state,
                        "dry_run": item["dry_run"],
                    }
                )
        except Exception as err:
            self.storage_ready = False
            self.error = f"Door history could not be loaded ({type(err).__name__}). New events are visible for this session only."
            _LOGGER.warning("AOS door history could not be loaded: %s", type(err).__name__)

    def configure(self, entities):
        self.stop()
        retained = set(self.selected).intersection(entities)
        self.selected = list(entities)
        # Adding another sensor must not lose a known cover's in-progress move.
        self.stable = {e: self.stable[e] for e in retained}
        self.epochs = {e: self.epochs[e] for e in retained}
        self._baseline(e for e in self.selected if e not in retained)
        if self.selected and not self.runtime.closed:
            self.unsubscribe = async_track_state_change_event(
                self.runtime.hass, self.selected, self.state_changed
            )

    def stop(self):
        if self.unsubscribe:
            self.unsubscribe()
            self.unsubscribe = None

    def rebaseline(self):
        """Enabling does not invent transitions that happened while disabled."""
        self.stable = {}
        self.epochs = {}
        self._baseline(self.selected)

    def _baseline(self, entities):
        now = self.runtime.now()
        for entity in entities:
            state = reported_door_state(entity, self.runtime.hass.states.get(entity))
            self.stable[entity] = state if state in {"open", "closed"} else None
            self.epochs[entity] = now

    @callback
    def state_changed(self, event):
        r = self.runtime
        entity = event.data["entity_id"]
        if r.closed or entity not in self.selected or event.time_fired < self.epochs[entity]:
            return
        state = reported_door_state(entity, event.data.get("new_state"))
        previous = self.stable.get(entity)
        if state not in {"open", "closed"}:
            if not (entity.startswith("cover.") and state in {"opening", "closing"}):
                self.stable[entity] = None
            return
        self.stable[entity] = state
        if not r.enabled or previous not in {"open", "closed"} or previous == state:
            return
        self.events.appendleft(
            {
                "time": event.time_fired.astimezone(UTC).isoformat(),
                "entity": entity,
                "state": state,
                "dry_run": r.dry_run,
            }
        )
        self.dirty = True
        if self.storage_ready and (not self.write_task or self.write_task.done()):
            self.write_task = r.spawn(self._persist_changes(), "door history")
        r.publish()

    async def _persist_changes(self):
        task = asyncio.current_task()
        try:
            while self.dirty and not self.runtime.closed:
                await asyncio.sleep(1)
                if not await self.async_flush():
                    return
        finally:
            if self.write_task is task:
                self.write_task = None

    async def async_flush(self):
        if not self.dirty or not self.storage_ready:
            return True
        self.dirty = False
        try:
            data = {"events": list(self.events)}
            if self.runtime.hass.state is CoreState.stopping:
                # During HA shutdown Store defers writes to FINAL_WRITE. There
                # is no active dashboard acknowledgement to verify at this point.
                await self.store.async_save(data)
            else:
                await async_save_confirmed(self.store, data)
        except asyncio.CancelledError:
            self.dirty = True
            raise
        except Exception as err:
            self.dirty = True
            self.error = (
                f"Door history could not be saved ({type(err).__name__}). New events may be lost on restart."
            )
            _LOGGER.warning("AOS door history could not be saved: %s", type(err).__name__)
            self.runtime.publish()
            return False
        self.error = ""
        self.runtime.publish()
        return True

    def describe(self, entity):
        state = self.runtime.hass.states.get(entity)
        return {
            "id": entity,
            "name": state.name if state else entity,
            "state": reported_door_state(entity, state),
            "device_class": state.attributes.get("device_class", "") if state else "",
        }

    def candidates(self):
        ids = set(self.selected)
        for state in self.runtime.hass.states.async_all():
            entity = state.entity_id
            kind = state.attributes.get("device_class")
            if (entity.startswith("binary_sensor.") and kind in CONTACT_CLASSES) or (
                entity.startswith("cover.") and kind in COVER_CLASSES
            ):
                if not is_own_entity(self.runtime.hass, entity):
                    ids.add(entity)
        return sorted((self.describe(e) for e in ids), key=lambda row: (row["name"].casefold(), row["id"]))

    def snapshot(self):
        return {
            "logging": self.runtime.enabled and not self.runtime.closed,
            "events": list(self.events),
            "limit": DOOR_EVENT_LIMIT,
            "sensors": [self.describe(e) for e in self.selected],
            "error": self.error,
        }
