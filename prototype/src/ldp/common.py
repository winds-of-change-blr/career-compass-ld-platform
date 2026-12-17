"""Shared utilities: paths, config, structured audit logging, hashing, run context."""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import logging
import os
import re
import time
import uuid
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parents[2]
CONFIG = ROOT / "config"
SOURCES = ROOT / "data" / "sources"
# Overridable so governance operations (e.g. the erasure worked example) can run against a sandbox copy.
LAKE = Path(os.environ.get("LDP_LAKE", ROOT / "lakehouse"))
BRONZE, SILVER, QUARANTINE, DEADLETTER = LAKE / "bronze", LAKE / "silver", LAKE / "quarantine", LAKE / "dead_letter"
VECTOR_DIR = LAKE / "vector_store"
WAREHOUSE_DB = LAKE / "warehouse_olap.duckdb"
OLTP_DB = LAKE / "operational_oltp.sqlite"
VAULT = LAKE / "restricted_pii_vault"
OUT = Path(os.environ.get("LDP_OUT", ROOT / "outputs"))
LOGS = OUT / "logs"


def load_yaml(name: str) -> dict:
    return yaml.safe_load((CONFIG / name).read_text())


CFG = load_yaml("pipeline.yaml")
RUN_DATE = dt.date.fromisoformat(CFG["run_date"])


def sha256_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def sha256_obj(o) -> str:
    return sha256_bytes(json.dumps(o, sort_keys=True, default=str).encode())


def sha256_file(p: Path) -> str:
    return sha256_bytes(Path(p).read_bytes())


def now_iso() -> str:
    return dt.datetime.now(dt.timezone(dt.timedelta(hours=5, minutes=30))).isoformat(timespec="seconds")


_console = logging.getLogger("ldp")
_LEVELS = {"INFO": logging.INFO, "WARN": logging.WARNING, "ERROR": logging.ERROR}


def configure_console(level: int = logging.INFO) -> None:
    """Human-readable console stream. The JSONL audit file is always written, independent of this."""
    if not _console.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(logging.Formatter("%(levelname).1s %(message)s"))
        _console.addHandler(handler)
    _console.setLevel(level)
    _console.propagate = False


_EMPLOYEE_ID = re.compile(r"EMP\d{4}")


def _pseudonymise_ids(text: str) -> str:
    """The persisted audit trail carries keyed pseudonyms, never raw employee IDs (console output is ephemeral)."""
    from .stage2_quality.pii import pseudonymous_id  # local import: pii depends on common

    return _EMPLOYEE_ID.sub(lambda m: pseudonymous_id(m.group(0)), text)


class AuditLog:
    """Append-only structured JSONL audit trail, one record per stage event.

    Callers must never pass raw PII; gate findings carry types and tokens only.
    """

    _current: AuditLog | None = None

    def __init__(self, run_id: str) -> None:
        LOGS.mkdir(parents=True, exist_ok=True)
        self.run_id = run_id
        self.path = LOGS / f"run_{run_id}.jsonl"

    @classmethod
    def current(cls) -> AuditLog:
        if cls._current is None:
            cls._current = cls("adhoc-" + uuid.uuid4().hex[:6])
        return cls._current

    @classmethod
    def start(cls, run_id: str) -> AuditLog:
        cls._current = cls(run_id)
        return cls._current

    def write(self, stage: str, event: str, level: str = "INFO", **fields: Any) -> dict[str, Any]:
        record = {"ts": now_iso(), "run_id": self.run_id, "stage": stage, "event": event, "level": level, **fields}
        line = _pseudonymise_ids(json.dumps(record, default=str))
        with open(self.path, "a", encoding="utf-8") as fh:
            fh.write(line + "\n")
        scalars = " ".join(f"{k}={v}" for k, v in fields.items() if k != "detail" and not isinstance(v, (list, dict)))
        _console.log(_LEVELS.get(level, logging.INFO), "%-13s %-30s %s", stage, event, scalars[:150])
        return record


def log(stage: str, event: str, level: str = "INFO", **fields: Any) -> dict[str, Any]:
    """Write one structured audit event for the active run."""
    return AuditLog.current().write(stage, event, level, **fields)


def write_json(path: Path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=2, default=str, ensure_ascii=False))
    return path


def read_json(path: Path):
    return json.loads(Path(path).read_text())


class Timer:
    def __enter__(self):
        self.t0 = time.perf_counter()
        return self

    def __exit__(self, *a):
        self.ms = round((time.perf_counter() - self.t0) * 1000, 2)
