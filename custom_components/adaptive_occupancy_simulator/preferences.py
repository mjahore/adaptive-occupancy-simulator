"""Persistent dashboard preferences, separate from learning and authorization."""

import asyncio
import logging
import math
import re

from homeassistant.core import CoreState
from homeassistant.helpers.storage import Store

from .const import DOMAIN
from .entity import is_own_entity
from .persistence import async_save_confirmed

_LOGGER = logging.getLogger(__name__)
MAX_DOORS = 48
DOOR_ENTITY = re.compile(r"(?:binary_sensor|cover)\.[a-z0-9_]+")


class PreferencesConflict(ValueError):
    """A dashboard is editing an older settings revision."""


def validate_biases(values, lights):
    """Validate a partial update; zero remains a neutral, optional entry."""
    if not isinstance(values, dict) or any(entity not in lights for entity in values):
        raise ValueError("Lighting preferences must refer to configured lighting targets")
    result = {}
    for entity, value in values.items():
        if type(value) not in {int, float} or not -1 <= value <= 1 or not math.isfinite(value):
            raise ValueError("Each lighting adjustment must be a finite number from -1.0 to +1.0")
        result[entity] = float(value)
    return result


def validate_doors(values, hass):
    """Only explicitly selected contact/cover entities can be monitored."""
    if not isinstance(values, list) or len(values) > MAX_DOORS:
        raise ValueError(f"Select at most {MAX_DOORS} door sensors")
    if any(not isinstance(entity, str) or not DOOR_ENTITY.fullmatch(entity) for entity in values):
        raise ValueError("Door monitoring accepts binary_sensor and cover entities")
    if len(set(values)) != len(values) or any(is_own_entity(hass, entity) for entity in values):
        raise ValueError("Select each door once; AOS controls cannot be door sensors")
    return list(values)


class DashboardPreferences:
    """Save atomically before exposing a new preference revision to the runtime."""

    def __init__(self, runtime):
        self.runtime = runtime
        self.store = Store(
            runtime.hass,
            1,
            f"{DOMAIN}.preferences.{runtime.entry.entry_id}",
            private=True,
            atomic_writes=True,
        )
        self.lock = asyncio.Lock()
        self.revision = 0
        self.light_biases = {}
        self.door_sensors = []
        self.error = ""

    def snapshot(self):
        return {
            "revision": self.revision,
            "light_biases": {e: self.light_biases.get(e, 0.0) for e in self.runtime.config["lights"]},
            "door_sensors": list(self.door_sensors),
            "error": self.error,
        }

    async def async_load(self):
        try:
            saved = await self.store.async_load() or {}
            if not isinstance(saved, dict):
                raise ValueError("Invalid stored preferences")
            revision = saved.get("revision", 0)
            if type(revision) is not int or revision < 0:
                raise ValueError("Invalid stored preference revision")
            biases = saved.get("light_biases", {})
            if not isinstance(biases, dict):
                raise ValueError("Invalid stored lighting preferences")
            # Removed lighting targets must not acquire preferences by position.
            biases = validate_biases(
                {e: value for e, value in biases.items() if e in self.runtime.config["lights"]},
                self.runtime.config["lights"],
            )
            doors = validate_doors(saved.get("door_sensors", []), self.runtime.hass)
            self.revision = revision
            self.light_biases = {e: value for e, value in biases.items() if value}
            self.door_sensors = doors
        except Exception as err:
            # Optional dashboard settings cannot suspend reliable lighting.
            self.error = (
                f"Saved preferences could not be loaded ({type(err).__name__}). Baseline settings are in use."
            )
            _LOGGER.warning("AOS dashboard preferences could not be loaded: %s", type(err).__name__)

    async def async_update(self, *, expected_revision, light_biases=None, door_sensors=None):
        async with self.lock:
            if self.runtime.closed or self.runtime.hass.state is CoreState.stopping:
                raise RuntimeError("AOS was reloaded; refresh the dashboard")
            if type(expected_revision) is not int or expected_revision != self.revision:
                raise PreferencesConflict(
                    "Preferences changed in another dashboard. Discard and reload before saving."
                )
            if light_biases is None and door_sensors is None:
                raise ValueError("Provide lighting adjustments or door sensors to save")
            biases = self.light_biases.copy()
            if light_biases is not None:
                biases.update(validate_biases(light_biases, self.runtime.config["lights"]))
                biases = {e: value for e, value in biases.items() if value}
            doors = (
                validate_doors(door_sensors, self.runtime.hass)
                if door_sensors is not None
                else list(self.door_sensors)
            )
            changed_biases = biases != self.light_biases
            changed_doors = doors != self.door_sensors
            if not changed_biases and not changed_doors and not self.error:
                return self.snapshot()
            data = {"revision": self.revision + 1, "light_biases": biases, "door_sensors": doors}
            await async_save_confirmed(self.store, data)
            # An unload waits for this lock; it must not gain a new subscription.
            if self.runtime.closed or self.runtime.hass.state is CoreState.stopping:
                raise RuntimeError("AOS was reloaded; refresh the dashboard")
            self.revision = data["revision"]
            self.light_biases, self.door_sensors = biases, doors
            self.error = ""
            if changed_doors:
                self.runtime.door_activity.configure(doors)
            if changed_biases:
                self.runtime.visual_cache = None
            self.runtime.publish()
            return self.snapshot()

    async def async_close(self):
        # Finish any in-flight write before a replacement runtime loads it.
        async with self.lock:
            pass
