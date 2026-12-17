"""Page 5: drift monitoring, the readiness backtest, leakage blocking and fairness."""

import pandas as pd
import streamlit as st
from common import OUT, colour_status, need_run, read

st.title("Drift and fairness")
need_run()

drift = read("monitoring/drift_report.json")
st.subheader("Feature drift (PSI)")
psi = pd.DataFrame(drift["feature_psi"]).T.reset_index(names="feature")
st.dataframe(psi.style.map(colour_status, subset=["status"]), hide_index=True, width="stretch")

st.subheader("Retraining and review triggers")
st.dataframe(pd.DataFrame(drift["triggers"]), hide_index=True, width="stretch")

c1, c2 = st.columns(2)
with c1:
    st.markdown("**JD concept drift**")
    st.json(drift.get("jd_concept_drift", {}))
    st.markdown("**Label rate**")
    st.json(drift.get("label_rate", {}))
with c2:
    st.markdown("**Schedule slippage per plan**")
    st.dataframe(pd.DataFrame(drift.get("schedule_slippage", {})).T, width="stretch")
    st.metric("Unmapped 'unsaid' items", drift.get("unmapped_unsaid_items", 0))

st.divider()
bt = read("features/readiness_backtest.json")
st.subheader("Readiness backtest: leakage and fairness")
st.caption(f"{bt['split']}  |  train {bt['n_train']}, test {bt['n_test']}")
c = st.columns(3)
c[0].metric("Leaky model AUC (blocked)", bt["leaky"]["auc_if_allowed"])
c[1].metric("Naive model AUC", bt["naive"]["auc"])
c[2].metric("Fair model AUC", bt["fair"]["auc"])
st.error(f"Leakage guard: {bt['leaky']['error']}", icon=":material/block:")
parity = pd.DataFrame(
    {
        "naive": [bt["naive"]["parity_leave"], bt["naive"]["parity_shift"]],
        "fair": [bt["fair"]["parity_leave"], bt["fair"]["parity_shift"]],
    },
    index=["parity: on leave", "parity: shift workers"],
)
st.markdown("**Selection-rate parity (1.0 = equal)**")
st.bar_chart(parity, stack=False)
st.caption(f"Mitigation: {bt['fair'].get('mitigation', '-')}")

png = OUT / "figures" / "fairness_leakage.png"
if png.exists():
    with st.expander("Report figure"):
        st.image(str(png))
