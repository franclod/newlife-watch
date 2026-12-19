"""Shared data model, HTML/JSON-LD extraction, and resilient HTTP utilities."""

from __future__ import annotations

import html as html_lib
import json
import re
import unicodedata
from dataclasses import dataclass, field
from typing import Any

from .http_client import http_request

USER_AGENT = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)

_SCRIPT_STYLE_RE = re.compile(r"<(script|style)\b[^>]*>.*?</\1>", re.I | re.S)
_HTML_TAG_RE = re.compile(r"<[^>]+>")
_JSONLD_RE = re.compile(
    r'<script[^>]*type=["\']application/ld\+json["\'][^>]*>(.*?)</script>',
    re.I | re.S,
)


def strip_accents(text: str) -> str:
    if not text:
        return ""
    norm = unicodedata.normalize("NFKD", text)
    return "".join(ch for ch in norm if not unicodedata.combining(ch)).lower()


def clean_ws(text: str) -> str:
    return re.sub(r"\s+", " ", (text or "")).strip()


def strip_html(raw: str) -> str:
    """Convert raw or HTML-escaped markup (e.g. Greenhouse/Ashby/JSON-LD) into clean plain text."""
    if not raw:
        return ""
    # Unescape twice to handle double-encoded API payloads such as Greenhouse content
    txt = html_lib.unescape(html_lib.unescape(str(raw)))
    txt = _SCRIPT_STYLE_RE.sub(" ", txt)
    txt = re.sub(r"<(br|p|div|li|h[1-6]|tr)\b[^>]*>", "\n", txt, flags=re.I)
    txt = _HTML_TAG_RE.sub(" ", txt)
    txt = html_lib.unescape(txt)
    lines = [clean_ws(line) for line in txt.splitlines()]
    return "\n".join(line for line in lines if line)


def extract_jobposting_jsonld(page_html: str) -> dict[str, Any]:
    """Extract schema.org JobPosting JSON-LD object from an offer page if present."""
    for raw_block in _JSONLD_RE.findall(page_html or ""):
        try:
            obj = json.loads(raw_block.strip())
        except json.JSONDecodeError:
            continue
        candidates = obj if isinstance(obj, list) else [obj]
        for item in candidates:
            if not isinstance(item, dict):
                continue
            if item.get("@type") == "JobPosting":
                return item
            graph = item.get("@graph")
            if isinstance(graph, list):
                for node in graph:
                    if isinstance(node, dict) and node.get("@type") == "JobPosting":
                        return node
    return {}


def http_get(url: str, headers: dict[str, str] | None = None, timeout: int = 18) -> str:
    hdrs = {"User-Agent": USER_AGENT}
    if headers:
        hdrs.update(headers)
    raw = http_request(url, method="GET", headers=hdrs, timeout=timeout, max_retries=3)
    return raw.decode("utf-8", errors="ignore")


def http_post_json(
    url: str,
    payload: dict[str, Any],
    headers: dict[str, str] | None = None,
    timeout: int = 20,
) -> dict[str, Any]:
    hdrs = {
        "User-Agent": USER_AGENT,
        "Content-Type": "application/json",
        "Accept": "application/json",
    }
    if headers:
        hdrs.update(headers)
    data = json.dumps(payload).encode("utf-8")
    raw = http_request(url, method="POST", headers=hdrs, data=data, timeout=timeout, max_retries=3)
    return json.loads(raw.decode("utf-8"))


def compile_kw(keyword: str) -> re.Pattern[str]:
    kw = strip_accents(keyword).strip()
    escaped = re.escape(kw)
    left = r"(?<![a-z0-9])" if kw and kw[0].isalnum() else ""
    right = r"(?![a-z0-9])" if kw and kw[-1].isalnum() else ""
    return re.compile(f"{left}{escaped}{right}", re.IGNORECASE)


@dataclass
class JobOffer:
    uid: str
    track: str              # "vie" | "islands" | "eu" | "startups"
    track_label: str        # e.g. "🌍 V.I.E"
    source: str             # e.g. "Business France", "CERN", "ESA", "WTTJ", "Greenhouse"
    title: str
    company: str
    location: str
    url: str
    score: int
    company_tag: str = ""   # e.g. "Startup / PME (79p)", "Institution UE", "ESN / Conseil"
    compensation: str = ""  # e.g. "4 269 €/mois"
    remote: bool = False
    duration_or_contract: str = ""
    matched_keywords: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    summary: str = ""
    description: str = ""   # Full plain-text job description + qualifications analyzed by scorer & matcher
