"""Step 1: create a new IFCB project or open an existing one; per-day table of the bins, and where each step stands."""
from pathlib import Path

import pandas as pd
import streamlit as st

import common
import metadata
import project
from ui import DEFAULT_PARENT, folder_input

OPEN, CREATE = "Open an existing project", "Create a new project"


def new_name():
    try:
        return project.project_name(st.session_state["serial"], st.session_state["cruise_id"], st.session_state["cruise_name"],
                                    st.session_state["new_sampling"])
    except ValueError:
        return None


def create():
    try:
        root = project.create_project(st.session_state["parent"], new_name(), st.session_state["new_sampling"])
    except (ValueError, OSError) as e:
        st.session_state["create_error"] = str(e)
        return
    st.session_state.update(project=root, mode=OPEN, create_error="", created_note=f"Project created: {root}")


SAMPLING_HELP = ("One mode per project: a cruise with both is two projects. **Continuous** (underway intake, in situ): "
                 "the fields of discrete samples (Niskin, CTD, station, volumes, concentration factor, net) are not "
                 "asked for in step 3 and get 'not applicable' (concentration factor 1); gaps between bins are checked "
                 "in step 2. **Discrete** (Niskin bottles, nets): those fields are asked for, and the gaps are not checked.")


def set_sampling(root, key):
    project.set_sampling_mode(root, st.session_state[key])
    common.rescan()


def create_missing():
    created = project.create_missing_dirs(st.session_state["project"])
    st.session_state["created_note"] = "Folders created: " + ", ".join(created)
    common.rescan()


st.caption("Prepares the images and measurements of an Imaging FlowCytobot (IFCB) cruise for EcoTaxa, in six steps "
           "(menu on the left): project folders, a QC of the raw data, metadata, features, EcoTaxa import files and "
           "the BODC export. Everything runs on this computer.")

for k, v in (("mode", OPEN), ("project", ""), ("parent", DEFAULT_PARENT), ("serial", ""), ("cruise_id", ""),
             ("cruise_name", ""), ("create_error", ""), ("created_note", ""), ("new_sampling", "continuous")):
    st.session_state.setdefault(k, v)

st.header("1 · Choose the IFCB project")
st.radio("Project", (OPEN, CREATE), key="mode", horizontal=True, label_visibility="collapsed")

if st.session_state["mode"] == CREATE:
    with st.container(border=True):
        c1, c2, c3 = st.columns(3)
        c1.text_input("IFCB serial number", key="serial", placeholder="225")
        c2.text_input("Cruise ID", key="cruise_id", placeholder="ce26008")
        c3.text_input("Cruise or project name", key="cruise_name", placeholder="ar7e")
        st.radio("Sampling", project.SAMPLING_MODES, format_func=metadata.MODES.get, key="new_sampling",
                 horizontal=True, help=SAMPLING_HELP)
        folder_input("Create the project in", "parent", "The folder that holds the IFCB projects, e.g. Y:\\",
                     status=(True, "found") if Path(st.session_state["parent"]).is_dir() else (False, "folder not found"))
        name = new_name()
        if name:
            st.markdown(f"Will create **`{Path(st.session_state['parent']) / name}`** with the folders "
                        + ", ".join(f"`{d}`" for d in project.STANDARD_DIRS))
        else:
            st.caption("Fill in the serial number, cruise ID and name to see the project name.")
        st.button("Create project", type="primary", disabled=not name, on_click=create)
        if st.session_state["create_error"]:
            st.error(st.session_state["create_error"])
    st.stop()

folder = folder_input("IFCB project folder", "project",
                      "ifcb_sn<serial>_<cruise ID>_<name>_<samplingmode>, e.g. Y:\\ifcb_sn225_ce26008_ar7e_discrete",
                      status=common.project_status(Path(st.session_state["project"]) if st.session_state["project"] else None))
if st.session_state["created_note"]:
    st.success(st.session_state["created_note"])
    st.session_state["created_note"] = ""
if not folder or not folder.is_dir():
    st.stop()

st.button("Rescan the project", on_click=common.rescan, help="Read the folders again, e.g. after copying new data into 01_raw/")
s = common.scan_project(str(folder))
missing = [d for d, ok in s["present"].items() if not ok]
if missing:
    st.warning("This project has no " + ", ".join(f"`{d}`" for d in missing) + " folder.")
    st.button("Create the missing folders", on_click=create_missing)

