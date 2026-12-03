"""Network checks: ICMP (ping), DNS resolution and TCP ports."""

from __future__ import annotations

import platform
import re
import shutil
import socket
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as FutureTimeout
from dataclasses import dataclass, field

from .inventory import Defaults, Device

# Statuses for a device as a whole.
UP = "UP"            # everything responded as expected
DEGRADED = "DEGRADED"  # partially working (e.g. ping OK but a port is closed)
DOWN = "DOWN"        # nothing responded

# States for a single TCP port.
OPEN = "open"            # the service accepted the connection
CLOSED = "closed"        # the host answered with a reset: nothing listening
FILTERED = "filtered"    # no answer before the timeout (firewall or host down)
PORT_ERROR = "error"     # any other socket error (no route, DNS failure, ...)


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
    checked_at: str
    issues: list[str] = field(default_factory=list)


# ---------------------------------------------------------------- ICMP / ping

_LOSS_RE = re.compile(r"(\d+(?:\.\d+)?)% packet loss")
_COUNTS_RE = re.compile(r"(\d+) packets transmitted, (\d+) (?:packets )?received")
_RTT_RE = re.compile(r"= [\d.]+/([\d.]+)/[\d.]+")


def build_ping_command(host: str, count: int, timeout_seconds: float, system: str | None = None) -> list[str]:
    """Build a ping command that works on Linux and macOS.

    Linux: -W is the per-reply timeout in seconds.
    macOS: -W is the per-reply timeout in milliseconds.
    """
    system = system or platform.system()
    if system == "Darwin":
        wait = str(int(timeout_seconds * 1000))
    else:
        wait = str(max(1, int(round(timeout_seconds))))
    return ["ping", "-n", "-c", str(count), "-W", wait, host]


def parse_ping_output(output: str) -> PingResult:
    """Extract sent/received packets, packet loss and average RTT from ping output."""
    sent = received = 0
    counts = _COUNTS_RE.search(output)
    if counts:
        sent, received = int(counts.group(1)), int(counts.group(2))

    loss_match = _LOSS_RE.search(output)
    loss = float(loss_match.group(1)) if loss_match else 100.0

    rtt_match = _RTT_RE.search(output)
    avg = float(rtt_match.group(1)) if rtt_match else None

    return PingResult(
        reachable=received > 0,
        sent=sent,
        received=received,
        packet_loss_pct=loss,
        avg_ms=avg,
    )


def check_ping(host: str, count: int = 3, timeout_seconds: float = 2.0) -> PingResult:
    if shutil.which("ping") is None:
        return PingResult(reachable=False, error="ping command not found")

    cmd = build_ping_command(host, count, timeout_seconds)
    # Upper bound for the whole run so a hung ping never blocks the monitor.
    overall_timeout = count * (timeout_seconds + 1) + 2
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=overall_timeout)
    except subprocess.TimeoutExpired:
        return PingResult(reachable=False, error="ping timed out")

    result = parse_ping_output(proc.stdout)
    if not result.reachable:
        stderr = proc.stderr.strip().splitlines()
        result.error = stderr[-1] if stderr else "no reply"
    return result


# ---------------------------------------------------------------- DNS

def check_dns(host: str, timeout_seconds: float = 2.0) -> DnsResult:
    """Resolve a hostname to its IPv4/IPv6 addresses.

    socket.getaddrinfo has no timeout of its own, so it runs in a worker thread.
    """
    start = time.perf_counter()
    executor = ThreadPoolExecutor(max_workers=1)
    future = executor.submit(socket.getaddrinfo, host, None, 0, socket.SOCK_STREAM)
    try:
        infos = future.result(timeout=timeout_seconds)
    except FutureTimeout:
        return DnsResult(resolved=False, error=f"DNS lookup timed out after {timeout_seconds}s")
    except socket.gaierror as exc:
        return DnsResult(resolved=False, error=f"DNS lookup failed: {exc.strerror or exc}")
    finally:
        executor.shutdown(wait=False)

    addresses = sorted({info[4][0] for info in infos})
    return DnsResult(
        resolved=bool(addresses),
        addresses=addresses,
        duration_ms=round((time.perf_counter() - start) * 1000, 1),
    )


# ---------------------------------------------------------------- TCP

def check_tcp_port(host: str, port: int, timeout_seconds: float = 2.0) -> PortResult:
    start = time.perf_counter()
    try:
        with socket.create_connection((host, port), timeout=timeout_seconds):
            latency = round((time.perf_counter() - start) * 1000, 1)
            return PortResult(port=port, state=OPEN, latency_ms=latency)
    except ConnectionRefusedError:
        return PortResult(port=port, state=CLOSED, error="connection refused")
    except (socket.timeout, TimeoutError):
        return PortResult(port=port, state=FILTERED, error=f"no answer after {timeout_seconds}s")
    except OSError as exc:
        return PortResult(port=port, state=PORT_ERROR, error=exc.strerror or str(exc))


# ---------------------------------------------------------------- device

def classify(ping: PingResult, dns: DnsResult | None, ports: list[PortResult]) -> tuple[str, list[str]]:
    """Decide the overall status of a device and explain why."""
    issues: list[str] = []

    if dns is not None and not dns.resolved:
        issues.append(dns.error or "hostname does not resolve")
        return DOWN, issues

    open_ports = [p for p in ports if p.state == OPEN]
    bad_ports = [p for p in ports if p.state != OPEN]

    if not ping.reachable:
        if open_ports:
            # The service answers, so the host is up: ICMP is probably filtered.
            issues.append("no ICMP reply (ping may be blocked by a firewall)")
        else:
            issues.append(ping.error or "host did not answer ping")
            issues.extend(f"port {p.port} {p.state}" for p in bad_ports)
            return DOWN, issues
    elif ping.packet_loss_pct > 0:
        issues.append(f"{ping.packet_loss_pct:g}% packet loss")

    issues.extend(f"port {p.port} {p.state}" for p in bad_ports)
    return (DEGRADED if issues else UP), issues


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
    """Check every device in parallel and return results in inventory order."""
    with ThreadPoolExecutor(max_workers=max_workers) as pool:
        return list(pool.map(lambda d: check_device(d, defaults), devices))
