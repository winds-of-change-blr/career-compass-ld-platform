"""Stage 1 - Multi-source ingestion into the Raw (Bronze) layer.

Each source file is wrapped in an immutable envelope with provenance (source system, uri, content hash,
ingestion time, run id, schema hint). Connectors are retried with exponential backoff; unparseable payloads
go to a dead-letter area instead of failing the run. An ingestion ledger (content hash) makes re-runs idempotent.
"""

from __future__ import annotations

import json
import re
import sqlite3
import time
from pathlib import Path
from typing import Any

from ..common import BRONZE, CFG, DEADLETTER, LAKE, SOURCES, log, now_iso, sha256_bytes, write_json
from ..errors import TransientConnectorError
from ..stage2_quality.pii import scrub

STAGE = "1-ingestion"

# folder -> (data category, source system of record, schema hint)
SOURCE_MAP = {
    "hrms/employee_master.json": ("employee_profiles", "HRMS employee master (Darwinbox export)", "hrms_employee_v1"),
    "resumes": ("employee_profiles", "ATS resume store", "free_text"),
    "interview_feedback": ("employee_profiles", "ATS interview scorecards", "interview_feedback_v1"),
    "week1_notes": ("employee_profiles", "Week-1 check-in form", "markdown_front_matter"),
    "appraisals": ("employee_profiles", "Performance management system", "appraisal_v1"),
    "feedback_360": ("employee_profiles", "360 feedback tool", "feedback360_v1"),
    "project_history": ("employee_profiles", "Jira / PPM project history", "csv"),
    "assignment_briefs": ("employee_profiles", "PoC & assignment tracker (Confluence)", "markdown_front_matter"),
    "jds": ("role_profiles", "Job architecture repository", "jd_v1"),
    "catalog": ("learning_catalog", "LMS catalogue API", "catalog_v1"),
    "hrms/leave_feed.csv": ("schedule_signals", "HRMS leave feed", "csv"),
    "hrms/shift_roster.csv": ("schedule_signals", "HRMS shift roster", "csv"),
    "calendars": ("schedule_signals", "Team calendars / Jira release calendar", "csv"),
    "adhoc": ("adhoc_documents", "SharePoint KT docs & Teams transcripts", "free_text"),
    "events": ("schedule_events", "Event bus (schedule-change topic)", "jsonl"),
    "cohort": ("historical_extract", "HR data warehouse extract (backtest cohort)", "csv"),
}


_failures_left = dict(CFG["ingestion"].get("simulate_transient_failures", {}))


def _connector_name(rel: str) -> str:
    return {"hrms/leave_feed.csv": "hrms_leave_feed"}.get(rel, rel.split("/")[0])


def _fetch(path: Path, rel: str) -> bytes:
    name = _connector_name(rel)
    if _failures_left.get(name, 0) > 0:
        _failures_left[name] -= 1
        raise TransientConnectorError(f"{name}: HTTP 503 from upstream (simulated)")
    return path.read_bytes()


def fetch_with_retry(path: Path, rel: str) -> bytes:
    """Fetch a source with exponential backoff on transient errors; re-raises after ``max_retries``."""
    retries: int = CFG["ingestion"]["max_retries"]
    backoff: list[float] = CFG["ingestion"]["backoff_seconds"]
    attempt = 1
    while True:
        try:
            data = _fetch(path, rel)
        except TransientConnectorError as exc:
            if attempt > retries:
                raise
            wait = backoff[min(attempt - 1, len(backoff) - 1)]
            log(
                STAGE, "transient_failure_retrying", "WARN", source=rel, attempt=attempt, backoff_s=wait, error=str(exc)
            )
            time.sleep(wait)
            attempt += 1
            continue
        if attempt > 1:
            log(STAGE, "retry_succeeded", source=rel, attempt=attempt)
        return data


def _ledger():
    LAKE.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(LAKE / "ingestion_ledger.sqlite")
    con.execute(
        "create table if not exists ledger(content_hash text primary key, source_uri text, bronze_path text, first_run text, first_seen text)"
    )
    return con


def _classify(rel: str):
    for key, val in SOURCE_MAP.items():
        if rel == key or rel.startswith(key + "/") or rel.startswith(key):
            return val
    return ("unclassified", "unknown", "unknown")


PERSONAL_CATEGORIES = frozenset({"employee_profiles", "adhoc_documents"})
_SUBJECT_ID = re.compile(r"EMP\d{4}")


def _scrub_json(node: Any, owner: str, findings: list[dict[str, Any]]) -> Any:
    if isinstance(node, dict):
        owner = node.get("employee_id", owner) if isinstance(node.get("employee_id"), str) else owner
        return {k: _scrub_json(v, owner, findings) for k, v in node.items()}
    if isinstance(node, list):
        return [_scrub_json(v, owner, findings) for v in node]
    if isinstance(node, str):
        masked, found = scrub(node, owner)
        findings.extend({**f, "owner": owner} for f in found)
        return masked
    return node


