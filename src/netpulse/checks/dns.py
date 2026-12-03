"""DNS resolution of a hostname to its IPv4 and IPv6 addresses."""

from __future__ import annotations

import socket
import time
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as FutureTimeout

from ..models import DnsResult


def check_dns(host: str, timeout_seconds: float = 2.0) -> DnsResult:
    start = time.perf_counter()

    # getaddrinfo has no timeout of its own, so it runs in a worker thread
    # and the result is awaited for at most timeout_seconds.
    executor = ThreadPoolExecutor(max_workers=1)
    future = executor.submit(socket.getaddrinfo, host, None, 0, socket.SOCK_STREAM)
    try:
        infos = future.result(timeout=timeout_seconds)
    except FutureTimeout:
        return DnsResult(resolved=False, error=f"DNS lookup timed out after {timeout_seconds}s")
    except socket.gaierror as exc:
        return DnsResult(resolved=False, error=f"DNS lookup failed: {exc.strerror or exc}")
    finally:
        executor.shutdown(wait=False)  # do not wait for a lookup that timed out

    addresses = sorted({info[4][0] for info in infos})
    return DnsResult(
        resolved=bool(addresses),
        addresses=addresses,
        duration_ms=round((time.perf_counter() - start) * 1000, 1),
    )
