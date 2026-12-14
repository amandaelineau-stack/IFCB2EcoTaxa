"""Step 5: the EcoTaxa zips, made by SeaSTAR in a background process, after a last look at what is still to check."""
import json
import os
import subprocess
import sys

import pandas as pd
import streamlit as st

import common
import make_ecotaxa
import project

st.header("5 · EcoTaxa TSV and images")
folder = common.current_project()


def start_ecotaxa(root, settings, n, names=None, include_bad=False):
    (root / "log").mkdir(exist_ok=True)
    path = root / "log" / "ecotaxa_settings.json"  # the names of older projects stay in it (project.project_info)
    try:
        old = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        old = {}
    path.write_text(json.dumps(old | settings, indent=1), encoding="utf-8")
    # the project information (step 1) is read by make_ecotaxa.py from project.json
    cmd = [sys.executable, str(common.REPO / "make_ecotaxa.py"), str(root), "--workers", str(settings["workers"])]
    if settings.get("tables_only"):
        cmd.append("--tables-only")
    elif settings["blobs"]:
        cmd.append("--blobs")
    if names:
        cmd += ["--bins", *names]
    if include_bad:
        cmd.append("--include-bad")
    err = open(root / "log" / "ecotaxa_errors_python.log", "a", encoding="utf-8")
    proc = subprocess.Popen(cmd, cwd=common.REPO, stdout=subprocess.DEVNULL, stderr=err,
                            creationflags=common.NO_WINDOW)  # stdout: the log has it
    common.mark_started(root, "ecotaxa", proc, n, workers=settings["workers"],
                        blobs=settings["blobs"] and not settings.get("tables_only"), tables_only=settings.get("tables_only", False))
    st.session_state["ecotaxa_started"] = True


st.caption(f"One zip per bin, in `{make_ecotaxa.ZIP_DIR}/`, made by SeaSTAR with the images, the features of step 4, "
           "the metadata of step 3 and the feature extractor version. Each feature file is checked first (one row "
           "per image). Bins that already have their zip are skipped, unless chosen below.")
st.info("**ROIs without blob are not taken into account.** When WHOI finds no blob in an image (`object_numblobs` 0, "
        "every feature 0: often a faint particle or noise, about 0.3 % of the ROIs), the image is left out of the EcoTaxa "
        "table and zip. Their number per bin is in the column `sample_rois_without_blob` and in the log of each run; "
        "`sample_roi_count` (roiCount of the .hdr) still counts them.", icon="ℹ️")

st.subheader("Before the tables")
warnings = project.warnings(str(folder), "ecotaxa")
flagged = common.flagged_bins(folder)
if not warnings and not flagged:
    st.success("Nothing left to check: no warning and no bin with a point to check.")
for w in warnings:
    st.warning(w)
if flagged:
    with st.expander(f"{len(flagged)} bin(s) with a point to check in steps 2 and 3: correct them first if you can"):
        st.dataframe(pd.DataFrame([{"bin": b, "to check": " | ".join(r)} for b, r in sorted(flagged.items())]),
                     width="stretch", hide_index=True)

st.subheader("Package images and data for EcoTaxa upload")
try:
    from importlib.metadata import version as package_version
    st.markdown(f"SeaSTAR: **seastartool {package_version('seastartool')}**")
except Exception:
    st.error("SeaSTAR is not installed. Close the app, then start it again with start_ifcb_app.bat: it installs it.")
    st.stop()

ecotaxa_status = common.extraction_status(folder, "ecotaxa")


