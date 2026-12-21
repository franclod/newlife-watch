"""Shared profile keyword scorer.

L'automatisme industriel (PLC, armoires, SCADA…) n'est plus pénalisé : ses mots-clés
rapportent des points et alimentent une catégorie à part. Plus d'alertes de langue.
"""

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
        # Expressions techniques retirées du titre avant le test d'exclusion, pour qu'un mot
        # exclu ne bloque pas un vrai poste (« power quality », « power stage », « commercial vehicle »…)
        self.title_safe_phrases = sorted(
            (strip_accents(p) for p in scoring_cfg.get("title_safe_phrases", [])), key=len, reverse=True
        )
        # Detects explicit candidate experience floors >= 5 years on whitespace-normalized text
        # while keeping junior ranges like "2-5 years", "3 to 5 years", or "2-6 ans"
        self.senior_exp_patterns = [
            re.compile(
                r"(?<![0-4]-)(?<![0-4] - )(?<![0-4] to )(?<![0-4] a )(?<![0-4]/)"
                r"\b(?:minimum (?:of )?|at least |au moins )?(?:[5-9]|1[0-5])\+\s*(?:years?|ans)\b"
                r"[^.\n]{0,60}\b(?:experience|industry|professional|design|engineering|development|proven|hands-on|d'experience)\b",
                re.I,
            ),
            re.compile(
                r"\b(?:minimum (?:of )?|at least |au moins )(?:[5-9]|1[0-5])\+?\s*(?:years?|ans)\b"
                r"[^.\n]{0,60}\b(?:experience|industry|professional|engineering|d'experience)\b",
                re.I,
            ),
            re.compile(
                r"\b(?:experience|d'experience)[^.\n]{0,30}"
                r"(?:minimum (?:de |of )?|at least |au moins )(?:[5-9]|1[0-5])\+?\s*(?:years?|ans)\b",
                re.I,
            ),
        ]

    def is_excluded_title(self, title: str) -> bool:
        t = strip_accents(title)
        for phrase in self.title_safe_phrases:
            t = t.replace(phrase, " ")
        return any(p.search(t) for p in self.exclude_title)

    def requires_senior_experience(self, body: str) -> bool:
        """Return True if the full job description explicitly requires >= 5 years minimum experience."""
        if not body:
            return False
        norm = re.sub(r"[–—]", "-", strip_accents(body))
        norm = re.sub(r"\s+", " ", norm)
        return any(p.search(norm) for p in self.senior_exp_patterns)

    def detect_plc_signals(self, title: str, body: str = "") -> list[str]:
        full_norm = strip_accents(f"{title}\n{body}")
        return [k for k, pat in self.plc if pat.search(full_norm)]

    def detect_off_discipline(self, title: str, body: str = "") -> list[str]:
        """Detect mechanical/thermal/fluid/geothermal/structural roles outside electrical/control CV."""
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

        # Automatisme industriel : catégorie à part, sans malus (penalize_plc est conservé
        # pour compatibilité mais n'a plus d'effet). Chaque signal PLC rapporte des points.
        plc_hits = self.detect_plc_signals(title, body)
        if plc_hits:
            plc_in_title = bool(self.detect_plc_signals(title, ""))
            tech_score += min(12 * len(plc_hits) + (8 if plc_in_title else 0), 45)
            for k in plc_hits:
                if k not in matched:
                    matched.append(k)

        # Heavily penalize thermal/cooling/fluid-mechanics/mechanical/geothermal roles (RF n'est plus pénalisé)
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

        warnings: list[str] = []  # alertes de langue supprimées
        return tech_score, matched, warnings
