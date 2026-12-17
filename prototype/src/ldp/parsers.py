"""Deterministic parsers for unstructured / semi-structured inputs (resumes, notes, briefs, transcripts).

Deterministic, explainable extraction is chosen over an LLM extractor for the gate-critical path so that
every extracted fact carries an exact evidence span (line number + snippet) for auditability. An LLM-based
extractor can be slotted in behind the same interface (see report section 4.4).
"""

from __future__ import annotations

import csv
import io
import re

import yaml

from .common import load_yaml

TAX = load_yaml("skills_taxonomy.yaml")
STRONG_VERBS = re.compile(r"\b(built|designed|led|tuned|owned|architected|migrat\w+|rewrote|handled|authored)\b", re.I)


def parse_front_matter(text: str) -> tuple[dict, str]:
    if text.startswith("---"):
        _, fm, body = text.split("---", 2)
        return yaml.safe_load(fm) or {}, body.strip()
    return {}, text


def parse_csv(text: str) -> list[dict]:
    return list(csv.DictReader(io.StringIO(text)))


def extract_years(text: str) -> float | None:
    vals = [float(m.group(1)) for m in re.finditer(r"(\d+(?:\.\d+)?)\s+years", text or "")]
    return max(vals) if vals else None


class SkillExtractor:
    def __init__(self):
        self.rx = []
        for skill, meta in TAX["skills"].items():
            for alias in meta["aliases"]:
                self.rx.append((skill, alias, re.compile(r"(?<![\w-])" + re.escape(alias) + r"(?![\w-])", re.I)))

    def find(self, text: str) -> list[dict]:
        hits, seen = [], set()
        for ln, line in enumerate((text or "").splitlines(), 1):
            for skill, alias, rx in self.rx:
                if rx.search(line) and (skill, ln) not in seen:
                    seen.add((skill, ln))
                    hits.append({"skill": skill, "alias": alias, "line": ln, "snippet": line.strip()[:140]})
        return hits

    def resume_evidence(self, text: str) -> dict[str, dict]:
        """Skill -> evidenced level (2 = listed/used, 3 = strong-verb project bullet) with evidence span."""
        best: dict[str, dict] = {}
        for h in self.find(text):
            lvl = 3 if STRONG_VERBS.search(h["snippet"]) and h["snippet"].startswith("-") else 2
            if "basic" in h["snippet"].lower():
                lvl = 1
            if h["skill"] not in best or lvl > best[h["skill"]]["level"]:
                best[h["skill"]] = {"level": lvl, **h}
        return best


EXTRACTOR = SkillExtractor()

UNSAID_CATEGORIES = [
    ("undocumented_handoff", re.compile(r"\b(handoff|hand over|take over|on-call|rota)\b", re.I)),
    ("legacy_tool_quirk", re.compile(r"\b(legacy|restart|quirk|informatica|undocumented)\b", re.I)),
    ("informal_stakeholder_expectation", re.compile(r"\b(expect|escalate|controllers|present|cfo|inbox)\b", re.I)),
    ("team_norm", re.compile(r"\b(within \d+ hours|convention|channel|prefers)\b", re.I)),
]


def split_items(body: str) -> list[tuple[int, str]]:
    return [
        (i, line.lstrip("-* ").strip())
        for i, line in enumerate(body.splitlines(), 1)
        if line.strip().startswith(("-", "*"))
    ]


def classify_unsaid(text: str) -> str:
    for cat, rx in UNSAID_CATEGORIES:
        if rx.search(text):
            return cat
    return "other"