info = s["name_info"]
if info:
    st.caption(f"IFCB serial number **{info['serial']}** · cruise ID **{info['cruise_id']}** · name **{info['cruise_name']}**"
               + (f" · sampling **{info['mode']}**" if info["mode"] else ""))
else:
    st.caption(":orange[The folder name does not follow ifcb_sn<serial>_<cruise ID>_<name>_<samplingmode>.]")
key = f"sampling_{folder}"
st.session_state.setdefault(key, project.sampling_mode(str(folder)))
st.radio("Sampling", project.SAMPLING_MODES, format_func=metadata.MODES.get, key=key, horizontal=True,
         on_change=set_sampling, args=(str(folder), key), help=SAMPLING_HELP + f" Saved in `{project.SETTINGS_JSON}` at the root of the project.")
if info and info["mode"] and info["mode"] != st.session_state[key]:
    st.warning(f"The project name ends with **{info['mode']}**, but the sampling chosen is **{st.session_state[key]}**: "
               "rename the folder (close the app first), or choose the sampling of its name.")
with st.form(f"info_form_{folder}", border=True):  # typed values are kept only by the Save button (Amanda lost some
    st.markdown("**Project information** · the same for every bin, written to the EcoTaxa tables (step 5); "  # when
                f"saved in `{project.SETTINGS_JSON}` by the button below")  # leaving the page before they were sent)
    info = project.project_info(str(folder))
    typed = {}
    for row in (project.PROJECT_INFO[:3], project.PROJECT_INFO[3:]):
        for col, (k, label, column) in zip(st.columns(3), row):
            typed[k] = col.text_input(label, info[k], help=f"`{column}`" + (
                ": the research project or programme the data belong to (e.g. the PAP observatory, the AR7E section), "
                "not the EcoTaxa project" if k == "project_name" else ""))
    if st.form_submit_button("Save the project information", type="primary"):
        for k, v in typed.items():
            if v.strip() != info[k]:
                project.set_setting(str(folder), k, v.strip())
        st.session_state["info_saved"] = str(folder)
        st.rerun()
    if st.session_state.get("info_saved") == str(folder):
        st.success(f"Saved in `{folder / project.SETTINGS_JSON}`.")
        del st.session_state["info_saved"]
    for p in project.info_problems(project.project_info(str(folder))):
        st.caption(f":orange[{p}]")
saved_mode = metadata.read_choices(str(folder / project.METADATA)).get("mode")
if saved_mode and saved_mode != st.session_state[key]:
    st.warning(f"The metadata of step 3 were saved in **{metadata.MODES[saved_mode].lower()}** mode: save step 3 "
               "again, then run step 2 again and make the EcoTaxa tables again (the gap column depends on the mode).")

st.subheader("Where the project stands")
steps = common.states(folder)
for n, title in common.STEP_TITLES.items():
    if n in steps:
        state, text = steps[n]
        c1, c2 = st.columns([1, 3])
        c1.page_link(common.STEP_PAGES[n], label=title, icon=common.ICONS[state])
        c2.markdown(text)

st.subheader("Per day")
days = pd.DataFrame.from_dict(s["days"], orient="index")
c1, c2, c3, c4 = st.columns(4)
c1.metric("Days", len(days))
for col, key, label in ((c2, "bins", "Bins"), (c3, "features", "Feature files"), (c4, "ecotaxa_zips", "EcoTaxa zips")):
    col.metric(label, int(days[key].sum()) if len(days) else 0)

if len(days):
    todo = days[days.apply(project.day_incomplete, axis=1)]
    days.index.name = "Day"
    days = days.rename(columns={"bins": "Bins", "complete_bins": "Complete bins (hdr+adc+roi)",
                                "bad_bins": "Bad bins (flag 4)", "features": "Feature files",
                                "ecotaxa_zips": "EcoTaxa zips"})
    if len(todo):
        st.info(f"{len(todo)} day{'s' if len(todo) > 1 else ''} with incomplete bins, or good bins without a "
                "feature file or EcoTaxa zip (highlighted). Bad bins (flag 4) have none on purpose.")
    st.dataframe(days.style.apply(lambda r: ["background-color: rgba(230,160,40,.18)" if r.name in todo.index else ""] * len(r),
                                  axis=1), width="stretch")
else:
    st.info("No IFCB bin found in 01_raw/ yet. Copy the day folders (DYYYYMMDD) of the IFCB into 01_raw/.")

st.markdown("**Metadata files:** " + (", ".join(f"`{m}`" for m in s["metadata"]) or "none yet"))
