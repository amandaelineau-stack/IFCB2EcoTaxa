"""Annotation propagation: copy the validated and dubious annotations of EcoTaxa projects into others (one project
into another, or a project split in parts: old parts into new parts), in a background process."""
import os
import random
import re
import subprocess
import sys
from datetime import datetime

import pandas as pd
import streamlit as st

import common
import ecotaxa_api as api
import propagate_annotations as prop

st.header("Annotation propagation")
st.caption("Copies the annotations (validated and dubious) of EcoTaxa projects into other EcoTaxa projects, object "
           "by object, matched by object_id: for example from the old EcoTaxa projects of a cruise into the projects "
           "of its new zips. Several projects on each side (a project split in parts): each object goes to the target "
           "that holds it. The annotator and the date of each annotation are kept. The sources are only read; "
           "nothing changes in the targets until you click the last button, after the preview.")

token = api.read_token()
if not token:
    st.info("Log in to EcoTaxa first, on the EcoTaxa statistics page (each person uses their own account).")
    st.page_link("steps/ecotaxa_api.py", label="Go to EcoTaxa statistics to log in", icon="🌐")
    st.stop()


@st.cache_data(ttl=60, show_spinner=False)
def project_info(token, projid):
    return api.project(token, projid)


def ids_input(col, label, key, default, help_):
    """EcoTaxa project IDs typed in one field (spaces or commas between them), each shown with its title."""
    with col:
        text = st.text_input(label, default, key=key, placeholder="e.g. 20688 20687", help=help_)
        if re.search(r"[^\d\s,;]", text):
            st.warning("Only project IDs (digits), separated by spaces or commas.")
            return []
        ids = list(dict.fromkeys(int(i) for i in re.findall(r"\d+", text)))
        for i in ids:
            try:
                p = project_info(token, i)
                st.caption(f"**{i} · {p['title']}** · {int(p.get('objcount') or 0):,} objects")
            except api.NotLoggedIn:
                st.warning("EcoTaxa refused your login (expired?): log in again on the EcoTaxa statistics page.")
                st.stop()
            except Exception as e:
                st.warning(f"EcoTaxa project {i} not found, or your account cannot see it ({e}).")
                return []
        return ids


# Targets proposed: the EcoTaxa projects created in step 5 for the project open in the app, if any
folder = common.chosen_project()
parts = []
if folder:
    import upload_ecotaxa
    parts = [p["projid"] for p in upload_ecotaxa.read_parts(folder)]
c1, c2 = st.columns(2)
sources = ids_input(c1, "Source EcoTaxa project IDs", "prop_sources", "",
                    "The EcoTaxa projects whose annotations are copied (nothing changes in them): one ID, or several "
                    "(e.g. the parts of the old projects of a cruise).")
targets = ids_input(c2, "Target EcoTaxa project IDs", "prop_targets", " ".join(map(str, parts)),
                    "The EcoTaxa projects that receive the annotations: one ID, or several (e.g. the parts created in "
                    "step 5 for the open project, proposed here).")
if not (sources and targets):
    st.stop()
if set(sources) & set(targets):
    st.warning("A project cannot be both a source and a target.")
    st.stop()
overwrite = st.checkbox("Overwrite the annotations already in the targets", key="prop_overwrite",
                        help="Unticked: an object already validated or dubious in a target with another category keeps "
                        "its annotation (listed as 'kept'). Ticked: it gets the source's.")


def matches(status):
    projects = status.get("projects", [])
    return (status.get("overwrite") == overwrite
            and [p["projid"] for p in projects if p["role"] == "source"] == sources
            and [p["projid"] for p in projects if p["role"] == "target"] == targets)


def current_run():
    """The run folder of these sources, targets and overwrite: the newest, so that a run goes on showing after the tab
    was closed. None if there is none yet."""
    if not os.path.isdir(prop.RECORD_DIR):
        return None
    for name in sorted(os.listdir(prop.RECORD_DIR), reverse=True):
        path = os.path.join(prop.RECORD_DIR, name)
        status = prop.read_status(path) if os.path.isdir(path) else None
        if status and matches(status):
            return path
    return None


