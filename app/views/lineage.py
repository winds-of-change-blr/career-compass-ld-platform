"""Page 6: run lineage, dataset versions, the audit trail and DPDP erasure."""

import json

import pandas as pd
import streamlit as st
from common import CASES, OUT, dag_results, jsonl, label, ldp, need_run, show_cli

st.title("Lineage and privacy")
need_run()

st.subheader("Run registry")
reg = jsonl(OUT / "versions" / "run_registry.jsonl")
if reg:
    st.dataframe(
        pd.DataFrame(
            [
                {
                    "run_id": r["run_id"],
                    "run_date": r.get("run_date"),
                    "finished_at": r.get("finished_at"),
                    **{f"data.{k}": v for k, v in r.get("dataset", {}).items()},
                    **r.get("versions", {}),
                }
                for r in reg
            ]
        ),
        hide_index=True,
        width="stretch",
    )
manifests = sorted((OUT / "versions").glob("run_manifest_*.json"))
if manifests:
    with st.expander(f"Latest run manifest ({manifests[-1].name})"):
        st.json(json.loads(manifests[-1].read_text()))

st.subheader("Audit trail")
run_id = dag_results()[-1][0]
rows = jsonl(OUT / "logs" / f"run_{run_id}.jsonl")
if rows:
    df = pd.DataFrame(rows)
    c1, c2 = st.columns(2)
    stages = c1.multiselect("Stage", sorted(df["stage"].dropna().unique()))
    levels = c2.multiselect("Level", sorted(df["level"].dropna().unique()))
    if stages:
        df = df[df["stage"].isin(stages)]
    if levels:
        df = df[df["level"].isin(levels)]
    st.caption(f"Run {run_id}: {len(df)} of {len(rows)} entries. Employee IDs are pseudonymised.")
    st.dataframe(df, hide_index=True, width="stretch", height=360)

st.divider()
st.subheader("DPDP erasure")
st.write(
    "Erase one data principal by pseudonymous ID across every layer, then verify with a scan "
    "(`ldp erase`). Dry run lists where the person appears; sandbox erases in a throwaway copy."
)
c1, c2, c3 = st.columns([2, 1, 1])
emp = c1.selectbox("Employee", list(CASES), format_func=label)
mode = None
if c2.button("Dry run"):
    mode = "--dry-run"
if c3.button("Erase in sandbox", type="primary"):
    mode = "--sandbox"
if mode:
    r = ldp("erase", emp, mode)
    try:
        st.json(json.loads(r.stdout[r.stdout.index("{") :]))
    except ValueError:
        show_cli(r)
