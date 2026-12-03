"""Telegram alerts, sent only when a device changes status.

NetPulse is meant to run every few minutes from cron. Sending the same
"router is DOWN" message on every run would bury the useful ones, so the
last known status of each device is kept in a small JSON state file and an
alert goes out only on a change (UP -> DOWN, DOWN -> UP, ...).

Only the standard library is used: no extra dependency for one HTTP call.
"""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from pathlib import Path

from .checks import DEGRADED, DOWN, UP, DeviceResult

TELEGRAM_API = "https://api.telegram.org"
TOKEN_VAR = "TELEGRAM_BOT_TOKEN"
CHAT_VAR = "TELEGRAM_CHAT_ID"
MAX_MESSAGE_CHARS = 4000  # Telegram's limit is 4096

# Which statuses count as a problem for each --alert-on level.
ALERT_LEVELS = {
    "down": {DOWN},
    "degraded": {DOWN, DEGRADED},
}

_ICONS = {UP: "✅", DEGRADED: "⚠️", DOWN: "\U0001f534"}


class AlertError(Exception):
    """Alerting is misconfigured or Telegram rejected the message."""


@dataclass
class Change:
    result: DeviceResult
    previous: str | None  # None the first time a device is seen


# ---------------------------------------------------------------- config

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


def telegram_config(env_file: str | Path = ".env") -> tuple[str, str]:
    """Token and chat id: environment variables win over the .env file."""
    file_values = load_env_file(env_file)
    token = os.environ.get(TOKEN_VAR) or file_values.get(TOKEN_VAR, "")
    chat_id = os.environ.get(CHAT_VAR) or file_values.get(CHAT_VAR, "")
    if not token or not chat_id:
        raise AlertError(f"set {TOKEN_VAR} and {CHAT_VAR} in {env_file} or in the environment")
    return token, chat_id


# ---------------------------------------------------------------- state

def load_state(path: str | Path) -> dict[str, str]:
    """Last known status per device, e.g. {"router": "UP"}."""
    path = Path(path)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return {str(k): str(v) for k, v in data.get("devices", {}).items()} if isinstance(data, dict) else {}


def save_state(path: str | Path, results: list[DeviceResult]) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    data = {"devices": {r.name: r.status for r in results}}
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def find_changes(results: list[DeviceResult], previous: dict[str, str], level: str = "down") -> list[Change]:
    """Devices worth an alert: a new problem, or recovery from one.

    A device seen for the first time only alerts if it already has a problem.
    """
    problems = ALERT_LEVELS[level]
    changes = []
    for r in results:
        before = previous.get(r.name)
        if before == r.status:
            continue
        was_problem = before in problems
        is_problem = r.status in problems
        if is_problem or was_problem:
            changes.append(Change(result=r, previous=before))
    return changes


# ---------------------------------------------------------------- message

def format_message(changes: list[Change]) -> str:
    lines = ["NetPulse alert"]
    for c in changes:
        r = c.result
        icon = _ICONS.get(r.status, "")
        arrow = f"{c.previous} -> {r.status}" if c.previous else r.status
        lines.append(f"{icon} {r.name} ({r.host}): {arrow}")
        for issue in r.issues:
            lines.append(f"   - {issue}")
    lines.append(f"Checked at {changes[0].result.checked_at}" if changes else "")
    message = "\n".join(line for line in lines if line)
    if len(message) > MAX_MESSAGE_CHARS:
        message = message[: MAX_MESSAGE_CHARS - 20] + "\n... (truncated)"
    return message


# ---------------------------------------------------------------- send

def send_telegram(token: str, chat_id: str, text: str, timeout: float = 10.0) -> None:
    url = f"{TELEGRAM_API}/bot{token}/sendMessage"
    body = urllib.parse.urlencode({"chat_id": chat_id, "text": text}).encode()
    request = urllib.request.Request(url, data=body, method="POST")
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        # Telegram explains the problem in the body (bad token, wrong chat id...).
        try:
            detail = json.loads(exc.read().decode("utf-8")).get("description", "")
        except (ValueError, OSError):
            detail = ""
        raise AlertError(f"Telegram answered HTTP {exc.code}: {detail or exc.reason}") from None
    except (urllib.error.URLError, OSError, ValueError) as exc:
        reason = getattr(exc, "reason", exc)
        raise AlertError(f"could not reach Telegram: {reason}") from None
    if not payload.get("ok"):
        raise AlertError(f"Telegram rejected the message: {payload.get('description', 'unknown error')}")


def process_alerts(results: list[DeviceResult], state_path: str | Path, env_file: str | Path = ".env",
                   level: str = "down", sender=send_telegram) -> list[Change]:
    """Compare with the last run, send one message for the changes, save the new state.

    The state is only saved after a successful send, so a failed alert is
    retried on the next run instead of being lost.
    """
    changes = find_changes(results, load_state(state_path), level)
    if changes:
        token, chat_id = telegram_config(env_file)
        sender(token, chat_id, format_message(changes))
    save_state(state_path, results)
    return changes
