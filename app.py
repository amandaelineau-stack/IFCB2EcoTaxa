"""IFCB -> EcoTaxa pipeline in the browser. Menu on the left, in four groups: Status (where projects stand), Process
(steps 1 to 5 and the comparison of EcoTaxa tables), EcoTaxa API and BODC.

Start it with start_ifcb_app.bat (Windows) or:  python -m streamlit run app.py
Everything runs on this computer; no data leaves it.
"""
import sys
from pathlib import Path

import streamlit as st
from PIL import Image

REPO = Path(__file__).resolve().parent
sys.path[:0] = [str(REPO / "ifcb2ecotaxa"), str(REPO / "scripts")]  # shared code, command-line scripts

import common
import backup_annotations
import propagate_annotations

st.set_page_config(page_title="IFCB2EcoTaxa", page_icon=Image.open(REPO / "data" / "ifcb_app.ico"), layout="wide")
# Tabs drawn as tabs (Amanda, 2026-12-09: Streamlit's plain underlined labels were hard to see)
st.html("""<style>
[data-testid="stTab"] {padding: .45rem 1.1rem; margin-right: .3rem; border: 1px solid #d5d9e0;
  border-bottom: none; border-radius: .55rem .55rem 0 0; background: #f3f5f8;}
[data-testid="stTab"] p {font-size: 1rem;}
[data-testid="stTab"][aria-selected="true"] {background: #ffffff; border-color: #9aa5b5;}
[data-testid="stTab"][aria-selected="true"] p {font-weight: 600;}
[data-testid="stTab"] .react-aria-SelectionIndicator {display: none;}
/* progress panels of the background jobs refresh every 5 s: greyed out during each refresh (long on a network drive)
   they looked inactive, Stop button included (Amanda, 2026-12-14) */
[class*="st-key-job_panel_"] [data-stale="true"] {opacity: 1 !important; transition: none !important;}
/* Running indicator (top right): a turning ring instead of Streamlit's little sportsman (Amanda, 2026-12-14) */
[data-testid="stStatusWidgetRunningManIcon"], [data-testid="stStatusWidgetNewYearsIcon"] {display: none;}
[data-testid="stStatusWidgetRunningIcon"]::before {content: ""; display: block; width: 1.1rem; height: 1.1rem;
  border: 2px solid #d5d9e0; border-top-color: #be5a1e; border-radius: 50%; animation: ifcb-spin .8s linear infinite;}
@keyframes ifcb-spin {to {transform: rotate(360deg);}}
</style>""")

# A widget's value is forgotten when its page is left: kept here, as this file runs before every page.
for key in ("project", "parent", "mode", "serial", "cruise_id", "cruise_name", "meta_file", "meta_project"):
    if key in st.session_state:
        st.session_state[key] = st.session_state[key]

# The icon of each step tells where it stands for the project chosen (✅ done, ⚠️ to look at, ☐ to do, ⏳ running).
folder = common.chosen_project()
states = common.states(folder) if folder else {}
if st.session_state.pop("rescanned", False) and 1 in states:
    st.toast(f"Project read again · {states[1][1]}", icon="🔄")
# a preview or a copy of annotations running on this computer (page or propagate_annotations.py)
run = propagate_annotations.running()
propagating = bool(run and common.pid_alive(run["pid"]))
steps = [st.Page(REPO / common.STEP_PAGES[n], title=title, default=n == 1,
                 icon=common.ICONS[states[n][0]] if n in states else None)
         for n, title in common.STEP_TITLES.items()]
st.navigation({
    "Status": [st.Page(REPO / "app_pages" / "status.py", title="Current status", icon="📋")],
    "Process pipeline": steps,
    "EcoTaxa API": [st.Page(REPO / "app_pages" / "annotation_propagation.py", title="Annotation propagation",
                            icon=common.ICONS["running"] if propagating else "🔁"),
                    st.Page(REPO / "app_pages" / "annotation_backup.py", title="Annotation backup",
                            icon=common.ICONS["running"] if backup_annotations.running() else "💾"),
                    st.Page(REPO / "app_pages" / "ecotaxa_api.py", title="EcoTaxa statistics", icon="🌐")],
}).run()
