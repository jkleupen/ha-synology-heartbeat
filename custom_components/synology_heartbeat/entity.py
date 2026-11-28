"""Base entities."""

from __future__ import annotations

from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity import Entity

from .const import DOMAIN, TITLE
from .manager import HeartbeatManager


class _ManagedEntity(Entity):
    _attr_has_entity_name = True
    _attr_should_poll = False

    def __init__(self, manager: HeartbeatManager) -> None:
        self.manager = manager

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(self.manager.async_add_listener(self.async_write_ha_state))


class NasEntity(_ManagedEntity):
    """An entity that belongs to one NAS."""

    def __init__(self, manager: HeartbeatManager, nas_id: str, key: str) -> None:
        super().__init__(manager)
        self.nas_id = nas_id
        self._attr_unique_id = f"{nas_id}_{key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, nas_id)},
            name=manager.name(nas_id),
            manufacturer="Synology",
        )

    @property
    def record(self) -> dict:
        return self.manager.records.get(self.nas_id, {})


class SummaryEntity(_ManagedEntity):
    """An entity that covers every NAS."""

    def __init__(self, manager: HeartbeatManager, entry_id: str, key: str) -> None:
        super().__init__(manager)
        self._attr_unique_id = f"{entry_id}_{key}"
        self._attr_device_info = DeviceInfo(identifiers={(DOMAIN, entry_id)}, name=TITLE)
