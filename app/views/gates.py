"""Page 2: the quality-gate matrix, quarantine tickets and fallback plans."""

import json

import pandas as pd
import streamlit as st
from common import LAKE, OUT, colour_status, need_run, read

st.title("Quality gates")
need_run()

report = read("quality/quality_report.json")
c1, c2, c3 = st.columns(3)
c1.metric("Records checked", report["records"])
c2.metric("Passed", report["passed"])
c3.metric("Quarantined", report["quarantined"])

st.subheader("Gate matrix")
st.caption("PASS, SOFT (warn and continue) or HARD (quarantine). One column per employee record.")
matrix = pd.DataFrame(report["gate_matrix"]).sort_index().fillna("-")
status = pd.DataFrame([report["status"]], index=["RESULT"])
st.dataframe(
    pd.concat([matrix, status]).style.map(colour_status),
    width="stretch",
    height=36 * (len(matrix) + 2),
)

st.subheader("Quarantine tickets")
for t in report["tickets"]:
    with st.expander(f"{t['ticket_id']}  to {t['assigned_to']}  (SLA {t['sla_hours']} h)"):
        st.dataframe(pd.DataFrame(t["failed_gates"]), hide_index=True, width="stretch")
        st.write("Fallback:", t["fallback"])

fallback = sorted((OUT / "plans" / "fallback").glob("*.json"))
if fallback:
    st.subheader("Provisional fallback plans")
    st.dataframe(
        pd.DataFrame([json.loads(p.read_text()) for p in fallback]),
        hide_index=True,
        width="stretch",
    )

dead = sorted((LAKE / "dead_letter").rglob("*.json"))
if dead:
    st.subheader("Dead-lettered inputs")
    for p in dead:
        with st.expander(str(p.relative_to(LAKE))):
            st.json(json.loads(p.read_text()))
