import pytest

from netpulse.alerts.config import CHAT_VAR, AlertError, alert_language, telegram_config


def test_env_file_values_and_quotes(env_file):
    assert telegram_config(env_file) == ("123:abc", "42")


def test_environment_wins_over_env_file(monkeypatch, env_file):
    monkeypatch.setenv(CHAT_VAR, "99")
    assert telegram_config(env_file) == ("123:abc", "99")


def test_missing_config_raises(tmp_path):
    with pytest.raises(AlertError, match="TELEGRAM_BOT_TOKEN"):
        telegram_config(tmp_path / "missing.env")


def test_language_from_option_env_file_or_default(tmp_path, env_file):
    assert alert_language(env_file) == "en"
    env_file.write_text(env_file.read_text() + "NETPULSE_LANG=es\n")
    assert alert_language(env_file) == "es"
    assert alert_language(env_file, override="en") == "en"
    assert alert_language(tmp_path / "none", override="fr") == "en"
