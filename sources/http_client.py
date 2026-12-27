"""Resilient zero-dependency HTTP client with retry/backoff and token redaction."""

from __future__ import annotations

import gzip
import json
import re
import time
import urllib.error
import urllib.request
from typing import Any

DEFAULT_USER_AGENT = "NewLifeWatch/2.0 (+https://github.com/franclod/newlife-watch)"
TRANSIENT_HTTP_CODES = {429, 500, 502, 503, 504}
_TOKEN_RE = re.compile(r"(bot)([0-9]+:[A-Za-z0-9_-]+)")
_QUERY_SECRET_RE = re.compile(r"([?&](?:key|api_key|app_key|token|secret)=)([^&\s\"']+)", re.IGNORECASE)
_GOOGLE_KEY_RE = re.compile(r"\b(?:AIza[A-Za-z0-9_-]{20,}|AQ\.[A-Za-z0-9_-]{20,})\b")


def redact_secrets(text: str) -> str:
    """Strip Telegram bot tokens and API keys from error messages or URLs before logging."""
    cleaned = _TOKEN_RE.sub(r"\1<REDACTED>", str(text or ""))
    cleaned = _QUERY_SECRET_RE.sub(r"\1<REDACTED>", cleaned)
    return _GOOGLE_KEY_RE.sub("<REDACTED_KEY>", cleaned)


def _parse_retry_after(exc: urllib.error.HTTPError, default_wait: float) -> float:
    """Extract Retry-After header or Telegram JSON retry_after when present."""
    header_val = exc.headers.get("Retry-After") if exc.headers else None
    if header_val:
        try:
            return max(0.5, float(header_val))
        except ValueError:
            pass
    try:
        raw = exc.read().decode("utf-8", errors="ignore")
        payload = json.loads(raw)
        retry_after = payload.get("parameters", {}).get("retry_after")
        if retry_after is not None:
            return max(0.5, float(retry_after) + 0.5)
    except Exception:
        pass
    return default_wait


def http_request(
    url: str,
    *,
    method: str = "GET",
    headers: dict[str, str] | None = None,
    data: bytes | None = None,
    timeout: int = 20,
    max_retries: int = 3,
    backoff_base: float = 0.8,
    sleep_fn=time.sleep,
) -> bytes:
    """Perform an HTTP request with bounded retries on transient network/5xx/429 errors."""
    req_headers = {"User-Agent": DEFAULT_USER_AGENT}
    if headers:
        req_headers.update(headers)

    attempt = 0
    while True:
        attempt += 1
        req = urllib.request.Request(url, data=data, headers=req_headers, method=method)
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                raw = resp.read()
                if raw[:2] == b"\x1f\x8b":
                    try:
                        return gzip.decompress(raw)
                    except OSError:
                        return raw
                return raw
        except urllib.error.HTTPError as exc:
            if exc.code in TRANSIENT_HTTP_CODES and attempt < max_retries:
                wait_s = _parse_retry_after(exc, backoff_base * (2 ** (attempt - 1)))
                sleep_fn(min(wait_s, 30.0))
                continue
            body = ""
            try:
                body = exc.read().decode("utf-8", errors="ignore")[:300]
            except Exception:
                pass
            raise urllib.error.HTTPError(
                redact_secrets(exc.url or url),
                exc.code,
                redact_secrets(f"{exc.reason} ({body})" if body else str(exc.reason)),
                exc.headers,
                None,
            ) from None
        except (urllib.error.URLError, TimeoutError) as exc:
            if attempt < max_retries:
                sleep_fn(backoff_base * (2 ** (attempt - 1)))
                continue
            raise RuntimeError(f"HTTP request failed after {attempt} attempts: {redact_secrets(str(exc))}") from None


def fetch_json(
    url: str,
    *,
    method: str = "GET",
    headers: dict[str, str] | None = None,
    json_body: Any = None,
    timeout: int = 20,
    max_retries: int = 3,
) -> Any:
    req_headers = dict(headers or {})
    data = None
    if json_body is not None:
        data = json.dumps(json_body).encode("utf-8")
        req_headers.setdefault("Content-Type", "application/json")
    raw = http_request(
        url,
        method=method,
        headers=req_headers,
        data=data,
        timeout=timeout,
        max_retries=max_retries,
    )
    return json.loads(raw.decode("utf-8"))