def alive(status):
    return bool(status) and status["phase"] in ("reading", "copying") and common.pid_alive(status["pid"])


def start(args, run):
    """propagate_annotations.py in a background process: it goes on if the tab is closed."""
    err = open(os.path.join(run, "errors_python.log"), "a", encoding="utf-8")
    subprocess.Popen([sys.executable, str(common.REPO / "propagate_annotations.py"), *args], cwd=common.REPO,
                     stdout=subprocess.DEVNULL, stderr=err, creationflags=common.NO_WINDOW)


run = current_run()
status = prop.read_status(run) if run else None
busy_elsewhere = prop.running()
busy_elsewhere = busy_elsewhere if busy_elsewhere and common.pid_alive(busy_elsewhere["pid"]) else None
if busy_elsewhere and not alive(status):
    st.info(f"Another propagation is running on this computer ({busy_elsewhere['what']}, started "
            f"{busy_elsewhere['started'].replace('T', ' ')}): wait for its end before starting one.")
if st.button("Preview" if not status else "Preview again (read the projects again)",
             type="primary" if not status else "secondary", disabled=bool(busy_elsewhere) or alive(status),
             help="Reads the projects (about 1 min per 500,000 objects) and counts what would happen to each annotated "
             "object. Nothing is changed."):
    run = prop.record_dir(sources, targets)
    start(["--source", *map(str, sources), "--target", *map(str, targets), "--folder", run]
          + (["--overwrite"] if overwrite else []), run)
    with st.spinner("Starting…"):
        for _ in range(40):  # status.json comes after the titles of the projects are read
            if prop.read_status(run):
                break
            import time
            time.sleep(0.5)
    st.rerun()
if not status:
    st.stop()

MEANING = {"copied": "not annotated in the target (predicted or not classified): gets the source's annotation",
           "overwritten": "annotated differently in the target: replaced (box ticked)",
           "kept": "annotated differently in the target (validated or dubious): left as it is",
           "already the same": "same category and status in both: nothing to do",
           "image differs": "same object_id but an image of another size: not the same object, never copied",
           "not in the target": "no object with this object_id in any target (e.g. a ROI without blob, left out "
                                "of the new zips, or a bad bin)"}


@st.fragment(run_every=5 if alive(status) else None)
def progress_panel():
    """One row per project: what was read, what is to copy and what was copied, refreshed every 5 s while it runs."""
    now = prop.read_status(run)
    if alive(now) != alive(status) or now["phase"] != status["phase"]:
        st.rerun()  # started or ended: the whole page (preview, copy button)
    rows = [{"Role": p["role"], "EcoTaxa project ID": p["projid"], "Title": p["title"], "Objects": p["objects"],
             "Read": p["read"], "To copy": p["to_copy"] if p["role"] == "target" else None,
             "Copied": p["sent"] if p["role"] == "target" else None, "State": p["state"]} for p in now["projects"]]
    started = datetime.fromisoformat(now["started"])
    if alive(now):
        what = "Reading the projects" if now["phase"] == "reading" else "Copying the annotations"
        st.markdown(f"⏳ **{what}** (started {now['started'].replace('T', ' ')}, "
                    f"{int((datetime.now() - started).total_seconds() // 60)} min ago): this is normal, it goes on if "
                    "you close this tab.")
        if now["phase"] == "copying":
            todo = sum(p["to_copy"] for p in now["projects"] if p["role"] == "target")
            done = sum(p["sent"] for p in now["projects"] if p["role"] == "target")
            st.progress(done / todo if todo else 0.0, f"{done:,} / {todo:,} annotations copied")
    elif now["phase"] in ("reading", "copying"):
        st.error("The last run stopped before the end (computer asleep, or stopped). Start it again: what is already "
                 "copied is found as 'already the same'.")
    st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch",
                 column_config={"EcoTaxa project ID": st.column_config.NumberColumn(format="%d"),
                                **{c: st.column_config.NumberColumn(format="localized") for c in
                                   ("Objects", "Read", "To copy", "Copied")},
                                "Read": st.column_config.NumberColumn(format="localized", help="Sources: their validated "
                                    "and dubious objects only. Targets: all their objects.")})
    if alive(now):
        st.button("Stop", key="prop_stop", on_click=common.stop_extraction, args=(now["pid"],))
    if now.get("error"):
        st.error(f"Error: {now['error']}. Details in `{run}\\errors_python.log`.")


