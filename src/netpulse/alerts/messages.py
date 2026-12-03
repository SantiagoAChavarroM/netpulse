"""Alert texts in English and Spanish, written for people rather than logs.

Messages are built from the check data (ping, DNS, ports), not from the log
text, so each failure can be explained and translated.
"""

from __future__ import annotations

from datetime import datetime

from ..models import CLOSED, DEGRADED, DOWN, FILTERED, OPEN, UP, DeviceResult
from .state import Change

MAX_MESSAGE_CHARS = 4000  # Telegram's limit is 4096
TIME_FORMAT = "%Y-%m-%dT%H:%M:%S%z"  # same as DeviceResult.checked_at

ICONS = {UP: "✅", DEGRADED: "⚠️", DOWN: "\U0001f534"}

# Well-known ports, so a message says "443 (HTTPS)" instead of just "443".
SERVICES = {
    21: "FTP",
    22: "SSH",
    23: "Telnet",
    25: "SMTP",
    53: "DNS",
    80: "HTTP",
    110: "POP3",
    123: "NTP",
    143: "IMAP",
    161: "SNMP",
    179: "BGP",
    389: "LDAP",
    443: "HTTPS",
    445: "SMB",
    830: "NETCONF",
    993: "IMAPS",
    1433: "SQL Server",
    3306: "MySQL",
    3389: "RDP",
    5432: "PostgreSQL",
    6379: "Redis",
    8080: "HTTP-alt",
    8443: "HTTPS-alt",
}

TEXT = {
    "en": {
        "status": {UP: "working", DEGRADED: "with problems", DOWN: "down"},
        "title_one": {UP: "{name} is working again", DEGRADED: "{name} has problems", DOWN: "{name} is down"},
        "title_many": "NetPulse: {n} devices changed status",
        "summary": {UP: "{n} recovered", DEGRADED: "{n} with problems", DOWN: "{n} down"},
        "now": "Now: {status}",
        "before": "before: {status}",
        "first": "first check",
        "was_down_for": "It was {status} for {duration}.",
        "what": "What is happening:",
        "dns_fail": "The name could not be translated to an IP address (DNS failure).",
        "dns_skip": "Ping and ports were not tested because the name does not resolve.",
        "no_ping_fw": "It does not answer ping, but its services do (a firewall probably blocks ping).",
        "no_ping": "It does not answer ping.",
        "loss": "{pct:g}% of the packets were lost (unstable connection).",
        "port_closed": "Port {port}: closed. The device answers, but no service is listening.",
        "port_filtered": "Port {port}: no answer. A firewall may be blocking it, or the device is off.",
        "port_error": "Port {port}: could not be tested.",
        "hint": {
            DOWN: "Check that the device is on, connected to the network and that the address is right.",
            DEGRADED: "The device answers, but something is not working as it should.",
        },
        "checked": "Checked: {when}",
        "minutes": "{n} min",
        "hours": "{h} h {m} min",
        "days": "{d} d {h} h",
        "months": ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"],
        "date": "{month} {day}, {year}, {time}",
    },
    "es": {
        "status": {UP: "funcionando", DEGRADED: "con problemas", DOWN: "caído"},
        "title_one": {
            UP: "{name} volvió a funcionar",
            DEGRADED: "{name} tiene problemas",
            DOWN: "{name} está caído",
        },
        "title_many": "NetPulse: {n} equipos cambiaron de estado",
        "summary": {UP: "{n} recuperado(s)", DEGRADED: "{n} con problemas", DOWN: "{n} caído(s)"},
        "now": "Ahora: {status}",
        "before": "antes: {status}",
        "first": "primera revisión",
        "was_down_for": "Estuvo {status} durante {duration}.",
        "what": "Qué está pasando:",
        "dns_fail": "No se pudo traducir el nombre a una dirección IP (falla de DNS).",
        "dns_skip": "No se probaron el ping ni los puertos porque el nombre no existe.",
        "no_ping_fw": "No responde al ping, pero sus servicios sí (probablemente un firewall bloquea el ping).",
        "no_ping": "No responde al ping.",
        "loss": "Se perdió el {pct:g} % de los paquetes (conexión inestable).",
        "port_closed": "Puerto {port}: cerrado. El equipo responde, pero no hay ningún servicio escuchando.",
        "port_filtered": "Puerto {port}: no contesta. Puede estar bloqueado por un firewall o el equipo está apagado.",
        "port_error": "Puerto {port}: no se pudo probar.",
        "hint": {
            DOWN: "Qué revisar: que el equipo esté encendido, conectado a la red y que la dirección sea correcta.",
            DEGRADED: "El equipo responde, pero algo no funciona del todo.",
        },
        "checked": "Revisado: {when}",
        "minutes": "{n} min",
        "hours": "{h} h {m} min",
        "days": "{d} d {h} h",
        "months": ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"],
        "date": "{day} {month} {year}, {time}",
    },
}


