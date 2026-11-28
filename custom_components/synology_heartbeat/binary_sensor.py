"""Binary sensors."""

from __future__ import annotations

from homeassistant.components.binary_sensor import BinarySensorDeviceClass, BinarySensorEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant

from .entity import NasEntity
from .parser import has_updates


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, async_add_entities) -> None:
    manager = entry.runtime_data
    entities: list = []
    for nas_id in manager.devices:
        entities += [
            ConnectivitySensor(manager, nas_id, "connectivity"),
            VolumeProblemSensor(manager, nas_id, "volume_problem"),
            UpdateAvailableSensor(manager, nas_id, "update_available"),
        ]
    async_add_entities(entities)


class ConnectivitySensor(NasEntity, BinarySensorEntity):
    _attr_name = "Connectivity"
    _attr_device_class = BinarySensorDeviceClass.CONNECTIVITY

    @property
    def is_on(self) -> bool | None:
        return not self.record["offline"] if "offline" in self.record else None


class VolumeProblemSensor(NasEntity, BinarySensorEntity):
    _attr_name = "Volume problem"
    _attr_device_class = BinarySensorDeviceClass.PROBLEM

    @property
    def is_on(self) -> bool | None:
        return not self.record["mounted"] if "mounted" in self.record else None


class UpdateAvailableSensor(NasEntity, BinarySensorEntity):
    _attr_name = "Update available"
    _attr_device_class = BinarySensorDeviceClass.UPDATE

    @property
    def is_on(self) -> bool | None:
        return has_updates(self.record) if "updates" in self.record else None
