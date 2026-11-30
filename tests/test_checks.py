import socket

import pytest

from netpulse.checks import (
    CLOSED, DEGRADED, DOWN, OPEN, UP,
    DnsResult, PingResult, PortResult,
    build_ping_command, check_tcp_port, classify, parse_ping_output,
)

LINUX_OK = """PING 8.8.8.8 (8.8.8.8) 56(84) bytes of data.
64 bytes from 8.8.8.8: icmp_seq=1 ttl=117 time=20.1 ms

--- 8.8.8.8 ping statistics ---
3 packets transmitted, 3 received, 0% packet loss, time 2003ms
rtt min/avg/max/mdev = 19.800/21.300/23.100/1.300 ms
"""

MACOS_PARTIAL = """PING 1.1.1.1 (1.1.1.1): 56 data bytes

--- 1.1.1.1 ping statistics ---
3 packets transmitted, 2 packets received, 33.3% packet loss
round-trip min/avg/max/stddev = 11.000/12.500/14.000/1.500 ms
"""

ALL_LOST = """--- 10.0.0.99 ping statistics ---
3 packets transmitted, 0 received, 100% packet loss, time 2050ms
"""


# ---------------------------------------------------------------- ping parsing

def test_parse_linux_ping():
    r = parse_ping_output(LINUX_OK)
    assert (r.reachable, r.sent, r.received, r.packet_loss_pct, r.avg_ms) == (True, 3, 3, 0.0, 21.3)


def test_parse_macos_ping_with_loss():
    r = parse_ping_output(MACOS_PARTIAL)
    assert (r.reachable, r.received, r.packet_loss_pct, r.avg_ms) == (True, 2, 33.3, 12.5)


def test_parse_no_reply():
    r = parse_ping_output(ALL_LOST)
    assert r.reachable is False and r.packet_loss_pct == 100.0 and r.avg_ms is None


def test_parse_garbage_is_unreachable():
    assert parse_ping_output("ping: unknown host").reachable is False


def test_ping_timeout_units_per_os():
    # Linux -W is seconds, macOS -W is milliseconds.
    assert build_ping_command("h", 3, 2, system="Linux") == ["ping", "-n", "-c", "3", "-W", "2", "h"]
    assert build_ping_command("h", 3, 2, system="Darwin")[-2] == "2000"
    assert build_ping_command("h", 1, 0.2, system="Linux")[-2] == "1"   # never 0 seconds


# ---------------------------------------------------------------- classification

PING_OK = PingResult(reachable=True, sent=3, received=3, packet_loss_pct=0.0, avg_ms=10.0)
PING_LOSS = PingResult(reachable=True, sent=3, received=2, packet_loss_pct=33.3, avg_ms=10.0)
PING_NONE = PingResult(reachable=False, sent=3, received=0, error="no reply")


@pytest.mark.parametrize("ping, dns, ports, expected", [
    (PING_OK, None, [PortResult(22, OPEN)], UP),
    (PING_OK, DnsResult(resolved=True, addresses=["1.2.3.4"]), [], UP),
    (PING_LOSS, None, [PortResult(22, OPEN)], DEGRADED),
    (PING_OK, None, [PortResult(22, OPEN), PortResult(443, CLOSED)], DEGRADED),
    (PING_NONE, None, [PortResult(443, OPEN)], DEGRADED),   # ICMP blocked, service alive
    (PING_NONE, None, [PortResult(443, "filtered")], DOWN),
    (PING_NONE, None, [], DOWN),
    (PING_OK, DnsResult(resolved=False, error="DNS lookup failed"), [], DOWN),
])
def test_classify(ping, dns, ports, expected):
    status, issues = classify(ping, dns, ports)
    assert status == expected
    assert bool(issues) == (expected != UP)


def test_classify_explains_blocked_icmp():
    _, issues = classify(PING_NONE, None, [PortResult(443, OPEN)])
    assert "firewall" in issues[0]


# ---------------------------------------------------------------- TCP (localhost only)

def test_tcp_open_and_closed_on_localhost():
    with socket.socket() as server:
        server.bind(("127.0.0.1", 0))
        server.listen()
        port = server.getsockname()[1]
        assert check_tcp_port("127.0.0.1", port, 1).state == OPEN
    # The listener is closed now, so the same port answers with a reset.
    assert check_tcp_port("127.0.0.1", port, 1).state == CLOSED
