"""TCP port checks: open, closed or filtered."""

from __future__ import annotations

import socket
import time

from ..models import CLOSED, FILTERED, OPEN, PORT_ERROR, PortResult


def check_tcp_port(host: str, port: int, timeout_seconds: float = 2.0) -> PortResult:
    start = time.perf_counter()
    try:
        with socket.create_connection((host, port), timeout=timeout_seconds):
            latency = round((time.perf_counter() - start) * 1000, 1)
            return PortResult(port=port, state=OPEN, latency_ms=latency)

    # A reset (RST) means the host is up but nothing listens on the port.
    except ConnectionRefusedError:
        return PortResult(port=port, state=CLOSED, error="connection refused")

    # Silence means a firewall dropped the packets, or the host is down.
    except (socket.timeout, TimeoutError):
        return PortResult(port=port, state=FILTERED, error=f"no answer after {timeout_seconds}s")

    except OSError as exc:
        return PortResult(port=port, state=PORT_ERROR, error=exc.strerror or str(exc))
