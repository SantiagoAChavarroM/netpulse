import json

import pytest

from conftest import FakeSender, make_result
from netpulse import cli
from netpulse.alerts import AlertError, process_alerts


def test_alert_once_then_quiet(tmp_path, env_file):
    state, sender = tmp_path / "state.json", FakeSender()
    down = [make_result(status="DOWN", reachable=False)]

    assert len(process_alerts(down, state, env_file, sender=sender)) == 1
    assert process_alerts(down, state, env_file, sender=sender) == []
    assert len(sender.calls) == 1
    assert sender.calls[0][:2] == ("123:abc", "42")
    saved = json.loads(state.read_text())["devices"]["router"]
    assert saved == {"status": "DOWN", "since": "2026-11-30T10:00:00-0500"}


def test_failed_send_keeps_old_state_for_retry(tmp_path, env_file):
    state = tmp_path / "state.json"
    with pytest.raises(AlertError):
        process_alerts([make_result(status="DOWN", reachable=False)], state, env_file, sender=FakeSender(fail=True))
    assert not state.exists()


def test_cli_alert_failure_is_a_warning(monkeypatch, tmp_path, sample_results, capsys):
    inventory = tmp_path / "inventory.yaml"
    inventory.write_text("devices:\n  - name: router\n    host: 10.0.0.1\n")
    monkeypatch.setattr(cli, "check_all", lambda devices, defaults: sample_results)

    code = cli.main(
        [
            "-i",
            str(inventory),
            "--no-log",
            "--alert",
            "--env-file",
            str(tmp_path / "missing.env"),
            "--state-file",
            str(tmp_path / "state.json"),
        ]
    )
    assert code == 1  # still reflects the DOWN device
    assert "alert not sent" in capsys.readouterr().err
