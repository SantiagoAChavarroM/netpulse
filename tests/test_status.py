import pytest

from netpulse.checks.status import classify
from netpulse.models import CLOSED, DEGRADED, DOWN, OPEN, UP, DnsResult, PingResult, PortResult

PING_OK = PingResult(reachable=True, sent=3, received=3, packet_loss_pct=0.0, avg_ms=10.0)
PING_LOSS = PingResult(reachable=True, sent=3, received=2, packet_loss_pct=33.3, avg_ms=10.0)
PING_NONE = PingResult(reachable=False, sent=3, received=0, error="no reply")


@pytest.mark.parametrize(
    "ping, dns, ports, expected",
    [
        (PING_OK, None, [PortResult(22, OPEN)], UP),
        (PING_OK, DnsResult(resolved=True, addresses=["1.2.3.4"]), [], UP),
        (PING_LOSS, None, [PortResult(22, OPEN)], DEGRADED),
        (PING_OK, None, [PortResult(22, OPEN), PortResult(443, CLOSED)], DEGRADED),
        (PING_NONE, None, [PortResult(443, OPEN)], DEGRADED),  # ICMP blocked, service alive
        (PING_NONE, None, [PortResult(443, "filtered")], DOWN),
        (PING_NONE, None, [], DOWN),
        (PING_OK, DnsResult(resolved=False, error="DNS lookup failed"), [], DOWN),
    ],
)
def test_classify(ping, dns, ports, expected):
    status, issues = classify(ping, dns, ports)
    assert status == expected
    assert bool(issues) == (expected != UP)


def test_classify_explains_blocked_icmp():
    _, issues = classify(PING_NONE, None, [PortResult(443, OPEN)])
    assert "firewall" in issues[0]
