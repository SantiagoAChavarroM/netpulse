"""Alert settings: Telegram credentials and message language.

Environment variables win over the .env file, so Docker or cron can set
them without a file.
"""

from __future__ import annotations

import os
from pathlib import Path

TOKEN_VAR = "TELEGRAM_BOT_TOKEN"
CHAT_VAR = "TELEGRAM_CHAT_ID"
LANG_VAR = "NETPULSE_LANG"
LANGUAGES = ("en", "es")


class AlertError(Exception):
    """Alerting is misconfigured or Telegram rejected the message."""


def load_env_file(path: str | Path) -> dict[str, str]:
    """Read KEY=value lines from a .env file (comments and blanks ignored)."""
    path = Path(path)
    if not path.is_file():
        return {}
    values = {}
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        values[key.strip()] = value.strip().strip("'\"")
    return values


def _setting(name: str, env_file: str | Path) -> str:
    """Environment variables win over the .env file."""
    return os.environ.get(name) or load_env_file(env_file).get(name, "")


def telegram_config(env_file: str | Path = ".env") -> tuple[str, str]:
    token, chat_id = _setting(TOKEN_VAR, env_file), _setting(CHAT_VAR, env_file)
    if not token or not chat_id:
        raise AlertError(f"set {TOKEN_VAR} and {CHAT_VAR} in {env_file} or in the environment")
    return token, chat_id


def alert_language(env_file: str | Path = ".env", override: str | None = None) -> str:
    """--alert-lang, then NETPULSE_LANG, then English."""
    lang = (override or _setting(LANG_VAR, env_file) or "en").lower()
    return lang if lang in LANGUAGES else "en"