@st.fragment(run_every=5 if ecotaxa_status and ecotaxa_status["running"] else None)
def ecotaxa_panel():
    status = common.extraction_status(folder, "ecotaxa")
    if status and status["running"]:
        if not (ecotaxa_status and ecotaxa_status["running"]):  # started by the button of this fragment, which reran it alone, without
            st.rerun()  # its 5-s refresh (the bar stayed at 0): the whole page again, with the refresh this time
        st.session_state["ecotaxa_started"] = True
        done, total = status["done"], status["total"]
        from datetime import datetime
        elapsed = (datetime.now() - datetime.fromisoformat(status["started"])).total_seconds()
        left = project.time_left(done, total, elapsed)
        st.progress(done / total if total else 1.0,
                    text=f"Making the EcoTaxa {'tables' if status.get('tables_only') else 'zips'}: {done} / {total} bins · {left} · {status['workers']} at a time · "
                         f"blobs: {'yes' if status['blobs'] else 'no'} · started {status['started'].replace('T', ' ')}")
        common.preparing(status)
        if status["errors"]:
            st.warning(f"{len(status['errors'])} bin(s) failed so far, see the list when it ends.")
        st.caption("You can close this tab: it goes on as long as this computer stays on and awake.")
        st.button("Stop", key="stop_ecotaxa", on_click=common.stop_extraction, args=(status["pid"],))
        return
    if st.session_state.pop("ecotaxa_started", False):
        common.rescan()
        st.rerun()
    if status and status["finished"] and status["total"]:
        msg = f"Last run: {status['done']} {'table' if status.get('tables_only') else 'zip'}(s), finished {status['finished'].replace('T', ' ')}"
        if status["errors"]:
            st.warning(msg + f", {len(status['errors'])} failed:")
            st.code("\n".join(status["errors"]), language=None)
        else:
            st.success(msg + ", no error. The log is in `log/ecotaxa_<date>.log`.")
    elif status and not status["finished"]:
        st.warning(f"The last run stopped before the end ({status['done']} / {status['total']} bins). "
                   "Run it again: the zips already made are kept.")

    tables_only = st.radio("What to make", ["Zips with the images and their table", "Tables only, without images"],
                           key=f"tables_only_{folder}", horizontal=True,
                           help=f"Zips: the images and their EcoTaxa table, in `{make_ecotaxa.ZIP_DIR}/`. Tables only: one "
                                f"`ecotaxa_<cruise>_<bin>.tsv` per bin in `{make_ecotaxa.TABLE_DIR}/`, much faster; the zips "
                                "are not touched. Either can be imported into EcoTaxa as new objects or as an update of "
                                "the objects already there (found by their object_id).").startswith("Tables")
    kind = "table" if tables_only else "zip"
    todo, without, done = make_ecotaxa.plan(str(folder), tables_only)
    if not todo:
        st.success(f"Every bin with features has its EcoTaxa {kind} ({len(done)}). To make them again, choose *Replace them* below.")
    names, n, include_bad = common.bin_choice(folder, "eco", todo, f"EcoTaxa {kind} made")
    if not n:
        if names is not None:
            st.caption(f"Nothing to do: choose days or bins, or replace the {kind}s already made (each is replaced once the new one is complete).")
        return

    try:
        saved = json.loads((folder / "log" / "ecotaxa_settings.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        saved = {}
    info = project.project_info(str(folder))
    st.markdown(" · ".join(f"{label.removesuffix(' (full name)')}: **{info[k] or '—'}**" for k, label, _ in project.PROJECT_INFO))
    st.page_link("steps/step1_project.py", label="Change them in step 1 · Project information", icon="✏️")
    problems = project.info_problems(info)
    for p in problems:
        st.caption(f":red[{p}]")
    cores = os.cpu_count() or 2
    workers = st.number_input("Bins at a time", 1, cores, saved.get("workers", max(1, cores - 2)), key=f"wk_{folder}")
    blobs = False if tables_only else st.checkbox(
        "Add the blob of each image as a second image (img_rank 1)", value=saved.get("blobs", True),
        key=f"blobs_{folder}", help="Each object gets two rows in the EcoTaxa table: the image (img_rank 0) and its "
        "blob (img_rank 1), with the same values")
    st.markdown(f"**{n} bin{'s' if n > 1 else ''}** to make into EcoTaxa {kind}s"
                + (f" ({len(done)} already made)" if done and names is None else "")
                + (" · bins without features are left out" if names is not None and without else ""))
    st.button("Package images and data for EcoTaxa upload", type="primary", disabled=bool(problems), on_click=start_ecotaxa,
              args=(folder, {"workers": int(workers),
                             "blobs": blobs if not tables_only else saved.get("blobs", True), "tables_only": tables_only},
                    n, names, include_bad))


ecotaxa_panel()


def start_upload(root, ecotaxa_id, update, n):
    (root / "log").mkdir(exist_ok=True)
    cmd = [sys.executable, str(common.REPO / "upload_ecotaxa.py"), str(root), "--ecotaxa-id", str(ecotaxa_id)]
    if update:
        cmd.append("--update")
    err = open(root / "log" / "ecotaxa_upload_errors_python.log", "a", encoding="utf-8")
    proc = subprocess.Popen(cmd, cwd=common.REPO, stdout=subprocess.DEVNULL, stderr=err, creationflags=common.NO_WINDOW)
    common.mark_started(root, "ecotaxa_upload", proc, n, ecotaxa_id=ecotaxa_id, update=update, skipped=0)
    (root / "log" / "ecotaxa_upload_project.txt").write_text(str(ecotaxa_id), encoding="utf-8")


st.subheader("Upload to EcoTaxa")
st.caption("Imports the zips into an EcoTaxa project, one bin after the other, with your EcoTaxa account (it must be "
           "allowed to annotate or manage that project). Bins already in the EcoTaxa project, or in another part of it "
           "(a project split in parts, \"… 1/4\", \"… 2/4\", is checked as a whole), are left out.")
upload_status = common.extraction_status(folder, "ecotaxa_upload")


@st.fragment(run_every=5 if upload_status and upload_status["running"] else None)
def upload_panel():
    import ecotaxa_api
    status = common.extraction_status(folder, "ecotaxa_upload")
    if status and status["running"]:
        if not (upload_status and upload_status["running"]):  # started by the button of this fragment, which reran it alone, without
            st.rerun()  # its 5-s refresh (the bar stayed at 0): the whole page again, with the refresh this time
        done, total = status["done"], status["total"]
        from datetime import datetime
        elapsed = (datetime.now() - datetime.fromisoformat(status["started"])).total_seconds()
        st.progress(done / total if total else 0.0,
                    text=f"Importing into EcoTaxa project {status['ecotaxa_id']}: {done} / {total} bins · "
                         f"{project.time_left(done, total, elapsed) if done else 'starting (listing the samples already in EcoTaxa)'}")
        if status["errors"]:
            st.warning(f"{len(status['errors'])} bin(s) failed so far, see the list when it ends.")
        st.caption("You can close this tab: it goes on as long as this computer stays on and awake.")
        st.button("Stop", key="stop_upload", on_click=common.stop_extraction, args=(status["pid"],))
        return
    if status and status["finished"]:
        msg = (f"Last upload to EcoTaxa project {status['ecotaxa_id']}: {status['done'] - len(status['errors'])} bin(s) "
               f"{'imported or updated' if status.get('update') else 'imported'}, {status.get('skipped', 0)} already there, "
               f"finished {status['finished'].replace('T', ' ')}")
        if status["errors"]:
            st.warning(msg + f", {len(status['errors'])} failed:")
            st.code("\n".join(status["errors"]), language=None)
        else:
            st.success(msg + ". The log is in `log/ecotaxa_upload_<date>.log`.")
    elif status:
        st.warning(f"The last upload stopped before the end ({status['done']} / {status['total']} bins). "
                   "Run it again: the bins already in EcoTaxa are left out.")

    zips = [f for f in os.listdir(folder / make_ecotaxa.ZIP_DIR) if f.endswith(".zip")] if (folder / make_ecotaxa.ZIP_DIR).is_dir() else []
    if not zips:
        st.info("No zip yet: package the images and data above first.")
        return
    token = ecotaxa_api.read_token()
    if not token:
        st.info("Log in to EcoTaxa first, on the EcoTaxa statistics page (each person uses their own account).")
        st.page_link("steps/ecotaxa_api.py", label="Go to EcoTaxa statistics to log in", icon="🌐")
        return
    try:
        last = int((folder / "log" / "ecotaxa_upload_project.txt").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        last = None
    ecotaxa_id = st.number_input("EcoTaxa project number", min_value=1, value=last, step=1, key=f"etx_id_{folder}",
                                 help="The number in the address of the project on the EcoTaxa site (…/prj/1234)")
    with st.expander("No EcoTaxa project yet? Create one", expanded=not ecotaxa_id):
        with st.form(f"etx_create_{folder}", border=False):
            title = st.text_input("Title of the new EcoTaxa project", folder.name)
            clone_of = st.number_input("Copy the settings and members of EcoTaxa project (optional)", min_value=1,
                                       value=None, step=1, help="Its free columns, classification settings and the people "
                                       "who can see or annotate it; not its images. Leave empty for an empty project.")
            if st.form_submit_button("Create the EcoTaxa project"):
                try:
                    with st.spinner("Creating the project in EcoTaxa…"):
                        new = ecotaxa_api.create_project(token, title.strip(), clone_of)
                except Exception as e:
                    st.error(f"EcoTaxa refused (your account may not be allowed to create projects): {e}")
                else:
                    (folder / "log").mkdir(exist_ok=True)
                    (folder / "log" / "ecotaxa_upload_project.txt").write_text(str(new), encoding="utf-8")
                    st.session_state.pop(f"etx_id_{folder}", None)  # the field then shows the new number
                    st.rerun()
    if not ecotaxa_id:
        return
    try:
        with st.spinner("Asking EcoTaxa for this project…"):
            info = ecotaxa_api.project(token, int(ecotaxa_id))
    except ecotaxa_api.NotLoggedIn:
        st.warning("EcoTaxa refused your login (expired?): log in again on the EcoTaxa statistics page.")
        return
    except Exception as e:
        st.error(f"EcoTaxa project {ecotaxa_id} not found, or your account cannot see it ({e}).")
        return
    st.markdown(f"EcoTaxa project **{ecotaxa_id} · {info['title']}** · {int(info.get('objcount') or 0):,} objects now")
    update = st.checkbox("Overwrite the metadata (the annotations are not overwritten)", key=f"etx_upd_{folder}",
                         help="Imports again, in update mode, the bins already in the EcoTaxa project (into the part that holds them): their metadata "
                              "(TSV columns) are replaced, their annotations (classification) are kept. EcoTaxa does NOT replace "
                              "images this way: to replace images, delete those samples in EcoTaxa first, then upload "
                              "without this box.")
    st.markdown(f"**{len(zips)} zip(s)** in `{make_ecotaxa.ZIP_DIR}/`: "
                + ("all are sent; for those already in EcoTaxa, the metadata are overwritten, not the annotations." if update else
                   "only the bins not yet in the EcoTaxa project are imported."))
    if st.button("Upload to EcoTaxa", type="primary"):
        start_upload(folder, int(ecotaxa_id), update, len(zips))
        st.rerun()  # the whole page, so the panel refreshes itself every 5 s


upload_panel()
st.page_link(common.STEP_PAGES[6], label="Next: 6 · BODC export", icon="➡️")
