"""Confirmed writes for the small, optional dashboard stores."""

from homeassistant.helpers.storage import Store


async def async_save_confirmed(store, data):
    """Check disk-backed data before reporting an explicit save as successful.

    Home Assistant's Store logs some write failures without raising them. A
    fresh Store avoids the writer's pending-data shortcut; a completed write
    also invalidates Home Assistant's startup storage cache for this key.
    """
    await store.async_save(data)
    reader = Store(store.hass, store.version, store.key, minor_version=store.minor_version, read_only=True)
    if await reader.async_load() != data:
        raise OSError("Stored dashboard data did not match the requested save")
