"""PII and sensitive-data detection and masking (DPDP Act 2023: data minimisation, purpose limitation).

Policy per entity type
----------------------
* ``TOKENISE``  email / phone / address -> keyed pseudonymous token; original kept only in the restricted vault.
* ``DROP``      Aadhaar / PAN / DOB -> removed irreversibly; not required for the L&D purpose, never stored.
* Health and other special-category sentences are dropped entirely and raise an over-collection alert.

Findings never contain raw values, so they are safe to write to the audit log.
"""

from __future__ import annotations

import hashlib
import hmac
import re
from dataclasses import dataclass
from enum import Enum
from functools import partial
from typing import Any

from ..common import VAULT, read_json, write_json

# Production: fetched from the secrets manager and rotated quarterly.
_SALT = b"nimbus-ld-pseudonymisation-salt-rotate-quarterly"


class Action(str, Enum):
    TOKENISE = "tokenised"
    DROP = "dropped_irreversibly"


@dataclass(frozen=True)
class PiiRule:
    kind: str
    pattern: re.Pattern[str]
    action: Action


RULES: tuple[PiiRule, ...] = (
    PiiRule("AADHAAR", re.compile(r"\b[2-9]\d{3}\s?\d{4}\s?\d{4}\b"), Action.DROP),
    PiiRule("PAN", re.compile(r"\b[A-Z]{5}\d{4}[A-Z]\b"), Action.DROP),
    PiiRule("DOB", re.compile(r"\bDOB:?\s*\d{1,2}[/-]\d{1,2}[/-]\d{2,4}"), Action.DROP),
    PiiRule("EMAIL", re.compile(r"\b[\w.+-]+@[\w-]+\.[\w.]+\b"), Action.TOKENISE),
    PiiRule("PHONE", re.compile(r"(?:\+91[\s-]?)?(?:\d{2}\s\d{4}\s\d{4}|[6-9]\d{4}[\s-]?\d{5})\b"), Action.TOKENISE),
    PiiRule("ADDRESS", re.compile(r"Address:[^\n|]+"), Action.TOKENISE),
)
SENSITIVE_KINDS = frozenset({"AADHAAR", "PAN", "DOB", "HEALTH_SPECIAL_CATEGORY"})

_HEALTH = re.compile(
    r"[^\n.]*\b(surgery|pregnan\w*|diagnos\w*|medical condition|illness|disabilit\w*|therapy|mental health)\b[^\n.]*\.?",
    re.IGNORECASE,
)
_HEALTH_PLACEHOLDER = " [REDACTED_SENSITIVE_PERSONAL_NOTE]"


def _hmac(value: str) -> str:
    return hmac.new(_SALT, value.encode(), hashlib.sha256).hexdigest()


def token(kind: str, value: str) -> str:
    return f"[{kind}_{_hmac(value)[:6]}]"


def pseudonymous_id(employee_id: str) -> str:
    """Stable keyed pseudonym used as the entity key in Silver, features and plans."""
    return "P-" + _hmac(employee_id)[:10]


def scrub(text: str | None, owner: str) -> tuple[str | None, list[dict[str, Any]]]:
    """Mask PII in ``text``. Returns the masked text and value-free findings."""
    findings: list[dict[str, Any]] = []
    if not text:
        return text, findings

    for match in _HEALTH.finditer(text):
        findings.append({"type": "HEALTH_SPECIAL_CATEGORY", "action": Action.DROP.value, "chars": len(match.group(0))})
    text = _HEALTH.sub(_HEALTH_PLACEHOLDER, text)

    vault_entries: dict[str, str] = {}
    for rule in RULES:
        text = rule.pattern.sub(partial(_replace_match, rule, findings, vault_entries), text)

    if vault_entries:
        _store_in_vault(owner, vault_entries)
    return text, findings


def _replace_match(rule: PiiRule, findings: list[dict[str, Any]], vault: dict[str, str], match: re.Match[str]) -> str:
    return _apply(rule, match.group(0), findings, vault)


def _apply(rule: PiiRule, value: str, findings: list[dict[str, Any]], vault: dict[str, str]) -> str:
    if rule.action is Action.DROP:
        findings.append({"type": rule.kind, "action": rule.action.value})
        return f"[{rule.kind}_REMOVED]"
    tok = token(rule.kind, value)
    vault[tok] = value
    findings.append({"type": rule.kind, "action": rule.action.value, "token": tok})
    return tok


def _store_in_vault(owner: str, entries: dict[str, str]) -> None:
    """Prototype vault on local disk. Production: KMS-encrypted store, DPO-only access, 180-day retention."""
    VAULT.mkdir(parents=True, exist_ok=True)
    path = VAULT / f"{pseudonymous_id(owner)}.json"
    existing = read_json(path) if path.exists() else {}
    existing.update(entries)
    write_json(path, existing)
