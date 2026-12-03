"""Rules that turn the ping, DNS and port results into UP, DEGRADED or DOWN."""

from __future__ import annotations

from ..models import DEGRADED, DOWN, OPEN, UP, DnsResult, PingResult, PortResult


def classify(ping: PingResult, dns: DnsResult | None, ports: list[PortResult]) -> tuple[str, list[str]]:
    """Overall status of a device and the reasons behind it."""
    issues: list[str] = []

    # Without an address nothing else can work.
    if dns is not None and not dns.resolved:
        issues.append(dns.error or "hostname does not resolve")
        return DOWN, issues

    open_ports = [p for p in ports if p.state == OPEN]
    bad_ports = [p for p in ports if p.state != OPEN]

    if not ping.reachable:
        if open_ports:
            # A service answers, so the host is up: ICMP is probably filtered.
            issues.append("no ICMP reply (ping may be blocked by a firewall)")
        else:
            issues.append(ping.error or "host did not answer ping")
            issues.extend(f"port {p.port} {p.state}" for p in bad_ports)
            return DOWN, issues
    elif ping.packet_loss_pct > 0:
        issues.append(f"{ping.packet_loss_pct:g}% packet loss")

    issues.extend(f"port {p.port} {p.state}" for p in bad_ports)
    return (DEGRADED if issues else UP), issues
