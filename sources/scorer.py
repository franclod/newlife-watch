"""Shared profile keyword scorer with strict discipline and PLC filtering."""

from __future__ import annotations

import re
from typing import Any

from .models import compile_kw, strip_accents


class ProfileScorer:
    def __init__(self, scoring_cfg: dict[str, Any]):
        self.core = [(k, int(w), compile_kw(k)) for k, w in scoring_cfg["core_keywords"].items()]
        self.adj = [(k, int(w), compile_kw(k)) for k, w in scoring_cfg["adjacent_keywords"].items()]
        self.plc = [(k, compile_kw(k)) for k in scoring_cfg.get("plc_automation_keywords", [])]
        self.off_discipline = [
            (k, compile_kw(k)) for k in scoring_cfg.get("off_discipline_keywords", [])
        ]
        self.strip_phrases = [strip_accents(p) for p in scoring_cfg.get("false_positive_phrases", [])]
        self.exclude_title = [compile_kw(k) for k in scoring_cfg.get("exclude_title_keywords", [])]
        self.lang_patterns = [
            ("Allemand requis", re.compile(r"(allemand|german)[^.\n]{0,35}(courant|bilingue|fluent|native|required|indispensable|c1|c2)", re.I)),
            ("Allemand requis", re.compile(r"(fluent|native|business)\s+german", re.I)),
            ("Japonais requis", re.compile(r"(japonais|japanese)[^.\n]{0,35}(courant|bilingue|fluent|native|required|indispensable|jlpt)", re.I)),
            ("Espagnol courant requis", re.compile(r"(espagnol|spanish)[^.\n]{0,35}(courant|bilingue|fluent|native|required|indispensable|c1|c2)", re.I)),
            ("Néerlandais requis", re.compile(r"(neerlandais|dutch)[^.\n]{0,35}(courant|bilingue|fluent|native|required|indispensable)", re.I)),
        ]

    def is_excluded_title(self, title: str) -> bool:
        t = strip_accents(title)
        return any(p.search(t) for p in self.exclude_title)

    def detect_plc_signals(self, title: str, body: str = "") -> list[str]:
        full_norm = strip_accents(f"{title}\n{body}")
        return [k for k, pat in self.plc if pat.search(full_norm)]

    def detect_off_discipline(self, title: str, body: str = "") -> list[str]:
        """Detect mechanical/thermal/fluid/geothermal/RF/structural roles outside electrical/control CV."""
        full_norm = strip_accents(f"{title}\n{body}")
        return [k for k, pat in self.off_discipline if pat.search(full_norm)]

    def score_text(
        self,
        title: str,
        body: str = "",
        penalize_plc: bool = True,
    ) -> tuple[int, list[str], list[str]]:
        """Return (tech_score, matched_keywords, warnings)."""
        title_norm = strip_accents(title)
        full_norm = strip_accents(f"{title}\n{body}")
        for phrase in self.strip_phrases:
            full_norm = full_norm.replace(phrase, " ")

        core_score = 0
        adj_score = 0
        matched: list[str] = []

        for kw, weight, pat in self.core:
            if pat.search(full_norm):
                matched.append(kw)
                core_score += weight + (6 if pat.search(title_norm) else 0)

        for kw, weight, pat in self.adj:
            if pat.search(full_norm):
                if kw not in matched:
                    matched.append(kw)
                adj_score += weight + (4 if pat.search(title_norm) else 0)

        tech_score = min(core_score, 75) + min(adj_score, 40)

        if penalize_plc:
            plc_hits = self.detect_plc_signals(title, body)
            if plc_hits:
                tech_score -= 30 if core_score < 28 else 16

        # Heavily penalize thermal/cooling/fluid-mechanics/mechanical/geothermal/RF roles
        off_hits = self.detect_off_discipline(title, body)
        if off_hits:
            has_strong_elec_ctrl = any(
                k in matched
                for k in (
                    "simulink", "motor control", "commande moteur", "mtpa", "mtpv",
                    "foc", "power electronics", "electronique de puissance",
                    "power converter", "inverter", "pemfc", "fuel cell", "gnc", "flight control",
                )
            )
            if not has_strong_elec_ctrl:
                tech_score -= 45

        warnings: list[str] = []
        for label, pat in self.lang_patterns:
            if pat.search(full_norm) and label not in warnings:
                warnings.append(label)

        return tech_score, matched, warnings
