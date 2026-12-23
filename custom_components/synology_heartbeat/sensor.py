"""Sensors."""

from __future__ import annotations

from datetime import datetime, timezone

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity, SensorStateClass
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import PERCENTAGE, UnitOfTime
from homeassistant.core import HomeAssistant, callback

from .entity import NasEntity, SummaryEntity


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, async_add_entities) -> None:
    manager = entry.runtime_data
    entities: list = [ProblemsSensor(manager, entry.entry_id, "problems")]
    for nas_id in manager.devices:
        entities += [
            LastSeenSensor(manager, nas_id, "last_seen"),
            FreeSpaceSensor(manager, nas_id, "free_space"),
            DsmVersionSensor(manager, nas_id, "dsm_version"),
            UpdatesSensor(manager, nas_id, "updates"),
        ]
    async_add_entities(entities)

    # UPS entities only for a NAS that has reported a battery backup.
    known: set[str] = set()

    @callback
    def add_ups() -> None:
        new: list = []
        for nas_id in manager.devices:
            if nas_id in known or not manager.records.get(nas_id, {}).get("has_ups"):
                continue
            known.add(nas_id)
            new += [
                UpsStatusSensor(manager, nas_id, "ups_status"),
                UpsChargeSensor(manager, nas_id, "ups_charge"),
                UpsRuntimeSensor(manager, nas_id, "ups_runtime"),
                UpsLoadSensor(manager, nas_id, "ups_load"),
            ]
        if new:
            async_add_entities(new)

    add_ups()
    entry.async_on_unload(manager.async_add_listener(add_ups))


class LastSeenSensor(NasEntity, SensorEntity):
    _attr_name = "Last seen"
    _attr_device_class = SensorDeviceClass.TIMESTAMP

    @property
    def native_value(self) -> datetime | None:
        seen = self.record.get("last_seen")
        return datetime.fromtimestamp(seen, tz=timezone.utc) if seen else None


class FreeSpaceSensor(NasEntity, SensorEntity):
    _attr_name = "Free space"
    _attr_icon = "mdi:harddisk"
    _attr_native_unit_of_measurement = PERCENTAGE
    _attr_state_class = SensorStateClass.MEASUREMENT

    @property
    def native_value(self) -> float | None:
        return self.record.get("free_pct")

    @property
    def extra_state_attributes(self) -> dict:
        return {k: self.record.get(k) for k in ("size_gb", "free_gb")}


class DsmVersionSensor(NasEntity, SensorEntity):
    _attr_name = "DSM version"
    _attr_icon = "mdi:nas"

    @property
    def native_value(self) -> str | None:
        return self.record.get("dsm")


class UpdatesSensor(NasEntity, SensorEntity):
    _attr_name = "Pending updates"
    _attr_icon = "mdi:package-up"

    @property
    def native_value(self) -> str | None:
        return self.record.get("updates")


class UpsStatusSensor(NasEntity, SensorEntity):
    _attr_name = "UPS status"
    _attr_icon = "mdi:power-plug-battery"

    @property
    def native_value(self) -> str | None:
        return self.record.get("ups_status")

    @property
    def extra_state_attributes(self) -> dict:
        return {"model": self.record.get("ups_model")}


class UpsChargeSensor(NasEntity, SensorEntity):
    _attr_name = "UPS charge"
    _attr_device_class = SensorDeviceClass.BATTERY
    _attr_native_unit_of_measurement = PERCENTAGE
    _attr_state_class = SensorStateClass.MEASUREMENT

    @property
    def native_value(self) -> float | None:
        return self.record.get("ups_charge")


class UpsRuntimeSensor(NasEntity, SensorEntity):
    _attr_name = "UPS runtime"
    _attr_device_class = SensorDeviceClass.DURATION
    _attr_native_unit_of_measurement = UnitOfTime.MINUTES
    _attr_state_class = SensorStateClass.MEASUREMENT

    @property
    def native_value(self) -> int | None:
        return self.record.get("ups_runtime")


class UpsLoadSensor(NasEntity, SensorEntity):
    _attr_name = "UPS load"
    _attr_icon = "mdi:gauge"
    _attr_native_unit_of_measurement = PERCENTAGE
    _attr_state_class = SensorStateClass.MEASUREMENT

    @property
    def native_value(self) -> float | None:
        return self.record.get("ups_load")


class ProblemsSensor(SummaryEntity, SensorEntity):
    """Number of NAS devices that are offline, unmounted, low on space or on battery."""

    _attr_name = "Problems"
    _attr_icon = "mdi:nas"

    @property
    def native_value(self) -> int:
        return self.manager.summary()["problem_count"]

    @property
    def extra_state_attributes(self) -> dict:
        summary = self.manager.summary()
        summary.pop("problem_count")
        return summary
