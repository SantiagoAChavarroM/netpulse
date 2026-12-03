import socket

from netpulse.checks import dns
from netpulse.checks.dns import check_dns


def test_localhost_resolves():
    result = check_dns("localhost", 2)
    assert result.resolved
    assert {"127.0.0.1", "::1"} & set(result.addresses)


def test_lookup_failure_is_reported(monkeypatch):
    def fail(*args):
        raise socket.gaierror(socket.EAI_NONAME, "Name or service not known")

    monkeypatch.setattr(dns.socket, "getaddrinfo", fail)
    result = check_dns("no-such-host.invalid", 1)
    assert not result.resolved
    assert "Name or service not known" in result.error


def test_slow_lookup_times_out(monkeypatch):
    def slow(*args):
        import time

        time.sleep(0.5)
        return []

    monkeypatch.setattr(dns.socket, "getaddrinfo", slow)
    result = check_dns("slow.example", 0.1)
    assert not result.resolved
    assert "timed out" in result.error
