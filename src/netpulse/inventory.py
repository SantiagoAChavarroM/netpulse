"""Load and validate the YAML device inventory.

Every problem is reported as an InventoryError with a message that names the
device, so a typo in the file is easy to find.
"""

from __future__ import annotations

import ipaddress
from dataclasses import dataclass, field
from pathlib import Path

import yaml


class InventoryError(ValueError):
    """Raised when the inventory file is missing or invalid."""


# ---------------------------------------------------------------- data


@dataclass(frozen=True)
class Defaults:
    """Settings applied to every device."""

    timeout_seconds: float = 2.0
    ping_count: int = 3


@dataclass(frozen=True)
class Device:
    name: str
    host: str
    ports: tuple[int, ...] = field(default_factory=tuple)
    check_dns: bool = True  # resolve the name before the other checks

    @property
    def is_ip(self) -> bool:
        return is_ip_address(self.host)


@dataclass(frozen=True)
class Inventory:
    defaults: Defaults
    devices: tuple[Device, ...]


# ---------------------------------------------------------------- parsing


def is_ip_address(value: str) -> bool:
    try:
        ipaddress.ip_address(value)
    except ValueError:
        return False
    return True


def _parse_port(raw: object, device_name: str) -> int:
    # bool is a subclass of int in Python, so `true` would pass as port 1.
    if isinstance(raw, bool) or not isinstance(raw, int):
        raise InventoryError(f"Device '{device_name}': port {raw!r} must be an integer")
    if not 1 <= raw <= 65535:
        raise InventoryError(f"Device '{device_name}': port {raw} is out of range (1-65535)")
    return raw


def _parse_device(raw: object, index: int) -> Device:
    if not isinstance(raw, dict):
        raise InventoryError(f"Device #{index + 1} must be a mapping with 'name' and 'host'")

    name = raw.get("name")
    host = raw.get("host")
    if not name or not isinstance(name, str):
        raise InventoryError(f"Device #{index + 1} is missing a 'name'")
    if not host or not isinstance(host, str):
        raise InventoryError(f"Device '{name}' is missing a 'host'")

    ports_raw = raw.get("ports") or []
    if not isinstance(ports_raw, list):
        raise InventoryError(f"Device '{name}': 'ports' must be a list")
    ports = tuple(_parse_port(p, name) for p in ports_raw)

    # DNS only makes sense for hostnames; for IP addresses it is skipped by default.
    check_dns = raw.get("dns", not is_ip_address(host))
    return Device(name=name.strip(), host=host.strip(), ports=ports, check_dns=bool(check_dns))


def parse_inventory(data: object) -> Inventory:
    if not isinstance(data, dict):
        raise InventoryError("Inventory must be a mapping with a 'devices' list")

    # Optional "defaults" section.
    defaults_raw = data.get("defaults") or {}
    if not isinstance(defaults_raw, dict):
        raise InventoryError("'defaults' must be a mapping")
    try:
        defaults = Defaults(
            timeout_seconds=float(defaults_raw.get("timeout_seconds", Defaults.timeout_seconds)),
            ping_count=int(defaults_raw.get("ping_count", Defaults.ping_count)),
        )
    except (TypeError, ValueError) as exc:
        raise InventoryError(f"Invalid value in 'defaults': {exc}") from exc
    if defaults.timeout_seconds <= 0 or defaults.ping_count < 1:
        raise InventoryError("'timeout_seconds' must be > 0 and 'ping_count' >= 1")

    # Required "devices" list.
    devices_raw = data.get("devices")
    if not isinstance(devices_raw, list) or not devices_raw:
        raise InventoryError("Inventory needs a non-empty 'devices' list")

    devices = tuple(_parse_device(d, i) for i, d in enumerate(devices_raw))
    # Names identify devices in logs, alert state and history, so they must be unique.
    names = [d.name for d in devices]
    duplicates = sorted({n for n in names if names.count(n) > 1})
    if duplicates:
        raise InventoryError(f"Duplicate device names: {', '.join(duplicates)}")

    return Inventory(defaults=defaults, devices=devices)


def load_inventory(path: str | Path) -> Inventory:
    path = Path(path)
    if not path.is_file():
        raise InventoryError(f"Inventory file not found: {path}")
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))  # safe_load never runs YAML tags
    except yaml.YAMLError as exc:
        raise InventoryError(f"Invalid YAML in {path}: {exc}") from exc
    return parse_inventory(data)
