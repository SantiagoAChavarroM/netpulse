from netpulse.checks.icmp import build_ping_command, parse_ping_output

# Real ping summaries from Linux (iputils) and macOS.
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
