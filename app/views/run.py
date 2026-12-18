"""Page 1: run the full DAG and show what each task did."""

import pandas as pd
import streamlit as st
from common import (
    OUT,
    colour_status,
    dag_results,
    has_run,
    ldp,
    read,
    reset_workspace,
    show_cli,
)

st.title("Run the pipeline")
st.write(
    "One click runs full DAG (`ldp run`) on a fresh lakehouse: ingestion, quality gates, "
    "Silver, the OLAP / vector / OLTP stores, the feature store, the readiness backtest, plans, "
    "the schedule-event listener, RBAC views, drift, metrics and the DPDP erasure example."
)

c1, c2, _ = st.columns([1, 1, 3])
if c1.button("Run pipeline", type="primary", icon=":material/play_arrow:"):
    with st.spinner("Running the DAG..."):
        result = ldp("run")
    st.session_state["last_run"] = result
if c2.button("Reset workspace", icon=":material/restart_alt:"):
    reset_workspace()
    st.session_state.pop("last_run", None)
    st.rerun()

if "last_run" in st.session_state:
    show_cli(st.session_state["last_run"], "Console output of the last run")

if not has_run():
    st.info("No run in this workspace yet.")
    st.stop()

run_id, dag = dag_results()[-1]
st.subheader(f"DAG result: {dag['status']}")
st.caption(f"Run {run_id}")
rows = [
    {"task": t, "status": s, "time (ms)": dag.get("timings_ms", {}).get(t)}
    for t, s in dag["tasks"].items()
]
st.dataframe(
    pd.DataFrame(rows).style.map(colour_status, subset=["status"]),
    hide_index=True,
    width="stretch",
)

metrics = read("metrics/metrics.json")
if metrics:
    st.subheader("Headline metrics")
    for col, (group, values) in zip(st.columns(3), metrics.items(), strict=False):
        col.markdown(f"**{group.replace('_', ' ').title()}**")
        col.dataframe(
            pd.DataFrame(
                {"metric": list(values), "value": [str(v) for v in values.values()]}
            ),
            hide_index=True,
            width="stretch",
        )

dag_png = OUT / "figures" / "dag.png"
if dag_png.exists():
    with st.expander("DAG diagram"):
        st.image(str(dag_png))
