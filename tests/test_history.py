import pytest

from conftest import make_result
from netpulse import cli
from netpulse.storage import history

T0 = "2026-11-30T10:00:00-0500"


def at(result, minutes):
    """Same result, checked `minutes` after 10:00."""
    h, m = divmod(minutes, 60)
    result.checked_at = f"2026-11-30T{10 + h:02d}:{m:02d}:00-0500"
    return result


@pytest.fixture
def db(tmp_path):
    path = tmp_path / "netpulse.db"
    # router: UP, DOWN, DOWN, UP  |  web: DEGRADED all the time
    for minute, status in [(0, "UP"), (5, "DOWN"), (10, "DOWN"), (15, "UP")]:
        router = at(make_result(status=status, reachable=status == "UP"), minute)
        web = at(
            make_result(
                name="web",
                host="example.com",
                status="DEGRADED",
                ports=((443, "closed"),),
                issues=["port 443 closed"],
            ),
            minute,
        )
        history.save_results(path, [router, web], keep_days=0)
    return path


def ts(minutes):
    return history._to_ts(at(make_result(), minutes).checked_at)


def test_summary_has_latest_status_and_availability(db):
    devices = {d["name"]: d for d in history.device_summary(db, ts(0))}
    assert devices["router"]["status"] == "UP"
    assert devices["router"]["checks"] == 4
    assert devices["router"]["availability_pct"] == 50.0  # 2 of 4 checks were DOWN
    assert devices["web"]["availability_pct"] == 100.0  # DEGRADED still answers
    assert devices["web"]["ports"] == ["443:closed"]
    assert devices["web"]["issues"] == ["port 443 closed"]


def test_latency_series_has_gaps_when_down(db):
    router = next(s for s in history.latency_series(db, ts(0)) if s["name"] == "router")
    assert [p[1] for p in router["points"]] == [5.0, None, None, 5.0]


def test_events_are_status_changes_newest_first(db):
    events = history.status_events(db, ts(0))
    assert [(e["name"], e["from"], e["to"]) for e in events] == [
        ("router", "DOWN", "UP"),
        ("router", "UP", "DOWN"),
    ]


def test_events_use_the_check_before_the_range(db):
    # Range starts at minute 15: the DOWN at minute 10 is the starting point.
    assert [(e["from"], e["to"]) for e in history.status_events(db, ts(15))] == [("DOWN", "UP")]


def test_timeline_keeps_the_worst_status_per_slice(db):
    tl = history.timeline(db, ts(0), ts(20), buckets=2)  # 10 minutes per slice
    router = next(d for d in tl["devices"] if d["name"] == "router")
    assert router["cells"] == ["DOWN", "DOWN"]
    web = next(d for d in tl["devices"] if d["name"] == "web")
    assert web["cells"] == ["DEGRADED", "DEGRADED"]


def test_old_checks_are_deleted(tmp_path):
    path = tmp_path / "netpulse.db"
    history.save_results(path, [make_result()])  # 2026-11-30
    later = make_result(name="other")
    later.checked_at = "2027-01-15T10:00:00-0500"
    history.save_results(path, [later], keep_days=30)
    assert [d["name"] for d in history.device_summary(path, 0)] == ["other"]


def test_cli_saves_history_unless_disabled(monkeypatch, tmp_path, sample_results):
    inventory = tmp_path / "inventory.yaml"
    inventory.write_text("devices:\n  - name: router\n    host: 10.0.0.1\n")
    monkeypatch.setattr(cli, "check_all", lambda devices, defaults: sample_results)

    cli.main(["-i", str(inventory), "--no-log", "--no-db"])
    assert not (tmp_path / "data").exists()
    cli.main(["-i", str(inventory), "--no-log", "--db", str(tmp_path / "h.db")])
    assert len(history.device_summary(tmp_path / "h.db", 0)) == 3
