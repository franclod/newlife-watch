"""Tests for HTTP client retries, Retry-After handling, and secret redaction."""

from __future__ import annotations

import io
import urllib.error
from unittest.mock import MagicMock, patch

import pytest

from sources.http_client import http_request, redact_secrets


def test_redact_secrets_strips_bearer_query_and_google_api_keys():
    leaked_url = "https://generativelanguage.googleapis.com/v1beta/models/x?key=AQ.FakeSecretKey1234567890abcd&app_key=my_adzuna_secret"
    sanitized = redact_secrets(leaked_url)
    assert "FakeSecretKey" not in sanitized
    assert "my_adzuna_secret" not in sanitized
    assert "key=<REDACTED>" in sanitized
    assert "app_key=<REDACTED>" in sanitized
    assert "<REDACTED_KEY>" in redact_secrets("Error with AIzaSyFakeExampleKey1234567890abcdef")
    assert "<REDACTED_KEY>" in redact_secrets("Error with AQ.Ab8FakeExampleKey1234567890abcdef")
    assert "Bearer <REDACTED>" in redact_secrets("Authorization: Bearer eyJhbGciOiJSUzI1NiJ9.secret")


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
