"""Shared helpers: build fake results so tests never touch the network."""

from __future__ import annotations

import pytest

from netpulse.alerts.config import CHAT_VAR, LANG_VAR, TOKEN_VAR, AlertError
from netpulse.models import OPEN, DeviceResult, DnsResult, PingResult, PortResult


def make_result(
    name="router",
    host="10.0.0.1",
    status="UP",
    reachable=True,
    avg_ms=5.0,
    loss=0.0,
    dns=None,
    ports=((22, OPEN),),
    issues=(),
):
    return DeviceResult(
        name=name,
        host=host,
        status=status,
        ping=PingResult(
            reachable=reachable,
            sent=3,
            received=3 if reachable else 0,
            packet_loss_pct=loss,
            avg_ms=avg_ms if reachable else None,
        ),
        dns=dns,
        ports=[PortResult(port=p, state=s) for p, s in ports],
        checked_at="2026-11-30T10:00:00-0500",
        issues=list(issues),
    )


@pytest.fixture
def sample_results():
    return [
        make_result(),
        make_result(
            name="web",
            host="example.com",
            status="DEGRADED",
            dns=DnsResult(resolved=True, addresses=["93.184.216.34"]),
            ports=((80, OPEN), (443, "closed")),
            issues=["port 443 closed"],
        ),
        make_result(
            name="branch-fw",
            host="10.0.9.1",
            status="DOWN",
            reachable=False,
            loss=100.0,
            ports=((443, "filtered"),),
            issues=["no reply", "port 443 filtered"],
        ),
    ]


@pytest.fixture(autouse=True)
def work_in_tmp_dir(tmp_path, monkeypatch):
    # Default paths (logs/, data/netpulse.db...) must never land in the project folder.
    monkeypatch.chdir(tmp_path)


@pytest.fixture(autouse=True)
def no_telegram_env(monkeypatch):
    # Real variables on the machine running the tests must not leak in.
    for name in (TOKEN_VAR, CHAT_VAR, LANG_VAR):
        monkeypatch.delenv(name, raising=False)


@pytest.fixture
def env_file(tmp_path):
    path = tmp_path / ".env"
    path.write_text("# telegram\nTELEGRAM_BOT_TOKEN='123:abc'\nTELEGRAM_CHAT_ID=42\n")
    return path


class FakeSender:
    """Stands in for the Telegram client and records what would be sent."""

    def __init__(self, fail=False):
        self.calls, self.fail = [], fail

    def __call__(self, token, chat_id, text):
        if self.fail:
            raise AlertError("network down")
        self.calls.append((token, chat_id, text))
