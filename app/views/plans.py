"""Page 3: a learner's plan, its evaluation criteria, features and role-based views."""

import json

import pandas as pd
import streamlit as st
from common import CASES, PLANNED, ROLES, history, label, ldp, need_run, plan, read

st.title("Learning plans")
need_run()

employee = st.selectbox("Employee", list(CASES), format_func=label)
if employee not in PLANNED:
    q = read("quality/quality_report.json")
    st.error(
        f"{label(employee)} failed hard quality gates, so no plan is generated. "
        "See **2. Quality gates** for the ticket and the provisional fallback."
    )
    st.dataframe(
        pd.DataFrame(
            {
                "gate": list(q["gate_matrix"][employee]),
                "result": list(q["gate_matrix"][employee].values()),
            }
        ),
        hide_index=True,
    )
    st.stop()

hist = history(employee)
versions = hist["version"].tolist()
version = (
    st.select_slider("Version", versions, value=versions[-1], format_func=lambda v: f"v{v}")
    if len(versions) > 1
    else versions[0]
)
p = plan(employee, version)

st.subheader(f"{p.get('display_name', '')}, {p.get('role', '')}")
c = st.columns(5)
c[0].metric("Track", p.get("track", "-"))
c[1].metric("Status", p.get("status", "-").replace("_", " ").lower())
c[2].metric("Deadline", p.get("deadline", "-"))
c[3].metric("Projected completion", p.get("projected_completion", "-"))
c[4].metric("Deadline risk", "yes" if p.get("deadline_risk") else "no")

tab_plan, tab_gaps, tab_eval, tab_feat, tab_rbac = st.tabs(
    ["Plan", "Skill gaps", "Evaluation criteria", "Features", "Role-based view"]
)

with tab_plan:
    items = pd.DataFrame(
        [
            {
                "seq": i["seq"],
                "module": i["module_id"],
                "title": i["title"],
                "hours": i["hours"],
                "start": i.get("start_date"),
                "end": i.get("end_date"),
                "checkpoint": i.get("checkpoint_date"),
                "prerequisites": ", ".join(i.get("prerequisites", [])),
                "status": i.get("status"),
                "reviewer": i["evaluation"].get("reviewer"),
            }
            for i in p["items"]
        ]
    )
    st.dataframe(items, hide_index=True, width="stretch")
    if p.get("backlog"):
        st.caption("Backlog: " + ", ".join(f"{b['module_id']} {b['title']}" for b in p["backlog"]))
    st.markdown(f"**Final checkpoint:** {p.get('final_checkpoint', '-')}")
    with st.expander("Why each module is in the plan"):
        for i in p["items"]:
            st.markdown(f"**{i['seq']}. {i['title']}**")
            for r in i.get("rationale", []):
                st.markdown(f"- {r}")

with tab_gaps:
    st.dataframe(pd.DataFrame(p.get("gap_analysis", [])), hide_index=True, width="stretch")

with tab_eval:
    for i in p["items"]:
        ev = i["evaluation"]
        with st.expander(f"{i['seq']}. {i['title']}  (pass at {ev.get('pass_threshold_pct')}%)"):
            st.json(ev)

with tab_feat:
    st.caption("Features the plan used, as stored with the plan version")
    st.json(p.get("features_used", {}))
    if st.button("Fetch the live online feature vector (`ldp features`)"):
        r = ldp("features", employee)
        try:
            st.json(json.loads(r.stdout))
        except json.JSONDecodeError:
            st.code(r.stdout + r.stderr)

with tab_rbac:
    views = read("governance/rbac_views_case2.json") or {}
    st.caption("Field-level RBAC on the Case 2 promotion bundle (`ldp view-as`).")
    role = st.radio("View as", ROLES, horizontal=True)
    v = views.get(role, {})
    cols = st.columns(3)
    for col, key in zip(cols, ["visible", "masked", "denied"], strict=True):
        col.markdown(f"**{key.title()}** ({len(v.get(key, []))})")
        col.write("\n".join(f"- `{f}`" for f in v.get(key, [])) or "none")
    if v.get("view") or v.get("data"):
        st.json(v.get("view") or v.get("data"))
