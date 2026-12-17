"""Shared helpers for the Streamlit demo app on top of Vishal's `ldp` prototype.

The app never re-implements pipeline logic and never edits prototype/. It copies
prototype/ into a workspace (runtime/app/prototype by default) and runs the same
`ldp` CLI there, so a demo never touches the committed outputs.
"""

from __future__ import annotations

import json
import os
import shutil
import sqlite3
import subprocess
import sys
from pathlib import Path
from typing import Any

import pandas as pd
import streamlit as st

REPO = Path(__file__).resolve().parents[1]
PROTOTYPE = REPO / "prototype"
APP_DIR = Path(os.environ.get("CC_APP_DIR", REPO / "runtime" / "app"))
WS = APP_DIR / "prototype"  # the workspace copy the CLI runs in
OUT = WS / "outputs"
LAKE = WS / "lakehouse"

CASES = {
    "EMP1001": "Case 1: new-hire onboarding",
    "EMP1002": "Case 2: internal promotion",
    "EMP1003": "Case 3: work-stack / PoC shift",
    "EMP1004": "Case 4: malformed record",
}
PLANNED = ["EMP1001", "EMP1002", "EMP1003"]
EVENT_TYPES = [
    "approved_leave",
    "release_crunch",
    "client_travel",
    "shift_change",
    "quarter_close",
    "audit",
    "capacity_increase",
]
ROLES = [
    "employee",
    "reporting_manager",
    "ld_partner",
    "sme_assessor",
    "promotion_committee",
    "data_steward",
]
_SKIP = shutil.ignore_patterns(
    "lakehouse",
    "logs",
    ".venv",
    "__pycache__",
    "*.egg-info",
    ".pytest_cache",
    ".ruff_cache",
    ".mypy_cache",
)


def style() -> None:
    st.markdown(
        "<style>.block-container{padding-top:2rem} "
        "[data-testid=stMetricValue]{font-size:1.6rem}</style>",
        unsafe_allow_html=True,
    )


def reset_workspace() -> None:
    """Fresh copy of prototype/ (code, config, data, committed outputs; no lakehouse)."""
    if WS.exists():
        shutil.rmtree(WS)
    WS.parent.mkdir(parents=True, exist_ok=True)
    shutil.copytree(PROTOTYPE, WS, ignore=_SKIP)


def ensure_workspace() -> None:
    if not WS.exists():
        reset_workspace()


def ldp(*args: str) -> subprocess.CompletedProcess[str]:
    """Run `python -m ldp <args>` inside the workspace copy."""
    ensure_workspace()
    env = {k: v for k, v in os.environ.items() if k not in ("LDP_LAKE", "LDP_OUT")}
    env["PYTHONPATH"] = str(WS / "src")
    env["PYTHONIOENCODING"] = "utf-8"
    return subprocess.run(
        [sys.executable, "-m", "ldp", *args],
        cwd=WS,
        env=env,
        capture_output=True,
        text=True,
        timeout=600,
    )


def has_run() -> bool:
    return (LAKE / "operational_oltp.sqlite").exists() and bool(dag_results())


def need_run() -> None:
    """Stop the page with a hint until the pipeline has run in the workspace."""
    if has_run():
        return
    st.info("Nothing to show yet. Start on **1. Run the pipeline** and press *Run pipeline*.")
    st.page_link("views/run.py", label="Go to Run the pipeline", icon=":material/play_arrow:")
    st.stop()


def read(rel: str) -> Any:
    path = OUT / rel
    return json.loads(path.read_text()) if path.exists() else None


def dag_results() -> list[tuple[str, dict]]:
    files = sorted((OUT / "logs").glob("dag_result_*.json"), key=lambda p: p.stat().st_mtime)
    return [(p.stem.removeprefix("dag_result_"), json.loads(p.read_text())) for p in files]


def jsonl(path: Path) -> list[dict]:
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def query(sql: str, params: tuple = ()) -> pd.DataFrame:
    con = sqlite3.connect(LAKE / "operational_oltp.sqlite")
    try:
        return pd.read_sql_query(sql, con, params=params)
    finally:
        con.close()


def plan_id(employee: str) -> str:
    return f"PLAN-{employee}"


def history(employee: str) -> pd.DataFrame:
    return query(
        "select version, parent_version, trigger, content_hash, created_at from plan_versions "
        "where plan_id = ? order by version",
        (plan_id(employee),),
    )


def plan(employee: str, version: int) -> dict:
    df = query(
        "select payload_json from plan_versions where plan_id = ? and version = ?",
        (plan_id(employee), version),
    )
    return json.loads(df.iloc[0, 0])


def label(employee: str) -> str:
    return f"{employee}  {CASES.get(employee, '')}".strip()


def colour_status(value: Any) -> str:
    colours = {
        "PASS": "#dcfce7",
        "SUCCESS": "#dcfce7",
        "OK": "#dcfce7",
        "SOFT": "#fef9c3",
        "WARN": "#fef9c3",
        "PARTIAL": "#fef9c3",
        "HARD": "#fee2e2",
        "FAILED": "#fee2e2",
        "QUARANTINED": "#fee2e2",
    }
    for key, colour in colours.items():
        if isinstance(value, str) and value.startswith(key):
            return f"background-color: {colour}"
    return ""


def show_cli(result: subprocess.CompletedProcess[str], title: str = "CLI output") -> None:
    with st.expander(title, expanded=result.returncode != 0):
        st.code((result.stdout + result.stderr).strip() or "(no output)", language="text")
