"""State, persistence, offline detection and events."""

from __future__ import annotations

from collections.abc import Callable
from datetime import timedelta
import time
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.event import async_track_time_interval
from homeassistant.helpers.storage import Store

from .const import (
    CONF_DEVICES,
    CONF_LOW_SPACE,
    CONF_OFFLINE_MINUTES,
    CONF_WEBHOOK_ID,
    DEFAULT_LOW_SPACE,
    DEFAULT_OFFLINE_MINUTES,
    DOMAIN,
    EVENT_LOW_SPACE,
    EVENT_NEW_NAS,
    EVENT_OFFLINE,
    EVENT_ONLINE,
    EVENT_ON_BATTERY,
    EVENT_POWER_RESTORED,
    EVENT_UPDATES,
    EVENT_VOLUME_PROBLEM,
    MAX_PENDING,
    STARTUP_GRACE_MINUTES,
)
from .parser import grouped_updates, has_updates, hostname_of, parse_payload


class HeartbeatManager:
    """Keeps what every NAS last reported."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        self.hass = hass
        self.webhook_id: str = entry.options[CONF_WEBHOOK_ID]
        self.devices: dict[str, dict] = dict(entry.options.get(CONF_DEVICES, {}))
        self.offline_minutes = int(
            entry.options.get(CONF_OFFLINE_MINUTES, DEFAULT_OFFLINE_MINUTES)
        )
        self.low_space = float(entry.options.get(CONF_LOW_SPACE, DEFAULT_LOW_SPACE))
        self.records: dict[str, dict] = {}
        self.pending: dict[str, dict] = {}
        self._store: Store = Store(hass, 1, f"{DOMAIN}.{entry.entry_id}")
        self._listeners: list[Callable[[], None]] = []
        self._unsub: Callable[[], None] | None = None
        self._started = time.time()

    async def async_start(self) -> None:
        data = await self._store.async_load() or {}
        self.records = {
            k: v for k, v in data.get("records", {}).items() if k in self.devices
        }
        self.pending = data.get("pending", {})
        # Apply heartbeats from hostnames that have been approved since they arrived.
        for host in list(self.pending):
            if (nas_id := self.find(host)) is not None:
                item = self.pending.pop(host)
                self._apply(nas_id, item["payload"], item["seen"])
        await self._async_save()
        self._unsub = async_track_time_interval(
            self.hass, self._async_check, timedelta(minutes=1)
        )

    async def async_stop(self) -> None:
        if self._unsub:
            self._unsub()
            self._unsub = None
        await self._async_save()

    async def async_dismiss(self, hostname: str) -> None:
        """Forget a hostname that is waiting for approval."""
        self.pending.pop(hostname, None)
        await self._async_save()
        self._notify()

    async def _async_save(self) -> None:
        await self._store.async_save({"records": self.records, "pending": self.pending})

    @callback
    def async_add_listener(self, update: Callable[[], None]) -> Callable[[], None]:
        self._listeners.append(update)
        return lambda: self._listeners.remove(update)

    def _notify(self) -> None:
        for update in list(self._listeners):
            update()

    def find(self, hostname: str) -> str | None:
        wanted = hostname.casefold()
        for nas_id, device in self.devices.items():
            if wanted in (h.casefold() for h in device.get("hostnames", [])):
                return nas_id
        return None

    def name(self, nas_id: str) -> str:
        return self.devices[nas_id]["name"]

    def is_low(self, record: dict) -> bool:
        free = record.get("free_pct")
        return free is not None and free < self.low_space

    async def async_process(self, payload: Any) -> bool:
        """Handle one heartbeat. Returns False if it is not usable."""
        host = hostname_of(payload)
        if not host:
            return False
        now = time.time()
        if (nas_id := self.find(host)) is None:
            is_new = host not in self.pending
            if is_new and len(self.pending) >= MAX_PENDING:
                return False
            self.pending[host] = {"payload": payload, "seen": now}
            if is_new:
                self.hass.bus.async_fire(EVENT_NEW_NAS, {"hostname": host})
        else:
            self._apply(nas_id, payload, now)
        await self._async_save()
        self._notify()
        return True

    def _apply(self, nas_id: str, payload: dict, seen: float) -> None:
        old = self.records.get(nas_id, {})
        new = {**old, **parse_payload(payload), "last_seen": seen, "offline": False}
        self.records[nas_id] = new
        base = {"nas_id": nas_id, "name": self.name(nas_id)}

        if old.get("offline"):
            minutes = int((seen - old["last_seen"]) // 60)
            self.hass.bus.async_fire(EVENT_ONLINE, {**base, "down_minutes": minutes})
        if not new["mounted"] and old.get("mounted", True):
            self.hass.bus.async_fire(EVENT_VOLUME_PROBLEM, base)
        if self.is_low(new) and not self.is_low(old):
            self.hass.bus.async_fire(EVENT_LOW_SPACE, {**base, "free_percent": new["free_pct"]})
        # The latch survives unreadable polls, so each outage alerts once.
        on_battery = new.get("on_battery")
        if on_battery is not None and on_battery != old.get("battery_alerted", False):
            new["battery_alerted"] = on_battery
            self.hass.bus.async_fire(
                EVENT_ON_BATTERY if on_battery else EVENT_POWER_RESTORED,
                {
                    **base,
                    "charge": new.get("ups_charge"),
                    "runtime_minutes": new.get("ups_runtime"),
                },
            )
        if has_updates(new) and new.get("updates") != old.get("updates"):
            self.hass.bus.async_fire(
                EVENT_UPDATES,
                {**base, "updates": new["updates"], "message": self.updates_message()},
            )

    async def _async_check(self, _now: Any = None) -> None:
        now = time.time()
        grace = min(STARTUP_GRACE_MINUTES, self.offline_minutes) * 60
        if now - self._started < grace:
            return
        changed = False
        for nas_id, record in self.records.items():
            if record.get("offline"):
                continue
            if now - record["last_seen"] <= self.offline_minutes * 60:
                continue
            record["offline"] = True
            changed = True
            self.hass.bus.async_fire(
                EVENT_OFFLINE,
                {"nas_id": nas_id, "name": self.name(nas_id), "last_seen": record["last_seen"]},
            )
        if changed:
            await self._async_save()
            self._notify()

    def updates_message(self) -> str:
        return grouped_updates(
            [
                (self.name(nas_id), record["updates"])
                for nas_id, record in self.records.items()
                if has_updates(record)
            ]
        )

    def summary(self) -> dict:
        def names(test: Callable[[dict], bool]) -> list[str]:
            return sorted(self.name(i) for i, r in self.records.items() if test(r))

        offline = names(lambda r: bool(r.get("offline")))
        volume = names(lambda r: r.get("mounted") is False)
        low = names(self.is_low)
        battery = names(lambda r: r.get("on_battery") is True)
        return {
            "problem_count": len(set(offline) | set(volume) | set(low) | set(battery)),
            "offline": offline,
            "volume_problem": volume,
            "low_space": low,
            "on_battery": battery,
            "updates": names(has_updates),
            "updates_message": self.updates_message(),
            "waiting_for_approval": sorted(self.pending),
        }