progress_panel()
if alive(status) and status["phase"] == "reading" or not os.path.exists(os.path.join(run, "plan.csv")):
    st.stop()

# ---------------------------------------------------------------- the preview: what happens to each annotated object
n = status["counts"]
st.subheader("What happens to the annotated objects of the sources")
st.dataframe(pd.DataFrame([{"What happens": a, "Objects": n[a], "Meaning": MEANING[a]} for a in MEANING if n.get(a)]),
             hide_index=True, width="stretch", column_config={"Objects": st.column_config.NumberColumn(format="localized")})
if n.get("image differs"):
    st.warning(f"{n['image differs']:,} objects have the same object_id but not the same image size: check that the "
               "projects hold the same bins (see the examples below).")


@st.cache_data(show_spinner=False)
def to_check(path, mtime):
    plan = pd.read_csv(path, dtype=str, keep_default_na=False)
    return plan[plan["action"].isin([*api.COPIED, "image differs"])].to_dict("records")


st.subheader("Check: the same object in the source and in the target")
st.caption("Objects drawn at random among those to copy (and those whose image differs, if any): the image of the "
           "source on the left, of the target on the right. They must be the same image.")
plan_csv = os.path.join(run, "plan.csv")
pool = to_check(plan_csv, os.path.getmtime(plan_csv))
if pool:
    st.session_state.setdefault("prop_seed", 0)
    if st.button("Other objects"):
        st.session_state.prop_seed += 1
    vault = api.API.removesuffix("/api") + "/vault/"
    for r in random.Random(st.session_state.prop_seed).sample(pool, min(8, len(pool))):
        a, b, c = st.columns([1, 1, 2], vertical_alignment="center")
        a.image(vault + r["source_image"], caption="source")
        b.image(vault + r["target_image"], caption=f"target {r['target_project']}")
        c.markdown(f"`{r['object_id']}` · **{r['action']}**  \n{r['source_category']} ({r['source_status']}) → in "
                   f"project {r['target_project']} now: {r['target_category'] or 'not classified'} "
                   f"({r['target_status'] or '-'})")
st.caption(f"Every object and what happens to it: `{plan_csv}`")

# ---------------------------------------------------------------- copy
to_copy = sum(p["to_copy"] for p in status["projects"] if p["role"] == "target")
if status["phase"] == "finished":
    st.success(f"Annotations copied ({status['finished'].replace('T', ' ')}): see the table above. The tables sent are "
               f"in `{run}` (ecotaxa_annotations_<target>.tsv).")
elif alive(status):
    pass
elif to_copy:
    into = [p["projid"] for p in status["projects"] if p["role"] == "target" and p["to_copy"]]
    seen = st.checkbox("I have looked at the images above: they are the same objects", key=f"prop_seen_{run}")
    if st.button(f"Copy the {to_copy:,} annotation{'s' if to_copy > 1 else ''} into project{'s' if len(into) > 1 else ''} "
                 f"{', '.join(map(str, into))}", type="primary", disabled=not seen or bool(busy_elsewhere)):
        start(["--from-preview", run], run)
        import time
        time.sleep(2)  # its status says "copying" after the names of the annotators are read
        st.rerun()
else:
    st.info("Nothing to copy.")