def minimise_before_landing(
    category: str, rel: str, payload: Any, text: str
) -> tuple[Any, str, list[dict[str, Any]], list[str]]:
    """Data minimisation at the edge (DPDP): personal sources are scrubbed BEFORE they are written to Bronze.

    Aadhaar, PAN, DOB and health/special-category text are dropped irreversibly; contact details are replaced by
    keyed tokens (originals only in the restricted vault). Bronze therefore never holds those values. The
    value-free findings travel in the envelope so gate G10 can still raise over-collection alerts.
    """
    if category not in PERSONAL_CATEGORIES:
        # Not scrubbed (no free text about people), but still tagged with its data subjects for erasure.
        return payload, text, [], sorted(set(_SUBJECT_ID.findall(text)))
    findings: list[dict[str, Any]] = []
    path_owner = (_SUBJECT_ID.search(rel) or _SUBJECT_ID.search(text) or [None])[0] or "adhoc"
    if payload is not None:
        payload = _scrub_json(payload, path_owner, findings)
        subjects = sorted(set(_SUBJECT_ID.findall(json.dumps(payload))))
    else:
        masked, found = scrub(text, path_owner)
        findings = [{**f, "owner": path_owner} for f in found]
        text = masked or ""
        subjects = sorted(set(_SUBJECT_ID.findall(text)) | ({path_owner} if path_owner != "adhoc" else set()))
    return payload, text, findings, subjects


def ingest_all(run_id: str) -> dict:
    con = _ledger()
    stats: dict[str, Any] = {"ingested": 0, "unchanged": 0, "dead_letter": 0, "by_category": {}}
    for path in sorted(SOURCES.rglob("*")):
        if not path.is_file():
            continue
        rel = path.relative_to(SOURCES).as_posix()
        category, system, schema_hint = _classify(rel)
        try:
            raw = fetch_with_retry(path, rel)
        except TransientConnectorError as e:
            log(STAGE, "connector_failed_permanently", "ERROR", source=rel, error=str(e))
            write_json(
                DEADLETTER / "ingestion" / (path.name + ".json"), {"source_uri": rel, "error": str(e), "at": now_iso()}
            )
            stats["dead_letter"] += 1
            continue
        h = sha256_bytes(raw)
        row = con.execute("select bronze_path from ledger where content_hash=?", (h,)).fetchone()
        if row:
            stats["unchanged"] += 1
            log(STAGE, "skip_unchanged_idempotent", source=rel, content_hash=h[:12])
            continue
        text = raw.decode("utf-8", errors="replace")
        payload, parse_error = None, None
        if path.suffix == ".json":
            try:
                payload = json.loads(text)
            except json.JSONDecodeError as e:
                parse_error = f"JSONDecodeError: {e}"
        if parse_error:
            write_json(
                DEADLETTER / "ingestion" / (path.name + ".json"),
                {"source_uri": rel, "source_system": system, "error": parse_error, "content_hash": h, "at": now_iso()},
            )
            log(STAGE, "dead_lettered_unparseable", "ERROR", source=rel, error=parse_error[:80])
            stats["dead_letter"] += 1
            continue
        payload, text, redactions, subjects = minimise_before_landing(category, rel, payload, text)
        if redactions:
            log(
                STAGE,
                "pii_minimised_before_landing",
                source=rel,
                entities=len(redactions),
                dropped=sum(r["action"] == "dropped_irreversibly" for r in redactions),
            )
        envelope = {
            "bronze_id": f"BRZ-{h[:12]}",
            "category": category,
            "source_system": system,
            "source_uri": rel,
            "schema_hint": schema_hint,
            "content_hash": h,
            "bytes": len(raw),
            "ingested_at": now_iso(),
            "run_id": run_id,
            "subjects": subjects,
            "pre_landing_redactions": redactions,
            "payload_json": payload,
            "payload_text": None if payload is not None else text,
        }
        bpath = BRONZE / category / f"{path.stem}__{h[:8]}.json"
        write_json(bpath, envelope)
        con.execute("insert into ledger values (?,?,?,?,?)", (h, rel, str(bpath.relative_to(LAKE)), run_id, now_iso()))
        stats["ingested"] += 1
        stats["by_category"][category] = stats["by_category"].get(category, 0) + 1
        log(STAGE, "landed_bronze", source=rel, category=category, content_hash=h[:12])
    con.commit()
    con.close()
    log(
        STAGE,
        "ingestion_complete",
        ingested=stats["ingested"],
        unchanged=stats["unchanged"],
        dead_letter=stats["dead_letter"],
    )
    return stats


def load_bronze(category: str | None = None) -> list[dict]:
    out = []
    base = BRONZE / category if category else BRONZE
    for p in sorted(base.rglob("*.json")):
        out.append(json.loads(p.read_text()))
    return out
