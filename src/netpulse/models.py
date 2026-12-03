"""Result types and status names shared by the checks, alerts, reports and history."""

from __future__ import annotations

from dataclasses import dataclass, field

# Status of a device as a whole.
UP = "UP"  # everything answered as expected
DEGRADED = "DEGRADED"  # partially working, e.g. ping answers but a port is closed
DOWN = "DOWN"  # nothing answered

# State of a single TCP port.
OPEN = "open"  # the handshake completed: a service is listening
CLOSED = "closed"  # the host answered with a reset: nothing is listening
FILTERED = "filtered"  # no answer before the timeout: firewall or host down
PORT_ERROR = "error"  # any other socket error (no route, DNS failure...)


@dataclass
class PingResult:
    reachable: bool
    sent: int = 0
    received: int = 0
    packet_loss_pct: float = 100.0
    avg_ms: float | None = None
    error: str | None = None


@dataclass
class DnsResult:
    resolved: bool
    addresses: list[str] = field(default_factory=list)
    duration_ms: float | None = None
    error: str | None = None


@dataclass
class PortResult:
    port: int
    state: str
    latency_ms: float | None = None
    error: str | None = None


@dataclass
class DeviceResult:
    name: str
    host: str
    status: str
    ping: PingResult
    dns: DnsResult | None
    ports: list[PortResult]
    checked_at: str  # local time with UTC offset, e.g. 2026-12-03T01:54:22-0500
    issues: list[str] = field(default_factory=list)
