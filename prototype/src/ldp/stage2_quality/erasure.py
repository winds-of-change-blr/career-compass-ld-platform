"""DPDP data-principal erasure (s.12) by pseudonymous ID across every storage layer.

Every layer is keyed by either the raw employee ID (Bronze envelopes, via ``subjects``) or the keyed pseudonym
``P-...`` (everything downstream). Erasure therefore needs only the employee ID, from which the pseudonym is derived.

Order of operations
1. Bronze: delete single-subject envelopes; redact multi-subject envelopes (e.g. the HRMS master) and re-hash.
2. Ingestion ledger: forget the content hashes so the deleted source is not silently skipped on re-ingest.
3. Silver tables + dossiers, quarantine, restricted vault.
4. OLAP warehouse (all ``silver_*`` tables + offline features), OLTP (plans, versions, items, diffs, online features,
   event inbox, notifications). The access-audit trail is kept, as it is needed to prove compliance, and it holds
   the pseudonym only.
5. Generated outputs (plans, diffs, Gantt charts).
6. Verification scan: no file or table may still contain the employee ID or pseudonym. An erasure certificate is
   written with per-layer counts and the scan result.
"""

from __future__ import annotations

import json
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

import duckdb

from ..common import (
    BRONZE,
    LAKE,
    OLTP_DB,
    OUT,
    QUARANTINE,
    SILVER,
    VAULT,
    WAREHOUSE_DB,
    log,
    now_iso,
    sha256_obj,
    write_json,
)
from .pii import pseudonymous_id

STAGE = "2-erasure"
OLTP_TABLES = (
    "plans",
    "plan_versions",
    "plan_items",
    "timeline_diffs",
    "online_features",
    "event_inbox",
    "notification_outbox",
)


def _remove_subject(node: Any, employee_id: str) -> Any:
    if isinstance(node, list):
        return [
            _remove_subject(v, employee_id)
            for v in node
            if not (isinstance(v, dict) and v.get("employee_id") == employee_id)
        ]
    if isinstance(node, dict):
        return {k: _remove_subject(v, employee_id) for k, v in node.items()}
    return node


def _erase_bronze(employee_id: str, counts: dict[str, int]) -> list[str]:
    hashes: list[str] = []
    for path in BRONZE.rglob("*.json"):
        env = json.loads(path.read_text())
        if employee_id not in env.get("subjects", []):
            continue
        hashes.append(env["content_hash"])
        if env["subjects"] == [employee_id]:
            path.unlink()
            counts["bronze_envelopes_deleted"] += 1
            continue
        if env.get("payload_json") is not None:
            env["payload_json"] = _remove_subject(env["payload_json"], employee_id)
        else:  # CSV / JSONL / text: drop the subject's lines
            env["payload_text"] = "\n".join(ln for ln in env["payload_text"].splitlines() if employee_id not in ln)
        env["subjects"] = [s for s in env["subjects"] if s != employee_id]
        env["pre_landing_redactions"] = [
            r for r in env.get("pre_landing_redactions", []) if r.get("owner") != employee_id
        ]
        env["erasure_redacted_at"] = now_iso()
        env["content_hash_after_redaction"] = sha256_obj(env.get("payload_json") or env.get("payload_text"))
        path.write_text(json.dumps(env, indent=2))
        counts["bronze_envelopes_redacted"] += 1
    return hashes


def _erase_silver(employee_id: str, pid: str, counts: dict[str, int]) -> None:
    for path in (SILVER / "tables").glob("*.json"):
        rows = json.loads(path.read_text())
        if isinstance(rows, dict):  # schedule_days_current is keyed by pid
            if pid in rows:
                del rows[pid]
                counts["silver_rows_deleted"] += 1
                path.write_text(json.dumps(rows))
            continue
        kept = [r for r in rows if not (isinstance(r, dict) and r.get("pid") == pid)]
        counts["silver_rows_deleted"] += len(rows) - len(kept)
        path.write_text(json.dumps(kept, indent=2, default=str))
    for path in SILVER.glob("*.json"):  # Silver-level reports keyed by employee
        doc = json.loads(path.read_text())
        path.write_text(json.dumps(_redact(doc, (employee_id, pid)), indent=2, default=str))
    for path in [SILVER / "dossiers" / f"{pid}.json", QUARANTINE / f"{pid}.json", VAULT / f"{pid}.json"]:
        if path.exists():
            path.unlink()
            counts["dossier_quarantine_vault_files_deleted"] += 1


def _count(con: duckdb.DuckDBPyConnection, table: str, pid: str) -> int:
    row = con.execute(f"select count(*) from {table} where pid = ?", [pid]).fetchone()
    return int(row[0]) if row else 0


def _erase_stores(pid: str, counts: dict[str, int]) -> None:
    con = duckdb.connect(str(WAREHOUSE_DB))
    try:
        for (table,) in con.execute("show tables").fetchall():
            cols = [c[0] for c in con.execute(f"describe {table}").fetchall()]
            if "pid" in cols:
                n = _count(con, table, pid)
                con.execute(f"delete from {table} where pid = ?", [pid])
                counts["olap_rows_deleted"] += n
    finally:
        con.close()
    plan_id = None
    con2 = sqlite3.connect(OLTP_DB)
    try:
        row = con2.execute("select plan_id from plans where pid = ?", (pid,)).fetchone()
        plan_id = row[0] if row else None
        for table in OLTP_TABLES:
            cols = [c[1] for c in con2.execute(f"pragma table_info({table})").fetchall()]
            key, val = ("pid", pid) if "pid" in cols else ("plan_id", plan_id)
            counts["oltp_rows_deleted"] += con2.execute(f"delete from {table} where {key} = ?", (val,)).rowcount
        con2.commit()
    finally:
        con2.close()


