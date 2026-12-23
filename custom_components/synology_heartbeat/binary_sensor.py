"""Binary sensors."""

from __future__ import annotations

from homeassistant.components.binary_sensor import BinarySensorDeviceClass, BinarySensorEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback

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

    known: set[str] = set()

    @callback
    def add_ups() -> None:
        new: list = []
        for nas_id in manager.devices:
            if nas_id in known or not manager.records.get(nas_id, {}).get("has_ups"):
                continue
            known.add(nas_id)
            new.append(OnBatterySensor(manager, nas_id, "on_battery"))
        if new:
            async_add_entities(new)

    add_ups()
    entry.async_on_unload(manager.async_add_listener(add_ups))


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


class OnBatterySensor(NasEntity, BinarySensorEntity):
    _attr_name = "On battery"
    _attr_device_class = BinarySensorDeviceClass.PROBLEM

    @property
    def is_on(self) -> bool | None:
        return self.record.get("on_battery")


class UpdateAvailableSensor(NasEntity, BinarySensorEntity):
    _attr_name = "Update available"
    _attr_device_class = BinarySensorDeviceClass.UPDATE

    @property
    def is_on(self) -> bool | None:
        return has_updates(self.record) if "updates" in self.record else None
