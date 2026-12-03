import io
import urllib.error

import pytest

from netpulse.alerts import telegram
from netpulse.alerts.config import AlertError
from netpulse.alerts.telegram import send_telegram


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

    monkeypatch.setattr(telegram.urllib.request, "urlopen", fake_urlopen)
    send_telegram("123:abc", "42", "hello")
    assert seen["url"] == "https://api.telegram.org/bot123:abc/sendMessage"
    assert "chat_id=42" in seen["body"] and "text=hello" in seen["body"]


def test_send_telegram_reports_api_error(monkeypatch):
    def fake_urlopen(request, timeout):
        body = io.BytesIO(b'{"ok": false, "description": "Unauthorized"}')
        raise urllib.error.HTTPError(request.full_url, 401, "Unauthorized", {}, body)

    monkeypatch.setattr(telegram.urllib.request, "urlopen", fake_urlopen)
    with pytest.raises(AlertError, match="401: Unauthorized"):
        send_telegram("bad", "42", "hello")
