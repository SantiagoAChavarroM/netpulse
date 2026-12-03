"""Telegram Bot API client (sendMessage only).

The standard library is enough for one HTTP call, so no extra dependency.
"""

from __future__ import annotations

import json
import urllib.error
import urllib.parse
import urllib.request

from .config import AlertError

TELEGRAM_API = "https://api.telegram.org"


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
