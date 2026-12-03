from conftest import make_result
from netpulse.alerts.messages import format_duration, format_message
from netpulse.alerts.state import Change
from netpulse.models import DnsResult


def test_english_message_explains_the_problem():
    r = make_result(name="fw", host="10.0.9.1", status="DOWN", reachable=False, ports=((443, "filtered"),))
    text = format_message([Change(result=r, previous="UP")])
    assert "fw is down" in text and "10.0.9.1" in text
    assert "Now: down (before: working)" in text
    assert "It does not answer ping." in text
    assert "Port 443 (HTTPS): no answer" in text


def test_spanish_message_for_degraded_device():
    r = make_result(name="web", status="DEGRADED", loss=33.3, ports=((80, "open"), (8080, "closed")))
    text = format_message([Change(result=r, previous="UP")], "es")
    assert "web tiene problemas" in text
    assert "Ahora: con problemas (antes: funcionando)" in text
    assert "Se perdió el 33.3 % de los paquetes" in text
    assert "Puerto 8080 (HTTP-alt): cerrado" in text
    assert "Puerto 80 (HTTP)" not in text  # open ports are not a problem


def test_spanish_recovery_says_how_long_it_was_down():
    r = make_result(name="router")  # UP, checked at 2026-11-30T10:00:00-0500
    change = Change(result=r, previous="DOWN", since="2026-11-30T08:35:00-0500")
    text = format_message([change], "es")
    assert "router volvió a funcionar" in text
    assert "Estuvo caído durante 1 h 25 min." in text
    assert "Revisado: 30 nov 2026, 10:00" in text


def test_spanish_dns_failure_and_summary_for_several_devices():
    dead = make_result(
        name="vpn",
        host="vpn.invalid",
        status="DOWN",
        reachable=False,
        dns=DnsResult(resolved=False, error="lookup failed"),
    )
    back = make_result(name="router")
    text = format_message([Change(dead, "UP"), Change(back, "DOWN")], "es")
    assert text.startswith("NetPulse: 2 equipos cambiaron de estado")
    assert "1 caído(s)" in text and "1 recuperado(s)" in text
    assert "falla de DNS" in text


def test_duration_format():
    assert format_duration(30) == "1 min"
    assert format_duration(3 * 3600 + 5 * 60, "es") == "3 h 5 min"
    assert format_duration(26 * 3600) == "1 d 2 h"