def port_label(port: int) -> str:
    service = SERVICES.get(port)
    return f"{port} ({service})" if service else str(port)


def explain(result: DeviceResult, lang: str = "en") -> list[str]:
    """Plain-language reasons built from the check data (not from log text)."""
    t = TEXT[lang]
    if result.dns is not None and not result.dns.resolved:
        return [t["dns_fail"], t["dns_skip"]]

    reasons = []
    open_ports = [p for p in result.ports if p.state == OPEN]
    if not result.ping.reachable:
        reasons.append(t["no_ping_fw"] if open_ports else t["no_ping"])
    elif result.ping.packet_loss_pct > 0:
        reasons.append(t["loss"].format(pct=result.ping.packet_loss_pct))
    for p in result.ports:
        if p.state == OPEN:
            continue
        key = {CLOSED: "port_closed", FILTERED: "port_filtered"}.get(p.state, "port_error")
        reasons.append(t[key].format(port=port_label(p.port)))
    return reasons


def _parse_time(value: str | None) -> datetime | None:
    try:
        return datetime.strptime(value, TIME_FORMAT) if value else None
    except ValueError:
        return None


def format_duration(seconds: float, lang: str = "en") -> str:
    t = TEXT[lang]
    minutes = max(1, round(seconds / 60))
    if minutes < 60:
        return t["minutes"].format(n=minutes)
    hours, minutes = divmod(minutes, 60)
    if hours < 24:
        return t["hours"].format(h=hours, m=minutes)
    days, hours = divmod(hours, 24)
    return t["days"].format(d=days, h=hours)


def format_when(value: str, lang: str = "en") -> str:
    moment = _parse_time(value)
    if moment is None:
        return value
    t = TEXT[lang]
    return t["date"].format(
        day=moment.day, month=t["months"][moment.month - 1], year=moment.year, time=moment.strftime("%H:%M")
    )


def _device_block(change: Change, lang: str, with_title: bool) -> list[str]:
    t, r = TEXT[lang], change.result
    lines = []
    if with_title:
        lines.append(f"{ICONS.get(r.status, '')} {r.name} ({r.host})")
    before = t["before"].format(status=t["status"][change.previous]) if change.previous in t["status"] else t["first"]
    lines.append(t["now"].format(status=t["status"].get(r.status, r.status)) + f" ({before})")

    if r.status == UP:
        start, end = _parse_time(change.since), _parse_time(r.checked_at)
        if start and end and change.previous in t["status"]:
            duration = format_duration((end - start).total_seconds(), lang)
            lines.append(t["was_down_for"].format(status=t["status"][change.previous], duration=duration))
        return lines

    reasons = explain(r, lang)
    if reasons:
        lines.append(t["what"])
        lines.extend(f"• {reason}" for reason in reasons)
    if r.status in t["hint"]:
        lines.append(f"\U0001f449 {t['hint'][r.status]}")
    return lines


def format_message(changes: list[Change], lang: str = "en") -> str:
    if not changes:
        return ""
    t = TEXT[lang]
    lines: list[str] = []
    if len(changes) == 1:
        r = changes[0].result
        lines.append(f"{ICONS.get(r.status, '')} " + t["title_one"][r.status].format(name=r.name))
        lines.append(f"\U0001f4cd {r.host}")
        lines.append("")
        lines += _device_block(changes[0], lang, with_title=False)
    else:
        lines.append(t["title_many"].format(n=len(changes)))
        counts = {s: sum(c.result.status == s for c in changes) for s in (DOWN, DEGRADED, UP)}
        lines.append(" · ".join(f"{ICONS[s]} {t['summary'][s].format(n=n)}" for s, n in counts.items() if n))
        for change in changes:
            lines.append("")
            lines += _device_block(change, lang, with_title=True)
    lines.append("")
    lines.append("\U0001f550 " + t["checked"].format(when=format_when(changes[0].result.checked_at, lang)))

    message = "\n".join(lines)
    if len(message) > MAX_MESSAGE_CHARS:
        message = message[: MAX_MESSAGE_CHARS - 20] + "\n... (truncated)"
    return message
