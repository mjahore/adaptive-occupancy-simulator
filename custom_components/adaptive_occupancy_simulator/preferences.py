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
PHONE_SERVICE = re.compile(r"notify\.mobile_app_[a-z0-9_]+")
PHONE_PATH = re.compile(r"/(?:[A-Za-z0-9][A-Za-z0-9_/-]*)?")


def default_phone_settings():
    return {"enabled": False, "targets": [], "dashboard_path": "/lovelace", "countdown": False}


def validate_phone_settings(values):
    """A phone preference cannot address a broadcast or arbitrary HA service."""
    if not isinstance(values, dict) or set(values) != set(default_phone_settings()):
        raise ValueError("Provide enabled, targets, dashboard_path and countdown for phone status")
    if type(values["enabled"]) is not bool or type(values["countdown"]) is not bool:
        raise ValueError("Phone status enabled/countdown must be true or false")
    targets = values["targets"]
    if not isinstance(targets, list) or len(targets) > 4:
        raise ValueError("Select up to four Companion app phones")
    if any(not isinstance(target, str) or not PHONE_SERVICE.fullmatch(target) for target in targets):
        raise ValueError("Phone status accepts only individual notify.mobile_app_* actions")
    if len(set(targets)) != len(targets):
        raise ValueError("Select each phone only once")
    if values["enabled"] and not targets:
        raise ValueError("Select a phone before enabling phone status")
    path = values["dashboard_path"]
    if not isinstance(path, str) or len(path) > 256 or not PHONE_PATH.fullmatch(path):
        raise ValueError(
            "Use a local dashboard path such as /dashboard-aos/overview, without a query or fragment"
        )
    return {**values, "targets": list(targets)}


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
        self.phone_status = default_phone_settings()
        self.phone_error = ""
        self.error = ""

    def snapshot(self):
        return {
            "revision": self.revision,
            "light_biases": {e: self.light_biases.get(e, 0.0) for e in self.runtime.config["lights"]},
            "door_sensors": list(self.door_sensors),
            "phone_status": {**self.phone_status, "targets": list(self.phone_status["targets"])},
            "phone_error": self.phone_error,
            "error": self.error,
        }

    async def async_load(self):
        # A repeated load must never retain an earlier notification opt-in if
        # the new file cannot be validated, including outer storage failures.
        self.phone_status = default_phone_settings()
        self.phone_error = ""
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
            try:
                self.phone_status = validate_phone_settings(
                    saved.get("phone_status", default_phone_settings())
                )
                self.phone_error = ""
            except ValueError:
                # A malformed optional notification setting must not reset the
                # existing light preferences or door selection on upgrade.
                self.phone_status = default_phone_settings()
                self.phone_error = "Saved phone settings could not be loaded. Phone status is disabled."
        except Exception as err:
            # Optional dashboard settings cannot suspend reliable lighting.
            self.error = (
                f"Saved preferences could not be loaded ({type(err).__name__}). Baseline settings are in use."
            )
            _LOGGER.warning("AOS dashboard preferences could not be loaded: %s", type(err).__name__)

    async def async_update(
        self, *, expected_revision, light_biases=None, door_sensors=None, phone_status=None
    ):
        async with self.lock:
            if self.runtime.closed or self.runtime.hass.state is CoreState.stopping:
                raise RuntimeError("AOS was reloaded; refresh the dashboard")
            if type(expected_revision) is not int or expected_revision != self.revision:
                raise PreferencesConflict(
                    "Preferences changed in another dashboard. Discard and reload before saving."
                )
            if light_biases is None and door_sensors is None and phone_status is None:
                raise ValueError("Provide lighting adjustments, door sensors or phone settings to save")
            biases = self.light_biases.copy()
            if light_biases is not None:
                biases.update(validate_biases(light_biases, self.runtime.config["lights"]))
                biases = {e: value for e, value in biases.items() if value}
            doors = (
                validate_doors(door_sensors, self.runtime.hass)
                if door_sensors is not None
                else list(self.door_sensors)
            )
            phone = validate_phone_settings(phone_status) if phone_status is not None else self.phone_status
            changed_biases = biases != self.light_biases
            changed_doors = doors != self.door_sensors
            changed_phone = phone != self.phone_status
            if (
                not changed_biases
                and not changed_doors
                and not changed_phone
                and not self.error
                and not self.phone_error
            ):
                return self.snapshot()
            data = {
                "revision": self.revision + 1,
                "light_biases": biases,
                "door_sensors": doors,
                "phone_status": phone,
            }
            await async_save_confirmed(self.store, data)
            # An unload waits for this lock; it must not gain a new subscription.
            if self.runtime.closed or self.runtime.hass.state is CoreState.stopping:
                raise RuntimeError("AOS was reloaded; refresh the dashboard")
            self.revision = data["revision"]
            self.light_biases, self.door_sensors = biases, doors
            self.phone_status = phone
            self.phone_error = ""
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
