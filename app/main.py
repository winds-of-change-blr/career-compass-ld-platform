"""Career Compass AI demo app on top of Vishal's `ldp` prototype.

Run it with `just app`. The sidebar walks through the story in order: run the
pipeline, see the quality gates, open a plan, change someone's schedule, check
drift and fairness, and trace the run's lineage.
"""

import sys
from pathlib import Path

import streamlit as st

APP = Path(__file__).resolve().parent
if str(APP) not in sys.path:
    sys.path.insert(0, str(APP))

from common import WS, has_run, style  # noqa: E402

st.set_page_config(page_title="Career Compass AI", page_icon=":compass:", layout="wide")
style()

pages = [
    st.Page(
        "views/run.py", title="1. Run the pipeline", icon=":material/play_arrow:", default=True
    ),
    st.Page("views/gates.py", title="2. Quality gates", icon=":material/verified_user:"),
    st.Page("views/plans.py", title="3. Learning plans", icon=":material/person:"),
    st.Page("views/schedule.py", title="4. Schedule change", icon=":material/event_busy:"),
    st.Page("views/monitor.py", title="5. Drift and fairness", icon=":material/monitoring:"),
    st.Page("views/lineage.py", title="6. Lineage and privacy", icon=":material/account_tree:"),
]
nav = st.navigation(pages)

with st.sidebar:
    st.markdown("### :compass: Career Compass AI")
    st.caption("Governed data and feature pipeline for L&D plans. Synthetic data only.")

nav.run()

with st.sidebar:
    st.divider()
    if has_run():
        st.success("Workspace ready", icon=":material/check_circle:")
    else:
        st.warning("Run the pipeline first", icon=":material/info:")
    st.caption(f"Workspace: {WS.relative_to(WS.parents[2]) if len(WS.parents) > 2 else WS}")
