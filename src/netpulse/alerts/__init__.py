"""Telegram alerts, sent only when a device changes status.

    config.py    credentials and language
    state.py     last known status of each device
    messages.py  texts in English and Spanish
    telegram.py  Bot API client
"""

from __future__ import annotations

from pathlib import Path

from ..models import DeviceResult
from .config import LANGUAGES, AlertError, alert_language, telegram_config
from .messages import format_message
from .state import ALERT_LEVELS, Change, find_changes, load_state, next_state, save_state
from .telegram import send_telegram

__all__ = ["ALERT_LEVELS", "LANGUAGES", "AlertError", "Change", "alert_language", "process_alerts"]


def process_alerts(results: list[DeviceResult], state_path: str | Path, env_file: str | Path = ".env",
                   level: str = "down", lang: str | None = None, sender=send_telegram) -> list[Change]:
    """Compare with the last run, send one message for the changes, save the new state.

    The state is only saved after a successful send, so a failed alert is
    retried on the next run instead of being lost.
    """
    previous = load_state(state_path)
    changes = find_changes(results, previous, level)
    if changes:
        token, chat_id = telegram_config(env_file)
        sender(token, chat_id, format_message(changes, alert_language(env_file, lang)))
    save_state(state_path, next_state(results, previous))
    return changes
