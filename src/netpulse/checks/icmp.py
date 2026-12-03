"""ICMP reachability and latency, using the system `ping` command.

Raw ICMP sockets need root, while `ping` is already allowed to send them,
so the command is run and its summary lines are parsed.
"""

from __future__ import annotations

import platform
import re
import shutil
import subprocess

from ..models import PingResult

# Summary lines printed by ping on Linux (iputils) and macOS:
#   3 packets transmitted, 3 received, 0% packet loss
#   rtt min/avg/max/mdev = 19.800/21.300/23.100/1.300 ms
_COUNTS_RE = re.compile(r"(\d+) packets transmitted, (\d+) (?:packets )?received")
_LOSS_RE = re.compile(r"(\d+(?:\.\d+)?)% packet loss")
_RTT_RE = re.compile(r"= [\d.]+/([\d.]+)/[\d.]+")


def build_ping_command(host: str, count: int, timeout_seconds: float, system: str | None = None) -> list[str]:
    """Ping command for the current OS.

    -W is the per-reply timeout: seconds on Linux, milliseconds on macOS.
    """
    system = system or platform.system()
    if system == "Darwin":
        wait = str(int(timeout_seconds * 1000))
    else:
        wait = str(max(1, int(round(timeout_seconds))))  # Linux rejects 0
    return ["ping", "-n", "-c", str(count), "-W", wait, host]


def parse_ping_output(output: str) -> PingResult:
    """Sent and received packets, packet loss and average round-trip time."""
    sent = received = 0
    counts = _COUNTS_RE.search(output)
    if counts:
        sent, received = int(counts.group(1)), int(counts.group(2))

    loss_match = _LOSS_RE.search(output)
    loss = float(loss_match.group(1)) if loss_match else 100.0

    rtt_match = _RTT_RE.search(output)
    avg = float(rtt_match.group(1)) if rtt_match else None

    return PingResult(reachable=received > 0, sent=sent, received=received, packet_loss_pct=loss, avg_ms=avg)


def check_ping(host: str, count: int = 3, timeout_seconds: float = 2.0) -> PingResult:
    if shutil.which("ping") is None:
        return PingResult(reachable=False, error="ping command not found")

    # Upper bound for the whole run, so a hung ping never blocks the monitor.
    overall_timeout = count * (timeout_seconds + 1) + 2
    try:
        proc = subprocess.run(
            build_ping_command(host, count, timeout_seconds),
            capture_output=True,
            text=True,
            timeout=overall_timeout,
        )
    except subprocess.TimeoutExpired:
        return PingResult(reachable=False, error="ping timed out")

    result = parse_ping_output(proc.stdout)
    if not result.reachable:
        # The last stderr line usually says why (unknown host, no route...).
        stderr = proc.stderr.strip().splitlines()
        result.error = stderr[-1] if stderr else "no reply"
    return result
