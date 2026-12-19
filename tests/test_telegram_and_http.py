"""Tests for Telegram HTML formatting, UTF-16 chunking, 429 retry_after, and HTTP client retries."""

from __future__ import annotations

import io
import json
import urllib.error
from unittest.mock import MagicMock, patch

import pytest

from notifier_telegram import (
    TELEGRAM_MAX_LEN,
    build_telegram_messages,
    format_offer_card,
    send_telegram_message,
    utf16_len,
    utf16_visible_len,
)
from sources.http_client import http_request, redact_secrets


def test_utf16_len_counts_surrogate_pairs_for_emoji():
    # Rocket emoji is 1 Python code point but 2 UTF-16 code units
    assert len("🚀") == 1
    assert utf16_len("🚀") == 2
    assert utf16_visible_len("<b>Hello 🚀 &amp; world</b>") == utf16_len("Hello 🚀 & world")


def test_format_offer_card_escapes_html_special_chars(make_offer):
    offer = make_offer(
        title="Control <R&D> & Power",
        company='ACME "Labs" & Co',
        location="Munich > Bavaria",
        url="https://example.com/job?a=1&b=2",
    )
    card = format_offer_card(offer)
    assert "&lt;R&amp;D&gt;" in card
    assert "&amp; Co" in card
    assert "a=1&amp;b=2" in card


def test_build_telegram_messages_splits_chunks_under_utf16_limit(make_offer):
    offers = [
        make_offer(
            uid=f"test:{i}",
            title=f"Power Electronics & Control Engineer #{i} " + ("Simulink " * 15),
            company=f"Startup {i}",
            location="Munich, Germany",
            score=90 - i,
        )
        for i in range(25)
    ]
    messages = build_telegram_messages(offers, header="🔔 <b>Test Digest</b>")
    assert len(messages) >= 2
    for msg in messages:
        assert utf16_visible_len(msg) <= TELEGRAM_MAX_LEN


def test_redact_secrets_strips_telegram_bot_token():
    leaked = "https://api.telegram.org/bot123456789:AAFakeSecretToken_abc123/sendMessage"
    sanitized = redact_secrets(leaked)
    assert "123456789" not in sanitized
    assert "AAFakeSecretToken" not in sanitized
    assert "bot<REDACTED>" in sanitized


def test_redact_secrets_strips_query_and_google_api_keys():
    leaked_url = "https://generativelanguage.googleapis.com/v1beta/models/x?key=AQ.FakeSecretKey1234567890abcd&app_key=my_adzuna_secret"
    sanitized = redact_secrets(leaked_url)
    assert "FakeSecretKey" not in sanitized
    assert "my_adzuna_secret" not in sanitized
    assert "key=<REDACTED>" in sanitized
    assert "app_key=<REDACTED>" in sanitized
    assert "<REDACTED_KEY>" in redact_secrets("Error with AIzaSyFakeExampleKey1234567890abcdef")
    assert "<REDACTED_KEY>" in redact_secrets("Error with AQ.Ab8FakeExampleKey1234567890abcdef")


def test_send_telegram_message_honors_429_retry_after_then_succeeds():
    err_body = json.dumps({"ok": False, "error_code": 429, "parameters": {"retry_after": 3}}).encode("utf-8")
    http_429 = urllib.error.HTTPError(
        url="https://api.telegram.org/bot123:ABC/sendMessage",
        code=429,
        msg="Too Many Requests",
        hdrs={},
        fp=io.BytesIO(err_body),
    )
    ok_resp = MagicMock()
    ok_resp.__enter__.return_value.read.return_value = b'{"ok": true}'

    slept: list[float] = []
    with patch("urllib.request.urlopen", side_effect=[http_429, ok_resp]) as mock_open:
        send_telegram_message(
            "123:ABC",
            "999",
            "<b>Hello</b>",
            max_retries=3,
            sleep_fn=slept.append,
        )

    assert mock_open.call_count == 2
    assert slept == [3.5]


def test_http_request_retries_transient_503_and_does_not_retry_404():
    err_503 = urllib.error.HTTPError("https://example.com", 503, "Service Unavailable", {}, io.BytesIO(b"busy"))
    ok_resp = MagicMock()
    ok_resp.__enter__.return_value.read.return_value = b'{"status":"ok"}'

    slept: list[float] = []
    with patch("urllib.request.urlopen", side_effect=[err_503, ok_resp]) as mock_open:
        raw = http_request("https://example.com", max_retries=3, sleep_fn=slept.append)
    assert raw == b'{"status":"ok"}'
    assert mock_open.call_count == 2
    assert len(slept) == 1

    err_404 = urllib.error.HTTPError("https://example.com/missing", 404, "Not Found", {}, io.BytesIO(b"nope"))
    with patch("urllib.request.urlopen", side_effect=err_404) as mock_404:
        with pytest.raises(urllib.error.HTTPError) as exc_info:
            http_request("https://example.com/missing", max_retries=3, sleep_fn=lambda _: None)
    assert exc_info.value.code == 404
    assert mock_404.call_count == 1