def _redact(node: Any, ids: tuple[str, ...]) -> Any:
    """Drop dict keys that name the subject and list items that belong to it; keep everything else."""

    def mentions(value: Any) -> bool:
        return isinstance(value, str) and any(i in value for i in ids)

    if isinstance(node, dict):
        return {k: _redact(v, ids) for k, v in node.items() if not mentions(k)}
    if isinstance(node, list):
        return [
            _redact(v, ids)
            for v in node
            if not mentions(v) and not (isinstance(v, dict) and any(mentions(x) for x in v.values()))
        ]
    return node


def _erase_outputs(employee_id: str, pid: str, counts: dict[str, int]) -> None:
    ids = (employee_id, pid)
    for path in OUT.rglob("*"):
        if not path.is_file() or path.parent.name in ("logs", "governance"):
            continue
        if employee_id in path.name or pid in path.name:
            path.unlink()
            counts["output_files_deleted"] += 1
        elif path.suffix == ".json" and any(i in path.read_text() for i in ids):
            path.write_text(json.dumps(_redact(json.loads(path.read_text()), ids), indent=2, default=str))
            counts["output_files_redacted"] += 1
    for path in (LAKE / "dead_letter").rglob("*.json"):
        if any(i in path.read_text() for i in ids):
            path.unlink()
            counts["dead_letter_files_deleted"] += 1


def _forget_ledger(hashes: list[str], counts: dict[str, int]) -> None:
    con = sqlite3.connect(LAKE / "ingestion_ledger.sqlite")
    try:
        for h in hashes:
            counts["ledger_entries_forgotten"] += con.execute(
                "delete from ledger where content_hash = ?", (h,)
            ).rowcount
        con.commit()
    finally:
        con.close()


def _scan(employee_id: str, pid: str) -> list[str]:
    hits = []
    outputs = [
        p for p in OUT.rglob("*") if p.suffix in (".json", ".md") and p.parent.name not in ("logs", "governance")
    ]
    for path in list(LAKE.rglob("*.json")) + outputs:
        text = path.read_text(errors="ignore")
        if employee_id in text or pid in text:
            hits.append(f"{path.parent.name}/{path.name}")
    con = duckdb.connect(str(WAREHOUSE_DB), read_only=True)
    try:
        for (table,) in con.execute("show tables").fetchall():
            cols = [c[0] for c in con.execute(f"describe {table}").fetchall()]
            if "pid" in cols and _count(con, table, pid):
                hits.append(f"olap:{table}")
    finally:
        con.close()
    return hits


def erase(employee_id: str, requested_by: str = "data_principal", dry_run: bool = False) -> dict[str, Any]:
    pid = pseudonymous_id(employee_id)
    if dry_run:
        return {"employee_pid": pid, "would_touch": _scan(employee_id, pid)}
    counts = dict.fromkeys(
        [
            "bronze_envelopes_deleted",
            "bronze_envelopes_redacted",
            "ledger_entries_forgotten",
            "silver_rows_deleted",
            "dossier_quarantine_vault_files_deleted",
            "olap_rows_deleted",
            "oltp_rows_deleted",
            "output_files_deleted",
            "output_files_redacted",
            "dead_letter_files_deleted",
        ],
        0,
    )
    before = len(_scan(employee_id, pid))
    hashes = _erase_bronze(employee_id, counts)
    _forget_ledger(hashes, counts)
    _erase_silver(employee_id, pid, counts)
    _erase_stores(pid, counts)
    _erase_outputs(employee_id, pid, counts)
    residual = _scan(employee_id, pid)
    certificate = {
        "certificate_id": f"ER-{sha256_obj([pid, now_iso()])[:10].upper()}",
        "employee_pid": pid,
        "requested_by": requested_by,
        "legal_basis": "DPDP Act 2023 s.12 (right to erasure)",
        "executed_at": now_iso(),
        "locations_holding_subject_before": before,
        "deleted": counts,
        "verification_scan_residual_locations": residual,
        "verified": not residual,
        "retained": "audit trail (outputs/logs, OLTP access_audit) - pseudonym only, kept to evidence compliance; "
        "source systems (HRMS/ATS) are erased by their owners on the same ticket",
    }
    write_json(OUT / "governance" / f"erasure_certificate_{pid}.json", certificate)
    log(STAGE, "subject_erased", pid=pid, verified=certificate["verified"], deleted=json.dumps(counts))
    return certificate


def erase_in_sandbox(employee_id: str) -> dict[str, Any]:
    """Worked example: erase against a copy of the lakehouse and outputs, keep the certificate, discard the copy."""
    with tempfile.TemporaryDirectory(prefix="ldp-erasure-") as tmp:
        lake, out = Path(tmp) / "lakehouse", Path(tmp) / "outputs"
        shutil.copytree(LAKE, lake)
        shutil.copytree(OUT, out, ignore=shutil.ignore_patterns("logs"))
        env = {
            **os.environ,
            "LDP_LAKE": str(lake),
            "LDP_OUT": str(out),
            "PYTHONPATH": os.pathsep.join(
                filter(None, [str(Path(__file__).resolve().parents[2]), os.environ.get("PYTHONPATH")])
            ),
        }
        subprocess.run(
            [sys.executable, "-m", "ldp", "-q", "erase", employee_id], env=env, check=False, capture_output=True
        )
        cert_path = out / "governance" / f"erasure_certificate_{pseudonymous_id(employee_id)}.json"
        certificate = json.loads(cert_path.read_text())
    certificate["mode"] = "sandbox copy (worked example); production erases in place"
    write_json(OUT / "governance" / f"erasure_worked_example_{certificate['employee_pid']}.json", certificate)
    log(STAGE, "erasure_worked_example", pid=certificate["employee_pid"], verified=certificate["verified"])
    return certificate
