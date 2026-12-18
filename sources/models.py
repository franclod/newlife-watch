"""Shared data model, HTTP helper, and scoring utilities for job_watch_bot."""

from __future__ import annotations

import json
import re
import unicodedata
import urllib.request
from dataclasses import dataclass, field
from typing import Any

USER_AGENT = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)


def strip_accents(text: str) -> str:
    if not text:
        return ""
    norm = unicodedata.normalize("NFKD", text)
    return "".join(ch for ch in norm if not unicodedata.combining(ch)).lower()


def clean_ws(text: str) -> str:
    return re.sub(r"\s+", " ", (text or "")).strip()


def http_get(url: str, headers: dict[str, str] | None = None, timeout: int = 18) -> str:
    hdrs = {"User-Agent": USER_AGENT}
    if headers:
        hdrs.update(headers)
    req = urllib.request.Request(url, headers=hdrs)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read().decode("utf-8", errors="ignore")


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
    req = urllib.request.Request(url, data=data, headers=hdrs)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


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
