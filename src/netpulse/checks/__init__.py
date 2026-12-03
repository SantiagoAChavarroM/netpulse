"""Network checks for one device or a whole inventory.

Each protocol lives in its own module (icmp, dns, tcp); status.py combines
their results into a single status per device.
"""

from __future__ import annotations

import time
from concurrent.futures import ThreadPoolExecutor

from ..inventory import Defaults, Device
from ..models import PORT_ERROR, DeviceResult, PingResult, PortResult
from .dns import check_dns
from .icmp import check_ping
from .status import classify
from .tcp import check_tcp_port

__all__ = ["check_all", "check_device", "check_dns", "check_ping", "check_tcp_port", "classify"]


def check_device(device: Device, defaults: Defaults) -> DeviceResult:
    checked_at = time.strftime("%Y-%m-%dT%H:%M:%S%z")
    timeout = defaults.timeout_seconds

    dns = check_dns(device.host, timeout) if device.check_dns else None
    if dns is not None and not dns.resolved:
        # Without an address there is nothing else to test.
        ping = PingResult(reachable=False, error="skipped: DNS failed")
        ports = [PortResult(port=p, state=PORT_ERROR, error="skipped: DNS failed") for p in device.ports]
    else:
        ping = check_ping(device.host, defaults.ping_count, timeout)
        ports = [check_tcp_port(device.host, p, timeout) for p in device.ports]

    status, issues = classify(ping, dns, ports)
    return DeviceResult(
        name=device.name,
        host=device.host,
        status=status,
        ping=ping,
        dns=dns,
        ports=ports,
        checked_at=checked_at,
        issues=issues,
    )


def check_all(devices: tuple[Device, ...], defaults: Defaults, max_workers: int = 8) -> list[DeviceResult]:
    """Check every device in parallel; results keep the inventory order."""
    with ThreadPoolExecutor(max_workers=max_workers) as pool:
        return list(pool.map(lambda d: check_device(d, defaults), devices))
