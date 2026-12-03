from conftest import make_result

from netpulse.alerts.state import find_changes, load_state, next_state


def test_first_run_alerts_only_on_problems():
    results = [make_result(name="ok"), make_result(name="dead", status="DOWN", reachable=False)]
    assert [c.result.name for c in find_changes(results, {})] == ["dead"]


def test_same_status_does_not_alert_again():
    results = [make_result(status="DOWN", reachable=False)]
    assert find_changes(results, {"router": {"status": "DOWN"}}) == []


def test_recovery_alerts():
    changes = find_changes([make_result()], {"router": {"status": "DOWN"}})
    assert len(changes) == 1 and changes[0].previous == "DOWN"


def test_degraded_only_with_degraded_level():
    results = [make_result(status="DEGRADED")]
    previous = {"router": {"status": "UP"}}
    assert find_changes(results, previous, "down") == []
    assert len(find_changes(results, previous, "degraded")) == 1


def test_since_is_kept_while_the_status_lasts():
    first = next_state([make_result(status="DOWN", reachable=False)], {})
    later = make_result(status="DOWN", reachable=False)
    later.checked_at = "2026-11-30T11:00:00-0500"
    assert next_state([later], first)["router"]["since"] == "2026-11-30T10:00:00-0500"


def test_old_state_format_is_still_read(tmp_path):
    state = tmp_path / "state.json"
    state.write_text('{"devices": {"router": "DOWN"}}')
    assert load_state(state) == {"router": {"status": "DOWN", "since": None}}


def test_corrupt_state_file_is_ignored(tmp_path):
    state = tmp_path / "state.json"
    state.write_text("not json")
    assert load_state(state) == {}
