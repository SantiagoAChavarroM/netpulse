import io
import json
import urllib.error

import pytest

from netpulse import alerts, cli
from netpulse.alerts import AlertError, Change, find_changes, format_message, process_alerts

from conftest import make_result


@pytest.fixture(autouse=True)
def no_telegram_env(monkeypatch):
    # Real variables on the machine running the tests must not leak in.
    monkeypatch.delenv(alerts.TOKEN_VAR, raising=False)
    monkeypatch.delenv(alerts.CHAT_VAR, raising=False)


@pytest.fixture
def env_file(tmp_path):
    path = tmp_path / ".env"
    path.write_text("# telegram\nTELEGRAM_BOT_TOKEN='123:abc'\nTELEGRAM_CHAT_ID=42\n")
    return path


class FakeSender:
    def __init__(self, fail=False):
        self.calls, self.fail = [], fail

    def __call__(self, token, chat_id, text):
        if self.fail:
            raise AlertError("network down")
        self.calls.append((token, chat_id, text))


# ---------------------------------------------------------------- config

def test_env_file_values_and_quotes(env_file):
    assert alerts.telegram_config(env_file) == ("123:abc", "42")


def test_environment_wins_over_env_file(monkeypatch, env_file):
    monkeypatch.setenv(alerts.CHAT_VAR, "99")
    assert alerts.telegram_config(env_file) == ("123:abc", "99")


def test_missing_config_raises(tmp_path):
    with pytest.raises(AlertError, match="TELEGRAM_BOT_TOKEN"):
        alerts.telegram_config(tmp_path / "missing.env")


# ---------------------------------------------------------------- changes

def test_first_run_alerts_only_on_problems():
    results = [make_result(name="ok"), make_result(name="dead", status="DOWN", reachable=False)]
    assert [c.result.name for c in find_changes(results, {})] == ["dead"]


def test_same_status_does_not_alert_again():
    results = [make_result(status="DOWN", reachable=False)]
    assert find_changes(results, {"router": "DOWN"}) == []


def test_recovery_alerts():
    changes = find_changes([make_result()], {"router": "DOWN"})
    assert len(changes) == 1 and changes[0].previous == "DOWN"


def test_degraded_only_with_degraded_level():
    results = [make_result(status="DEGRADED")]
    assert find_changes(results, {"router": "UP"}, "down") == []
    assert len(find_changes(results, {"router": "UP"}, "degraded")) == 1


def test_message_lists_transition_and_issues():
    r = make_result(name="fw", host="10.0.9.1", status="DOWN", reachable=False, issues=["no reply"])
    text = format_message([Change(result=r, previous="UP")])
    assert "fw (10.0.9.1): UP -> DOWN" in text
    assert "- no reply" in text


# ---------------------------------------------------------------- process

def test_alert_once_then_quiet(tmp_path, env_file):
    state, sender = tmp_path / "state.json", FakeSender()
    down = [make_result(status="DOWN", reachable=False)]

    assert len(process_alerts(down, state, env_file, sender=sender)) == 1
    assert process_alerts(down, state, env_file, sender=sender) == []
    assert len(sender.calls) == 1
    assert sender.calls[0][:2] == ("123:abc", "42")
    assert json.loads(state.read_text()) == {"devices": {"router": "DOWN"}}


def test_failed_send_keeps_old_state_for_retry(tmp_path, env_file):
    state = tmp_path / "state.json"
    with pytest.raises(AlertError):
        process_alerts([make_result(status="DOWN", reachable=False)], state, env_file, sender=FakeSender(fail=True))
    assert not state.exists()


def test_corrupt_state_file_is_ignored(tmp_path):
    state = tmp_path / "state.json"
    state.write_text("not json")
    assert alerts.load_state(state) == {}


# ---------------------------------------------------------------- HTTP

class FakeResponse(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def test_send_telegram_posts_to_bot_api(monkeypatch):
    seen = {}

    def fake_urlopen(request, timeout):
        seen["url"], seen["body"] = request.full_url, request.data.decode()
        return FakeResponse(b'{"ok": true}')

    monkeypatch.setattr(alerts.urllib.request, "urlopen", fake_urlopen)
    alerts.send_telegram("123:abc", "42", "hello")
    assert seen["url"] == "https://api.telegram.org/bot123:abc/sendMessage"
    assert "chat_id=42" in seen["body"] and "text=hello" in seen["body"]


def test_send_telegram_reports_api_error(monkeypatch):
    def fake_urlopen(request, timeout):
        body = io.BytesIO(b'{"ok": false, "description": "Unauthorized"}')
        raise urllib.error.HTTPError(request.full_url, 401, "Unauthorized", {}, body)

    monkeypatch.setattr(alerts.urllib.request, "urlopen", fake_urlopen)
    with pytest.raises(AlertError, match="401: Unauthorized"):
        alerts.send_telegram("bad", "42", "hello")


# ---------------------------------------------------------------- CLI

def test_cli_alert_failure_is_a_warning(monkeypatch, tmp_path, sample_results, capsys):
    inventory = tmp_path / "inventory.yaml"
    inventory.write_text("devices:\n  - name: router\n    host: 10.0.0.1\n")
    monkeypatch.setattr(cli, "check_all", lambda devices, defaults: sample_results)

    code = cli.main(["-i", str(inventory), "--no-log", "--alert",
                     "--env-file", str(tmp_path / "missing.env"),
                     "--state-file", str(tmp_path / "state.json")])
    assert code == 1  # still reflects the DOWN device
    assert "alert not sent" in capsys.readouterr().err
