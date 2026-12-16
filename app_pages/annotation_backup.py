"""Annotation backup: a dated copy of the annotation table of EcoTaxa projects in a folder of your choice, now or
every week / every month (Windows scheduled task, runs with the app closed). Code in backup_annotations.py."""
import os
from datetime import datetime

import pandas as pd
import streamlit as st

import backup_annotations as bk
import common
import project
import ecotaxa_api as api
import ui

st.header("Annotation backup")
ui.protocol_link("annotation-backup-additional-module")
st.caption("Saves the annotation table of EcoTaxa projects in a folder, now or every week / month.",
           help="Saves the annotation table of EcoTaxa projects (one project, or the parts of a split project) in a folder "
           "of your choice: for every validated or dubious object, its object_id (bin name + ROI number, e.g. "
           "D20250529T092035_IFCB225_00182: the original id of the import tables), category, status, annotator, date and taxonomic hierarchy. One dated file per project and per "
           "backup; older files are kept. Such a table can be imported again into EcoTaxa (update, classification) "
           "into any project holding the same bins.")
st.caption("A scheduled backup runs even with the app closed, or as soon as the computer is on again.",
           help="A weekly or monthly backup is a Windows scheduled task of this computer: it runs "
        "even when the app is closed. If the computer is off or asleep at that time, Windows runs it as soon as the "
        "computer is on again: the backup is not lost, only late. It also needs, at that time, the folder of the "
        "backups (for Y: or X:, the VPN connected) and a valid EcoTaxa login: when the login has expired, the "
        "result below says so; log in again on the EcoTaxa statistics page.")

token = api.read_token()
if not token:
    st.info("Log in to EcoTaxa first (EcoTaxa statistics page).")
    st.page_link("app_pages/ecotaxa_api.py", label="Go to EcoTaxa statistics to log in", icon="🌐")
    st.stop()

with st.container(border=True):
    st.subheader("New backup")
    projects = ui.ids_input(token, st.container(), "EcoTaxa project IDs", "bk_projects", "",
                            "One ID, or several (e.g. the parts of a split project).")
    root = common.chosen_project()
    if root and not st.session_state.get("bk_dest"):
        st.session_state["bk_dest"] = str(root / project.ANNOTATIONS_BUP)
    dest = ui.folder_input("Folder of the backups", "bk_dest", "Where the tables are written (created if missing). "
                           "Proposed: the folder annotations_bup of the IFCB project chosen in step 1.")
    when = st.radio("When", ["Now, once", "Every week", "Every month"], horizontal=True, key="bk_when")
    day, at = None, None
    if when != "Now, once":
        c1, c2 = st.columns(2)
        if when == "Every week":
            day = c1.selectbox("Day", bk.DAYS, format_func=lambda d: bk.DAY_NAMES[d], key="bk_day")
        else:
            day = c1.number_input("Day of the month", 1, 28, 1, key="bk_mday",
                                  help="1 to 28, so that every month has it.")
        at = c2.time_input("Time (this computer)", datetime.strptime("18:00", "%H:%M").time(), key="bk_at")
        at = at.strftime("%H:%M")
    name = st.text_input("Name of this backup", bk.proposed_name([ui.project_info(token, p)["title"] for p in projects],
                                                                  projects) if projects else "",
                         key=f"bk_name_{'_'.join(map(str, projects))}",  # proposed again when the projects change
                         placeholder="annotation_bup_<project name>_<project ID>_<YYYYMMDD-HHMMSS>",
                         help="To find it in the list below (and in the Windows Task Scheduler).")
    if st.button("Save and back up now" if when == "Now, once" else "Save the planned backup", type="primary",
                 disabled=not (projects and dest and name)):
        try:
            frequency = {"Now, once": "now", "Every week": "weekly", "Every month": "monthly"}[when]
            bk.create(name.strip(), projects, dest, frequency, day, at)
            if frequency == "now":
                bk.start(name.strip())
            st.success(f"Saved: {name}." + (" The backup is running (list below)." if frequency == "now" else ""))
        except Exception as e:
            st.error(f"Not saved: {e}")


@st.fragment(run_every=5)
def saved_list():
    saved = bk.configs()
    if not saved:
        st.caption("No saved backup yet.")
        return
    st.subheader("Saved backups")
    busy = bk.running()
    st.dataframe(pd.DataFrame([{
        "Name": c["name"], "EcoTaxa projects": ", ".join(map(str, c["projects"])), "Folder": c["dest"],
        "When": bk.when_text(c), "Next run": "" if c["frequency"] == "now" else bk.next_run(c["name"]) or "no task!",
        "Last run": "⏳ running since " + c.get("running_since", "") if c["name"] in busy else c.get("last_run") or "",
        "Result": c.get("last_result") or ""} for c in saved]), hide_index=True, width="stretch")
    errors = [c for c in saved if (c.get("last_result") or "").startswith("ERROR") and c["name"] not in busy]
    for c in errors:
        st.error(f"**{c['name']}**: {c['last_result'][7:]}")
    c1, c2, c3 = st.columns([3, 1, 1], vertical_alignment="bottom")
    chosen = c1.selectbox("Backup", [c["name"] for c in saved], key="bk_chosen")
    if c2.button("Run now", disabled=chosen in busy, width="stretch"):
        bk.start(chosen)
        st.rerun(scope="fragment")
    if c3.button("Delete", width="stretch", help="Deletes the saved backup and its Windows task; the files already "
                 "written stay in their folder."):
        bk.delete(chosen)
        st.rerun(scope="fragment")
    files = next(c for c in saved if c["name"] == chosen).get("files") or []
    if files:
        st.caption("Last files: " + " · ".join(f"`{os.path.basename(f)}`" for f in files))


saved_list()
