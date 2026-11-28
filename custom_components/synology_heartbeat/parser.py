"""Turn a heartbeat payload into values. No Home Assistant imports."""

from __future__ import annotations

import re
from typing import Any

from .const import PACKAGE_NAMES

_PACKAGE = re.compile(r"id:([^,}]+),name:[^,}]*,version:([^,}]+)")


def _number(value: Any) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return 0.0


def hostname_of(payload: Any) -> str:
    """Return the NAS hostname from a payload, or an empty string."""
    if not isinstance(payload, dict):
        return ""
    return str(payload.get("name") or "").strip()[:64]


def parse_updates(payload: dict) -> str | None:
    """Describe pending updates.

    Returns "none" when both checks say there is nothing, a description when
    something is pending, and None when the check failed (keep the old value).
    """
    dsm = payload.get("dsm_update")
    pkg = payload.get("pkg_update")
    parts: list[str] = []
    if dsm == "yes":
        parts.append("DSM update available")
    if pkg == "yes":
        info = str(payload.get("pkg_info") or "")
        found = [
            f"{PACKAGE_NAMES.get(ident, ident)} {version.rstrip(']')}"
            for ident, version in _PACKAGE.findall(info)
        ]
        parts.append("Package update: " + (", ".join(found) or info or "details unknown"))
    if parts:
        return "; ".join(parts)[:250]
    if dsm == "no" and pkg == "no":
        return "none"
    return None


def parse_payload(payload: dict) -> dict:
    """Return the values carried by one heartbeat."""
    size = _number(payload.get("vol_size_kb"))
    avail = _number(payload.get("vol_avail_kb"))
    mounted = payload.get("vol_mounted") in (True, "true", "True", 1)
    values: dict[str, Any] = {
        "dsm": str(payload.get("dsm") or "unknown")[:100],
        "uptime": int(_number(payload.get("uptime"))),
        "mounted": mounted,
    }
    # Free space is only meaningful while the volume is mounted.
    if mounted and size > 0:
        values["free_pct"] = round(avail / size * 100, 1)
        values["size_gb"] = round(size / 1048576, 1)
        values["free_gb"] = round(avail / 1048576, 1)
    if (updates := parse_updates(payload)) is not None:
        values["updates"] = updates
    return values


def has_updates(record: dict) -> bool:
    return record.get("updates") not in (None, "none")


def grouped_updates(items: list[tuple[str, str]]) -> str:
    """Group (nas_name, updates) pairs so identical updates share one line."""
    groups: dict[str, list[str]] = {}
    for name, updates in items:
        groups.setdefault(updates.replace("Package update: ", ""), []).append(name)
    return "\n".join(f"{text} ({', '.join(names)})" for text, names in sorted(groups.items()))
