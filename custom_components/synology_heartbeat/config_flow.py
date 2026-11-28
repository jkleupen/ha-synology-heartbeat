"""Setup and configuration screens."""

from __future__ import annotations

from typing import Any
import uuid

import voluptuous as vol

from homeassistant.components import webhook
from homeassistant.config_entries import ConfigEntry, ConfigFlow, ConfigFlowResult, OptionsFlow
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import selector

from .const import (
    CONF_DEVICES,
    CONF_LOW_SPACE,
    CONF_OFFLINE_MINUTES,
    CONF_WEBHOOK_ID,
    DEFAULT_LOW_SPACE,
    DEFAULT_OFFLINE_MINUTES,
    DOMAIN,
    TITLE,
)

NEW = "__new__"
DISMISS = "__dismiss__"


def _valid_webhook_id(value: str) -> bool:
    # Reject full URLs and the token at the end of a hooks.nabu.casa address,
    # which is not the same thing as the webhook ID.
    return len(value) >= 16 and "/" not in value and not value.startswith("gAAAA")


def _schema(webhook_id: str, offline: int, low: int) -> vol.Schema:
    return vol.Schema(
        {
            vol.Required(CONF_WEBHOOK_ID, default=webhook_id): str,
            vol.Required(CONF_OFFLINE_MINUTES, default=offline): vol.All(
                vol.Coerce(int), vol.Range(min=5, max=10080)
            ),
            vol.Required(CONF_LOW_SPACE, default=low): vol.All(
                vol.Coerce(int), vol.Range(min=1, max=90)
            ),
        }
    )


async def _webhook_url(hass: HomeAssistant, webhook_id: str) -> str:
    """Return the Nabu Casa cloudhook URL if possible, otherwise the normal URL."""
    if "cloud" in hass.config.components:
        from homeassistant.components import cloud

        try:
            if cloud.async_active_subscription(hass):
                return await cloud.async_get_or_create_cloudhook(hass, webhook_id)
        except Exception:  # noqa: BLE001 - fall back to the normal URL
            pass
    try:
        return webhook.async_generate_url(hass, webhook_id)
    except Exception:  # noqa: BLE001
        return f"/api/webhook/{webhook_id}"


class HeartbeatConfigFlow(ConfigFlow, domain=DOMAIN):
    VERSION = 1

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            user_input[CONF_WEBHOOK_ID] = user_input[CONF_WEBHOOK_ID].strip()
            if _valid_webhook_id(user_input[CONF_WEBHOOK_ID]):
                return self.async_create_entry(
                    title=TITLE, data={}, options={**user_input, CONF_DEVICES: {}}
                )
            errors[CONF_WEBHOOK_ID] = "invalid_webhook_id"
        return self.async_show_form(
            step_id="user",
            data_schema=_schema(
                webhook.async_generate_id(), DEFAULT_OFFLINE_MINUTES, DEFAULT_LOW_SPACE
            ),
            errors=errors,
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        return HeartbeatOptionsFlow()


class HeartbeatOptionsFlow(OptionsFlow):
    def __init__(self) -> None:
        self._editing: str | None = None

    @property
    def _devices(self) -> dict[str, dict]:
        return {
            k: {**v, "hostnames": list(v.get("hostnames", []))}
            for k, v in self.config_entry.options.get(CONF_DEVICES, {}).items()
        }

    @property
    def _pending(self) -> dict:
        manager = getattr(self.config_entry, "runtime_data", None)
        return manager.pending if manager else {}

    def _save(self, **changes: Any) -> ConfigFlowResult:
        return self.async_create_entry(data={**self.config_entry.options, **changes})

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        options = ["add_nas"]
        if self._devices:
            options.append("edit_nas")
        options += ["settings", "show_url"]
        return self.async_show_menu(step_id="init", menu_options=options)

    async def async_step_add_nas(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        pending = self._pending
        if not pending:
            return self.async_abort(reason="nothing_waiting")
        devices = self._devices
        errors: dict[str, str] = {}
        if user_input is not None:
            host, target = user_input["hostname"], user_input["target"]
            if target == DISMISS:
                manager = self.config_entry.runtime_data
                await manager.async_dismiss(host)
                return self.async_abort(reason="dismissed")
            name = (user_input.get("name") or "").strip() or host
            if target == NEW:
                if any(d["name"].casefold() == name.casefold() for d in devices.values()):
                    errors["name"] = "name_in_use"
                else:
                    devices[uuid.uuid4().hex] = {"name": name, "hostnames": [host]}
            else:
                devices[target]["hostnames"].append(host)
            if not errors:
                return self._save(**{CONF_DEVICES: devices})

        targets = [{"value": NEW, "label": "Add as a new NAS"}]
        targets += [
            {"value": k, "label": f"Another hostname for {v['name']}"} for k, v in devices.items()
        ]
        targets.append({"value": DISMISS, "label": "Dismiss"})
        return self.async_show_form(
            step_id="add_nas",
            errors=errors,
            data_schema=vol.Schema(
                {
                    vol.Required("hostname", default=sorted(pending)[0]): selector.SelectSelector(
                        selector.SelectSelectorConfig(options=sorted(pending))
                    ),
                    vol.Required("target", default=NEW): selector.SelectSelector(
                        selector.SelectSelectorConfig(options=targets)
                    ),
                    vol.Optional("name"): str,
                }
            ),
        )

    async def async_step_edit_nas(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is not None:
            self._editing = user_input["nas"]
            return await self.async_step_edit_details()
        choices = [{"value": k, "label": v["name"]} for k, v in self._devices.items()]
        return self.async_show_form(
            step_id="edit_nas",
            data_schema=vol.Schema(
                {
                    vol.Required("nas"): selector.SelectSelector(
                        selector.SelectSelectorConfig(options=choices)
                    )
                }
            ),
        )

    async def async_step_edit_details(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        devices = self._devices
        device = devices[self._editing]
        if user_input is not None:
            devices[self._editing] = {
                "name": user_input["name"].strip() or device["name"],
                "hostnames": [h.strip() for h in user_input["hostnames"].split(",") if h.strip()],
            }
            return self._save(**{CONF_DEVICES: devices})
        return self.async_show_form(
            step_id="edit_details",
            data_schema=vol.Schema(
                {
                    vol.Required("name", default=device["name"]): str,
                    vol.Required("hostnames", default=", ".join(device["hostnames"])): str,
                }
            ),
        )

    async def async_step_settings(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        options = self.config_entry.options
        errors: dict[str, str] = {}
        if user_input is not None:
            user_input[CONF_WEBHOOK_ID] = user_input[CONF_WEBHOOK_ID].strip()
            if _valid_webhook_id(user_input[CONF_WEBHOOK_ID]):
                return self._save(**user_input)
            errors[CONF_WEBHOOK_ID] = "invalid_webhook_id"
        return self.async_show_form(
            step_id="settings",
            errors=errors,
            data_schema=_schema(
                options[CONF_WEBHOOK_ID],
                options.get(CONF_OFFLINE_MINUTES, DEFAULT_OFFLINE_MINUTES),
                options.get(CONF_LOW_SPACE, DEFAULT_LOW_SPACE),
            ),
        )

    async def async_step_show_url(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is not None:
            return self._save()
        url = await _webhook_url(self.hass, self.config_entry.options[CONF_WEBHOOK_ID])
        return self.async_show_form(
            step_id="show_url",
            data_schema=vol.Schema({}),
            description_placeholders={"url": url},
        )
