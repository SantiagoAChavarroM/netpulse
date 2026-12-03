import time

import pytest

from conftest import make_result
from netpulse.storage import history

# The dashboard is an optional extra: skip these tests when FastAPI is missing.
pytest.importorskip("fastapi")
from fastapi.testclient import TestClient  # noqa: E402

from netpulse.dashboard.app import create_app  # noqa: E402


@pytest.fixture
def recent_db(tmp_path):
    """History with checks from the last minutes, so they fall inside every range."""
    path = tmp_path / "recent.db"
    now = time.time()
    for minutes_ago, status in [(20, "UP"), (10, "DOWN"), (1, "UP")]:
        r = make_result(status=status, reachable=status == "UP")
        r.checked_at = time.strftime(history.TIME_FORMAT, time.localtime(now - minutes_ago * 60))
        history.save_results(path, [r], keep_days=0)
    return path


def test_api_endpoints(recent_db):
    client = TestClient(create_app(recent_db, "es"))
    assert client.get("/api/config").json()["lang"] == "es"

    summary = client.get("/api/summary?range=1h").json()
    assert summary["totals"] == {"UP": 1, "DEGRADED": 0, "DOWN": 0}
    assert summary["devices"][0]["availability_pct"] == pytest.approx(66.7)

    assert len(client.get("/api/latency?range=1h").json()["series"][0]["points"]) == 3
    assert len(client.get("/api/timeline?range=1h&buckets=12").json()["devices"][0]["cells"]) == 12
    assert [e["to"] for e in client.get("/api/events?range=1h").json()["events"]] == ["UP", "DOWN"]


def test_api_rejects_unknown_range(recent_db):
    assert TestClient(create_app(recent_db)).get("/api/summary?range=1y").status_code == 422


def test_api_without_history_returns_empty_data(tmp_path):
    client = TestClient(create_app(tmp_path / "missing.db"))
    assert client.get("/api/summary").json()["devices"] == []
    assert client.get("/api/events").json()["events"] == []
    assert not (tmp_path / "missing.db").exists()  # reading never creates the file


def test_dashboard_page_is_served(recent_db):
    page = TestClient(create_app(recent_db)).get("/")
    assert page.status_code == 200 and "NetPulse" in page.text
