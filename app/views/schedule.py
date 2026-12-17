"""Page 4: emit a schedule-change event, see the re-plan and diff, and roll back."""

import json
from datetime import date, timedelta

import pandas as pd
import streamlit as st
from common import EVENT_TYPES, OUT, PLANNED, history, label, ldp, need_run, read, show_cli

st.title("Schedule change")
need_run()
st.write(
    "Emit a schedule event the way HRMS or a calendar would (`ldp event`). The listener re-plans "
    "only what's affected, keeps completed modules frozen and prerequisites in order, and writes "
    "a new plan version with a timeline diff."
)

with st.form("event"):
    c = st.columns(5)
    employee = c[0].selectbox("Employee", PLANNED, format_func=label)
    event_type = c[1].selectbox("Event", EVENT_TYPES)
    start = c[2].date_input("Start", date(2027, 1, 18))
    end = c[3].date_input("End", date(2027, 1, 18) + timedelta(days=4))
    hours = c[4].number_input("Learning hours/week in window", 0.0, 40.0, 0.0, 0.5)
    sent = st.form_submit_button("Emit event", type="primary")

if sent:
    r = ldp(
        "event", employee, event_type, start.isoformat(), end.isoformat(), "--hours", str(hours)
    )
    st.session_state["event_result"] = (employee, r)

if "event_result" in st.session_state:
    employee_done, r = st.session_state["event_result"]
    if r.returncode == 0:
        st.success(next((ln for ln in r.stdout.splitlines() if " -> v" in ln), "Plan updated"))
    else:
        st.error("The event was rejected (see the output below).")
    show_cli(r, "Listener output")
    emitted = next((ln for ln in r.stdout.splitlines() if ln.startswith("Emitting ")), None)
    if emitted:
        event_id = json.loads(emitted.removeprefix("Emitting "))["event_id"]
        png = OUT / "figures" / f"gantt_{employee_done}_{event_id}.png"
        if png.exists():
            st.image(str(png), caption="Before and after")

st.divider()
st.subheader("Timeline diffs")
diffs = sorted((OUT / "diffs").glob("*.json"), key=lambda p: p.stat().st_mtime, reverse=True)
if diffs:
    pick = st.selectbox("Diff", [p.stem for p in diffs])
    d = read(f"diffs/{pick}.json")
    c = st.columns(4)
    c[0].metric("Event", d["event"].get("event_type", "-"))
    c[1].metric(
        "Completion",
        d.get("new_completion", "-"),
        delta=f"was {d.get('old_completion')}",
        delta_color="off",
    )
    c[2].metric("Deadline risk after", "yes" if d.get("deadline_risk_after") else "no")
    c[3].metric("Latency (ms)", d.get("latency_ms", "-"))
    st.dataframe(pd.DataFrame(d["modules"]), hide_index=True, width="stretch")
    if d.get("escalation"):
        with st.expander("Escalation (human decision)"):
            st.json(d["escalation"])
    emp = d["event"].get("employee_id")
    png = OUT / "figures" / f"gantt_{emp}_{d['event'].get('event_id')}.png"
    if png.exists():
        st.image(str(png))

st.divider()
st.subheader("Version history and rollback")
emp = st.selectbox("Plan", PLANNED, format_func=label, key="hist_emp")
hist = history(emp)
st.dataframe(hist, hide_index=True, width="stretch")
c1, c2 = st.columns([1, 3])
to = c1.selectbox("Roll back to", hist["version"].tolist(), format_func=lambda v: f"v{v}")
if c2.button(
    "Roll back (`ldp rollback`)", help="Adds a new version with the old content; history is kept"
):
    r = ldp("rollback", emp, "--to", str(to))
    if r.returncode == 0:
        st.rerun()
    show_cli(r, "Rollback output")
