"""Annotation propagation: copy the validated and dubious annotations of one EcoTaxa project into another."""
import random

import pandas as pd
import streamlit as st

import ecotaxa_api as api
import propagate_annotations as prop
from ui import project_id_input

st.header("Annotation propagation")
st.caption("Copies the annotations (validated and dubious) of one EcoTaxa project into another, object by object, "
           "matched by object_id: for example from the old EcoTaxa projects of a cruise into the projects of its new "
           "zips. The annotator and the date of each annotation are kept. Nothing is changed until you click the last "
           "button, after the preview.")

token = api.read_token()
if not token:
    st.info("Log in to EcoTaxa first, on the EcoTaxa statistics page (each person uses their own account).")
    st.page_link("steps/ecotaxa_api.py", label="Go to EcoTaxa statistics to log in", icon="🌐")
    st.stop()


@st.cache_data(ttl=60, show_spinner=False)
def project_info(token, projid):
    return api.project(token, projid)


c1, c2 = st.columns(2)
ids = {}
for col, role, help_ in ((c1, "Source", "The EcoTaxa project whose annotations are copied (nothing changes in it)."),
                         (c2, "Target", "The EcoTaxa project that receives the annotations.")):
    with col:
        ids[role] = project_id_input(f"{role} EcoTaxa project ID", f"prop_{role}", help=help_)
        if ids[role]:
            try:
                p = project_info(token, ids[role])
                st.caption(f"**{ids[role]} · {p['title']}** · {int(p.get('objcount') or 0):,} objects")
            except api.NotLoggedIn:
                st.warning("EcoTaxa refused your login (expired?): log in again on the EcoTaxa statistics page.")
                st.stop()
            except Exception as e:
                st.warning(f"EcoTaxa project {ids[role]} not found, or your account cannot see it ({e}).")
                ids[role] = None
source_id, target_id = ids["Source"], ids["Target"]
if not (source_id and target_id):
    st.stop()
if source_id == target_id:
    st.warning("The source and the target are the same project.")
    st.stop()
overwrite = st.checkbox("Overwrite the annotations already in the target", key="prop_overwrite",
                        help="Unticked: an object already validated or dubious in the target with another category keeps "
                        "its annotation (listed as 'kept'). Ticked: it gets the source's.")

key = (source_id, target_id, overwrite)
# set by the buttons' callbacks, before the menu is drawn: its hourglass shows from the click (app.py)
go = st.session_state.pop("prop_go", None)
st.button("Preview", type="primary" if st.session_state.get("prop_key") != key else "secondary",
          on_click=st.session_state.__setitem__, args=("prop_go", "preview"))
if go == "preview":
    bar = st.progress(0.0, "Reading EcoTaxa…")
    try:
        with st.spinner("Reading both projects from EcoTaxa (about 1 min per 500,000 objects), this is normal…",
                        show_time=True):
            source, target, plan = prop.read(token, source_id, target_id, overwrite, progress=lambda text, d, t:
                                             bar.progress(min(d / max(t, 1), 1.0), f"Reading the {text}: {d:,} / {t:,}"))
    except api.NotLoggedIn:
        st.warning("EcoTaxa refused your login (expired?): log in again on the EcoTaxa statistics page.")
        st.stop()
    bar.empty()
    folder = prop.record_dir(source_id, target_id)
    prop.write_plan(folder, plan)
    st.session_state.update(prop_key=key, prop_source=source, prop_target=target, prop_plan=plan, prop_folder=folder,
                            prop_seed=0, prop_done=None)
if st.session_state.get("prop_key") != key:
    st.stop()

source, target, plan = st.session_state.prop_source, st.session_state.prop_target, st.session_state.prop_plan
n = prop.counts(plan)
to_copy = [r for r in plan if r["action"] in api.COPIED]
MEANING = {"copied": "not annotated in the target (predicted or not classified): gets the source's annotation",
           "overwritten": "annotated differently in the target: replaced (box ticked)",
           "kept": "annotated differently in the target (validated or dubious): left as it is",
           "already the same": "same category and status in both: nothing to do",
           "image differs": "same object_id but an image of another size: not the same object, never copied",
           "not in the target": "no object with this object_id in the target (e.g. a ROI without blob, left out "
                                "of the new zips)"}
st.markdown(f"**{len(source):,}** validated or dubious objects in {source_id}, **{len(target):,}** objects in {target_id}:")
st.dataframe(pd.DataFrame([{"What happens": a, "Objects": n[a], "Meaning": MEANING[a]} for a in MEANING if n[a]]),
             hide_index=True, width="stretch")
if n["image differs"]:
    st.warning(f"{n['image differs']:,} objects have the same object_id but not the same image size: check that the "
               "two projects hold the same bins (see the examples below).")

# ---------------------------------------------------------------- visible check: the same object on both sides
st.subheader("Check: the same object in both projects")
st.caption("Objects drawn at random among those to copy (and those whose image differs, if any): the image of the "
           "source on the left, of the target on the right. They must be the same image.")
pool = to_copy + [r for r in plan if r["action"] == "image differs"]
if pool:
    if st.button("Other objects"):
        st.session_state.prop_seed += 1
    sample = random.Random(st.session_state.prop_seed).sample(pool, min(8, len(pool)))
    vault = api.API.removesuffix("/api") + "/vault/"
    for r in sample:
        a, b, c = st.columns([1, 1, 2], vertical_alignment="center")
        a.image(vault + r["source_image"], caption=f"source {source_id}")
        b.image(vault + r["target_image"], caption=f"target {target_id}")
        c.markdown(f"`{r['object_id']}` · **{r['action']}**  \n{r['source_category']} ({r['source_status']}) → in the "
                   f"target now: {r['target_category'] or 'not classified'} ({r['target_status'] or '-'})")
st.caption(f"Every object and what happens to it: `{st.session_state.prop_folder}\\plan.csv`")

# ---------------------------------------------------------------- copy
done = st.session_state.get("prop_done")
if done:
    sent, job = done
    if job["state"] == "F":
        st.success(f"{sent:,} annotations copied into EcoTaxa project {target_id}. The table sent is "
                   f"`{st.session_state.prop_folder}\\ecotaxa_annotations.tsv`.")
    else:
        st.error(f"EcoTaxa import {job['state']} (E error, A waiting for an answer on the EcoTaxa site): "
                 + "; ".join(job.get("errors") or []))
elif to_copy:
    seen = st.checkbox("I have looked at the images above: they are the same objects", key=f"prop_seen_{key}")
    st.button(f"Copy the {len(to_copy):,} annotation{'s' if len(to_copy) > 1 else ''} into project {target_id}",
              type="primary", disabled=not seen, on_click=st.session_state.__setitem__, args=("prop_go", "copy"))
    if go == "copy":
        with st.spinner("Sending the annotations and waiting for the EcoTaxa import, this is normal…", show_time=True):
            st.session_state.prop_done = prop.send(token, target_id, plan, source, st.session_state.prop_folder)
        st.rerun()
else:
    st.info("Nothing to copy.")
