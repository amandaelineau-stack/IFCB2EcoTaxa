"""Step 5: the EcoTaxa zips, made by SeaSTAR in a background process, after a last look at what is still to check."""
import json
import os
import subprocess
import sys

import pandas as pd
import streamlit as st

import common
import ui
from ui import project_id_input
import make_ecotaxa
import metadata
import project

st.header("5 · EcoTaxa tables and images")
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
    cmd = [sys.executable, str(common.SCRIPTS / "make_ecotaxa.py"), str(root), "--workers", str(settings["workers"])]
    if settings.get("tables_only"):
        cmd += ["--tables-only"] + (["--all-tables"] if settings.get("all_tables") else [])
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


ui.protocol_link("step-5--ecotaxa-tables-and-images")
ecotaxa_status = common.extraction_status(folder, "ecotaxa")
upload_status = common.extraction_status(folder, "ecotaxa_upload")
# Two actions, two tabs (Amanda, 2026-12-16: the page was too long); the upload tab first while an upload runs
tab_make, tab_upload = st.tabs(["1 · Package for EcoTaxa", "2 · Upload to EcoTaxa"],
                               default="2 · Upload to EcoTaxa" if upload_status and upload_status["running"] else None)

with tab_make:
    st.subheader("Bins to look at first")
    # The bad bins and the two QC reports are summed up in one line (Amanda: 11 + 2 + 16 read as more bins than 13)
    warnings = [w for w in project.warnings(str(folder), "ecotaxa")
                if not w.startswith("Last ") and " flag 4 (bad value) in " not in w
                and "with missing or doubtful metadata" not in w  # said once below, with its table
                and not w.startswith("The last EcoTaxa run")]  # the run panel below says it (running, stopped, errors)
    flagged = common.flagged_bins(folder)
    bad = set(project.bad_bins(str(folder)))
    stats = common.known_stats(folder)
    gaps = sum(p["check"] == "Gap in the sampling" for p in project.check_bins(
        stats, metadata.bin_time, project.is_discrete(str(folder)))) if stats else 0
    # The bad bins were already left out in step 4 (Amanda: not a point to look at here, only a reminder)
    meta = {b: r for b, r in flagged.items() if b not in bad}
    for w in warnings:
        st.warning(w)
    if meta:
        lines = project.metadata_flags([r for r in common.metadata_rows(folder) or [] if r.get("bin") in meta])
        st.warning("".join("**{}**{}{}  \n".format(*x.partition(":")) for x in lines or [f"{common.plural_bins(len(meta))} with a point to check"])
                   + "In step 3: correct the spreadsheet, then Save. They get their table anyway, with their `sample_metadata_flag`.")
        with st.expander(f"The {common.plural_bins(len(meta))}"):
            st.dataframe(pd.DataFrame([{"bin": b, "why": " | ".join(r)} for b, r in sorted(meta.items())]),
                         width="stretch", hide_index=True)
    elif not warnings:
        st.success("Nothing left to check.")
    # One line each: on one line the interruptions read as more bad bins (Amanda)
    if bad:
        st.caption(f"{common.plural_bins(len(bad))} flag 4 (bad value) in step 2 left out, as in step 4 (box *Include the bad bins* below).")
    if gaps:
        st.caption(f"{gaps} interruption{'s' if gaps != 1 else ''} of the sampling (more than 1 h without a bin): the IFCB was not sampling, not a problem of a bin; "
                   "the time is in `sample_qc_gap_before_h` of the bin after.")
    reports = [r[0] for r in (project.last_report(str(folder), n) for n in ("bins_qc_report", "sampling_metadata_qc_report")) if r]
    if reports:
        st.caption("Reports: " + " · ".join(f"`{r}`" for r in reports))

    st.subheader("Package tables and images",
                 help=f"One zip per bin, in `{make_ecotaxa.ZIP_DIR}/`, made by SeaSTAR with the images, the features of "
                      "step 4, the metadata of step 3 and the feature extractor version. Each feature file is checked first "
                      "(one row per image). **ROIs without blob are not taken into account**: when WHOI finds no blob in an "
                      "image (`object_numblobs` 0, every feature 0: often a faint particle or noise, about 1 % of the ROIs "
                      "for PAP2025), the image is left out of the table and zip; their number per bin is in "
                      "`sample_rois_without_blob` and in the log of each run.")
    seastar = project.seastar_version(readable=True)
    if seastar:
        st.caption(f"SeaSTAR {seastar}")
    else:
        st.error("SeaSTAR is not installed. Close the app, then start it again with start_ifcb_app.bat: it installs it.")
        st.stop()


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
                    text=f"Making the EcoTaxa {'tables' if status.get('tables_only') else 'zips'}: {done} / {total} bins · {left} · "
                         f"started {status['started'].replace('T', ' ')}")
        st.caption("**Options of this run:** " + (status.get("options") or (
            "only the tables inside the zips (images kept)" if status.get("tables_only") else
            f"zips with the images and their table · blobs: {'yes' if status['blobs'] else 'no'}")
            + f" · {status['workers']} at a time"))
        common.preparing(status)
        if status["errors"]:
            st.warning(f"{project.plural_bins(len(status['errors']))} failed so far, see the list when it ends.")
        st.caption("You can close this tab: the run goes on while this computer is on.")
        st.button("Stop", key="stop_ecotaxa", on_click=common.stop_extraction, args=(status["pid"],))
        return
    if st.session_state.pop("ecotaxa_started", False):
        common.rescan()
        st.rerun()
    if status and status["finished"] and status["total"]:
        zips = make_ecotaxa.ZIP_DIR.replace(os.sep, "/")
        kept = status.get("unchanged", 0)
        what = (f"new tables checked against the EcoTaxa zips of `{zips}/`: {status['done'] - len(status['errors']) - kept} "
                f"zips got their new table (images kept), {kept} kept (table unchanged)" if status.get("tables_only")
                else f"EcoTaxa zips made (or made again, replacing the old ones), in `{zips}/`")
        msg = (f"**Last run: {status['done'] - len(status['errors'])} / {status['total']} {what}**, started {status['started'].replace('T', ' ')}, finished "
               f"{status['finished'].replace('T', ' ')}" + (f". Options: {status['options']}" if status.get("options") else ""))
        if status["errors"]:
            st.warning(msg + f". {len(status['errors'])} failed:")
            st.code("\n".join(status["errors"]), language=None)
        else:
            st.success(msg + ". No error. The log is in `log/ecotaxa_<date>.log`.", icon="✅")
    elif status and not status["finished"]:
        st.warning(f"The last run stopped before the end ({status['done']} / {status['total']} bins). "
                   "Run it again: the zips already made are kept.")

    tables_only = st.radio("Create or update", ["Create the zips (tables and images)",
                                                "Update the tables in the zips (images kept)"],
                           key=f"tables_only_{folder}", horizontal=True, index=int(bool(status and status.get("tables_only"))),
                           help=f"Create: the images and their EcoTaxa table, one zip per bin in `{make_ecotaxa.ZIP_DIR}/`; "
                                "to update the images too, choose *Replace them* for the bins already done. Update the "
                                "tables: the table inside each zip already made is replaced by a new one (corrected "
                                "metadata, new QC), **same object_id and images**, much faster. Either can be imported into "
                                "EcoTaxa as new objects or as an update of the objects already there (found by their "
                                "object_id).").startswith("Update")
    kind = "table" if tables_only else "zip"
    todo, without, done = make_ecotaxa.plan(str(folder), tables_only)
    if tables_only and not todo:
        st.info("No EcoTaxa zip yet: make the zips first, their tables can then be replaced.")
        return
    if not todo:
        st.success(f"Every bin with features has its EcoTaxa {kind} ({len(done)}). To make them again, choose *Replace them* below.")
    names, n, include_bad = common.bin_choice(
        folder, "eco", todo, f"EcoTaxa {kind} made",
        replace_labels=("Zips to write", "Only those whose table changed (each new table is compared with the one inside)",
                        "All of them") if tables_only else None)
    all_tables = tables_only and st.session_state.get(f"eco_replace_{folder}") == "replace"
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
    st.page_link("app_pages/step1_project.py", label="Change them in step 1 · Project information", icon="✏️")
    problems = project.info_problems(info)
    for p in problems:
        st.caption(f":red[{p}]")
    cores = os.cpu_count() or 2
    workers = st.number_input("Bins at a time", 1, cores, saved.get("workers", max(1, cores - 2)), key=f"wk_{folder}")
    blobs = False if tables_only else st.checkbox(
        "Add the blob of each image as a second image (img_rank 1)", value=saved.get("blobs", True),
        key=f"blobs_{folder}", help="Each object gets two rows in the EcoTaxa table: the image (img_rank 0) and its "
        "blob (img_rank 1), with the same values")
    st.markdown((f"**{n} zip{'s' if n > 1 else ''}**: a new table is made for each, "
                 + ("and written into every zip" if all_tables else "and written into the zip only if it differs from the one inside")
                 if tables_only else f"**{n} bin{'s' if n > 1 else ''}** to make into EcoTaxa {kind}s")
                + (f" ({len(done)} already made)" if done and names is None else "")
                + (" · bins without features are left out" if names is not None and without else ""))
    st.button("Package tables and images", type="primary", disabled=bool(problems), on_click=start_ecotaxa,
              args=(folder, {"workers": int(workers),
                             "blobs": blobs if not tables_only else saved.get("blobs", True), "tables_only": tables_only,
                             "all_tables": all_tables},
                    n, names, include_bad))


with tab_make, st.container(key="job_panel_ecotaxa"):  # app.py: not greyed out at each 5-s refresh
    ecotaxa_panel()


def start_upload(root, ecotaxa_id, update, n):
    """ecotaxa_id: one EcoTaxa project number, or None for the parts of log/ecotaxa_parts.json (--parts)."""
    (root / "log").mkdir(exist_ok=True)
    cmd = [sys.executable, str(common.SCRIPTS / "upload_ecotaxa.py"), str(root)] + (
        ["--ecotaxa-id", str(ecotaxa_id)] if ecotaxa_id else ["--parts"])
    if update:
        cmd.append("--update")
    err = open(root / "log" / "ecotaxa_upload_errors_python.log", "a", encoding="utf-8")
    proc = subprocess.Popen(cmd, cwd=common.REPO, stdout=subprocess.DEVNULL, stderr=err, creationflags=common.NO_WINDOW)
    common.mark_started(root, "ecotaxa_upload", proc, n, ecotaxa_id=ecotaxa_id or "parts", update=update, skipped=0)
    if ecotaxa_id:
        (root / "log" / "ecotaxa_upload_project.txt").write_text(str(ecotaxa_id), encoding="utf-8")


def create_parts(root, token, rows, clone_of):
    """One EcoTaxa project per row {title, bins}, listed in log/ecotaxa_parts.json; the ones created are kept even if
    EcoTaxa refuses a later one. Returns the error, or None."""
    import ecotaxa_api
    import upload_ecotaxa
    made, error = [], None
    for r in rows:
        try:
            made.append({"projid": ecotaxa_api.create_project(token, r["title"], clone_of), **r,
                         "copied_from": int(clone_of) if clone_of else None})
        except Exception as e:
            error = (f"EcoTaxa refused to create {r['title']!r} (your account may not be allowed to create projects): {e}"
                     + (f". The {len(made)} project(s) created before are kept." if made else ""))
            break
    if made:
        (root / "log").mkdir(exist_ok=True)
        (root / upload_ecotaxa.PARTS_JSON).write_text(json.dumps(made, indent=1), encoding="utf-8")
    return error


@st.cache_data(ttl=60, show_spinner="Checking the EcoTaxa projects…")
def deleted_projects(token, ids):
    """The ids of these EcoTaxa projects that EcoTaxa no longer knows (404); other errors (network) count as present."""
    import urllib.error
    import ecotaxa_api
    gone = []
    for i in ids:
        try:
            ecotaxa_api.project(token, i)
        except urllib.error.HTTPError as e:
            if e.code == 404:
                gone.append(i)
        except Exception:
            pass
    return gone


def copy_block(folder, token, parts, source):
    """Copy, into the EcoTaxa projects already made, the members, contact, taxonomy preset and sorting fields of another."""
    import ecotaxa_api
    import upload_ecotaxa
    done = st.session_state.pop(f"etx_copied_{folder}", None)  # (source, failures) of the copy just made
    with st.expander("Copy the members and settings of another EcoTaxa project into these projects", expanded=bool(done)):
        src = project_id_input("EcoTaxa project ID to copy from", f"etx_copy_{folder}", source,
                               help="The project ID in its address on the EcoTaxa site (…/prj/1234). Its managers, "
                               "annotators, viewers, contact, taxonomy preset and sorting fields replace those of the "
                               "projects above (you stay a manager); **their images and annotations are not touched**.")
        if src:
            try:
                p = ecotaxa_api.project(token, src)
                st.caption(f"**{src} · {p['title']}** · contact: {(p.get('contact') or {}).get('name', '')} · "
                           f"{len(p.get('init_classif_list') or [])} taxa in its preset")
            except Exception as e:
                st.warning(f"EcoTaxa project {src} not found, or your account cannot see it ({e}).")
                return
        if st.button(f"Copy into the {len(parts)} project{'s' if len(parts) > 1 else ''} above", disabled=not src):
            failed = []
            with st.spinner("Copying into each EcoTaxa project…", show_time=True):
                for part in parts:
                    try:
                        ecotaxa_api.copy_members(token, src, part["projid"])
                        part["copied_from"] = src
                    except Exception as e:
                        failed.append(f"{part['projid']}: " + ("not found (deleted in EcoTaxa?)" if getattr(e, "code", None) == 404
                                                              else str(e)))
            (folder / upload_ecotaxa.PARTS_JSON).write_text(json.dumps(parts, indent=1), encoding="utf-8")
            st.session_state[f"etx_copied_{folder}"] = (src, failed)
            st.rerun()  # the table above shows the new "copied from"
        if done:
            src, failed = done
            if failed:
                st.error("Not copied into " + "; ".join(failed) + ". If these projects were deleted in EcoTaxa, click **Forget "
                         "these projects** above, then create them again.")
            else:
                st.success(f"Copied from EcoTaxa project {src} into the {len(parts)} projects.")


def parts_proposal(root, token, zips):
    """Proposes the EcoTaxa projects for these zips, split below a number of objects (a bin is never cut), with titles
    to edit, and creates them in one go."""
    import ecotaxa_api
    stats = project.load_stats(str(root))
    bins = sorted({m.group() for z in zips if (m := project.BIN_RE.search(z))})
    objects = {b: int(float(stats.get(b, {}).get("rois") or 0)) for b in bins}
    unknown = sum(1 for b in bins if not objects[b])
    c1, c2 = st.columns(2)
    base = c1.text_input("Title (the part number is added when split)",
                         root.name.replace("_", " "), key=f"etx_base_{root}")
    most = c2.number_input("Most images per EcoTaxa project", 10_000, ecotaxa_api.MAX_OBJECTS, ecotaxa_api.MAX_OBJECTS, 100_000,
                           key=f"etx_max_{root}", help="With more images, prediction and annotation get very slow on the "
                           "EcoTaxa server: the bins are split, in time order, into parts below this number. A bin (one "
                           "EcoTaxa sample) is never split over two projects. 1,000,000 at most.")
    split = ecotaxa_api.split_bins(objects, int(most))
    titles = ecotaxa_api.part_titles(base.strip() or root.name, len(split))
    many = len(split) > 1
    st.markdown(f"{len(bins)} bins, about {sum(objects.values()):,} images → **{len(split)} EcoTaxa project"
                f"{'s' if many else ''}**" + (f" (number of images unknown for {unknown} bins: open step 2 first)" if unknown else ""))
    # outside the form: Enter in a number field of a form would submit it, and create the projects
    clone_of = project_id_input("Optional: EcoTaxa project ID to copy the settings and members from", f"etx_clone_{root}",
                                help="The project ID in its address on the EcoTaxa site (…/prj/1234), for example the "
                                "project of a previous cruise. The new projects get its taxonomy preset, sorting fields, "
                                "CNN network, members and contact; not its images, nor its prediction settings. Leave "
                                "empty for empty projects.")
    if clone_of:
        try:
            src = ecotaxa_api.project(token, int(clone_of))
            people = {role: ", ".join(m.get("name", "") for m in src.get(role) or [])
                      for role in ("managers", "annotators", "viewers")}
            contact = (src.get("contact") or {}).get("name")
            st.caption(f"Copied from EcoTaxa project **{int(clone_of)} · {src['title']}**: its taxonomy preset "
                       f"({len(src.get('init_classif_list') or [])} taxa), sorting fields, CNN network, members and contact as they are now"
                       + (f" · contact: {contact}" if contact else "")
                       + "".join(f" · {role}: {names}" for role, names in people.items() if names)
                       + ". To change them, open the new projects in EcoTaxa afterwards (Edit project settings).")
        except Exception as e:
            st.warning(f"EcoTaxa project {int(clone_of)} not found, or your account cannot see it ({e}).")
    with st.form(f"etx_parts_{root}", border=False):
        got = st.data_editor(
            pd.DataFrame([{"Title": t, "Bins": len(p), "From": p[0], "To": p[-1], "Images": sum(objects[b] for b in p)}
                          for t, p in zip(titles, split)]),
            hide_index=True, width="stretch", disabled=["Bins", "From", "To", "Images"],
            column_config={"Title": st.column_config.TextColumn(help="Click to change it")},
            key=f"etx_parts_table_{root}_{len(split)}_{base}")
        if st.form_submit_button(f"Create the {len(split)} EcoTaxa project{'s' if many else ''}", type="primary"):
            names = [str(t).strip() for t in got["Title"]]
            if not all(names) or len(set(names)) < len(names):
                st.error("Each project needs a title of its own.")
                return
            with st.spinner("Creating the projects in EcoTaxa…"):
                error = create_parts(root, token, [{"title": n, "bins": p} for n, p in zip(names, split)], clone_of)
            if error:
                st.session_state["etx_parts_error"] = error
            st.rerun()


@st.cache_data(ttl=300, show_spinner=False)
def expected_images(root):
    return {b: int(float(s.get("rois") or 0)) for b, s in project.load_stats(root).items()}


@st.cache_data(ttl=30, show_spinner=False)
def images_now(token, ids):
    """{project: (objects, set of bin names)} of each EcoTaxa project now ((None, None) if it cannot be read)."""
    import ecotaxa_api
    out = {}
    for i in ids:
        try:
            out[i] = (int(ecotaxa_api.project(token, i).get("objcount") or 0),
                      {s["orig_id"] for s in ecotaxa_api.samples(token, i)})
        except Exception:
            out[i] = (None, None)
    return out


def parts_table(root, token, parts):
    st.markdown(f"**Split into {len(parts)} EcoTaxa project{'s' if len(parts) > 1 else ''}** (a bin added later goes to "
                "the part of its time):")
    expected, now = expected_images(str(root)), images_now(token, tuple(p["projid"] for p in parts))
    def bins_now(p):
        there = now.get(p["projid"], (None, None))[1]
        if there is None:
            return None
        n = len(set(p["bins"]) & there)
        return f"✅ {n} (all)" if n == len(p["bins"]) else f"⏳ {n}"
    st.dataframe(pd.DataFrame([{"EcoTaxa project ID": p["projid"], "Title": p["title"], "Bins": len(p["bins"]),
                                "Bins in EcoTaxa now": bins_now(p),
                                "Images": sum(expected.get(b, 0) for b in p["bins"]),
                                "Images in EcoTaxa now": now.get(p["projid"], (None, None))[0],
                                "From": p["bins"][0], "To": p["bins"][-1],
                                "Members and settings copied from": str(p["copied_from"]) if p.get("copied_from")
                                else "none" if "copied_from" in p else "not recorded"} for p in parts]),
                 hide_index=True, width="stretch",
                 column_config={"EcoTaxa project ID": st.column_config.NumberColumn(format="%d"),
                                "Bins in EcoTaxa now": st.column_config.TextColumn(
                                    help="Bins of this part already a sample of the EcoTaxa project, read every 30 s; "
                                    "✅ all = this part is complete"),
                                "Images": st.column_config.NumberColumn(
                                    format="localized", help="Images (ROIs) of its bins in the raw data, when all are "
                                    "imported. The ROIs without blob are left out of the zips, so a complete project has "
                                    "fewer objects in EcoTaxa (about 1 % for PAP2025): look at Bins in EcoTaxa now to know if it is complete"),
                                "Images in EcoTaxa now": st.column_config.NumberColumn(
                                    format="localized", help="Objects of the EcoTaxa project now, read every 30 s"),
                                "Members and settings copied from": st.column_config.TextColumn(
                                    help="The EcoTaxa project whose members, contact, taxonomy preset and sorting "
                                    "fields were copied; 'not recorded' for projects created before 15 December 2026")})


with tab_upload:
    st.subheader("Where to upload",
                 help="Imports the zips into an EcoTaxa project, one bin after the other, with your EcoTaxa account (it "
                      "must be allowed to annotate or manage that project). Bins already in the EcoTaxa project, or in "
                      "another part of it (a project split in parts, \"… 1/4\", \"… 2/4\", is checked as a whole), are "
                      "left out.")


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
            st.warning(f"{project.plural_bins(len(status['errors']))} failed so far, see the list when it ends.")
        st.caption("You can close this tab: the run goes on while this computer is on.")
        st.button("Stop", key="stop_upload", on_click=common.stop_extraction, args=(status["pid"],))
        import upload_ecotaxa
        parts, token = upload_ecotaxa.read_parts(folder), ecotaxa_api.read_token()
        if parts and token:  # shown during the upload too (Amanda): the images arriving in each part
            parts_table(folder, token, parts)
        return
    if status and status["finished"]:
        msg = (f"Last upload to EcoTaxa project {status['ecotaxa_id']}: {project.plural_bins(status['done'] - len(status['errors']))} "
               f"{'imported or updated' if status.get('update') else 'imported'}, {status.get('skipped', 0)} already there, "
               f"finished {status['finished'].replace('T', ' ')}")
        corrupt = sorted({m.group() for e in status["errors"] if "corrupt zip" in e and (m := project.BIN_RE.search(e))})
        if corrupt:
            st.error(f"**{len(corrupt)} zip{'s are' if len(corrupt) > 1 else ' is'} corrupt** (cannot be read whole, so "
                     "not sent to EcoTaxa): make them again in the tab *1 · Package for EcoTaxa*, with *Bins: Chosen days or bins* = the bins below and "
                     "*Bins already done: Replace them*, then click **Upload to EcoTaxa** again (only the bins not yet "
                     "in EcoTaxa are sent).")
            st.code(" ".join(corrupt), language=None)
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
        st.info("No zip yet: make them in the tab *1 · Package for EcoTaxa* first.")
        return
    token = ecotaxa_api.read_token()
    if not token:
        st.info("Log in to EcoTaxa first (EcoTaxa statistics page).")
        st.page_link("app_pages/ecotaxa_api.py", label="Go to EcoTaxa statistics to log in", icon="🌐")
        return
    import upload_ecotaxa
    if st.session_state.get("etx_parts_error"):
        st.error(st.session_state.pop("etx_parts_error"))
    update_help = ("Imports again, in update mode, the bins already in EcoTaxa (into the project or part that holds them): "
                   "their metadata (TSV columns) are replaced, **their annotations (classification) are kept**. EcoTaxa does "
                   "NOT replace images this way: to replace images, delete those samples in EcoTaxa first, then upload "
                   "without this box.")
    parts = upload_ecotaxa.read_parts(folder)
    gone = deleted_projects(token, tuple(p["projid"] for p in parts)) if parts else []
    if parts and len(gone) == len(parts):
        # all deleted in EcoTaxa: forget them, so the page proposes to create them again
        os.replace(folder / upload_ecotaxa.PARTS_JSON, folder / (upload_ecotaxa.PARTS_JSON + ".old"))
        st.info(f"The {len(parts)} EcoTaxa projects created here ({', '.join(map(str, gone))}) no longer exist in "
                "EcoTaxa (deleted): create them again below.")
        parts = []
    elif gone:
        st.warning(f"EcoTaxa project(s) {', '.join(map(str, gone))} no longer exist in EcoTaxa (deleted?): their bins "
                   "cannot be imported. Click **Forget these projects**, then create them again.")
    try:
        last = int((folder / "log" / "ecotaxa_upload_project.txt").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        last = None
    where = st.radio("Upload into", ["An existing EcoTaxa project", "New EcoTaxa projects"], horizontal=True,
                     index=0 if last and not parts else 1, key=f"etx_where_{folder}",
                     help="New EcoTaxa projects are created here, split into parts if the cruise is large, empty or "
                     "with the members and settings of another project.")
    if where.startswith("New"):
        if not parts:
            parts_proposal(folder, token, zips)
            return
        parts_table(folder, token, parts)
        if st.button("Forget these projects", type="tertiary", icon="✖️",
                     help=f"To create other EcoTaxa projects: forgets this list ({upload_ecotaxa.PARTS_JSON}, kept as "
                     ".old); the EcoTaxa projects themselves are not touched."):
            os.replace(folder / upload_ecotaxa.PARTS_JSON, folder / (upload_ecotaxa.PARTS_JSON + ".old"))
            st.rerun()
        copied = {p.get("copied_from") for p in parts} - {None}
        copy_block(folder, token, parts, next(iter(copied)) if len(copied) == 1 else None)
        update = st.checkbox("Overwrite the metadata (**the annotations are not overwritten**)", key=f"etx_upd_{folder}",
                             help=update_help)
        st.markdown(f"**{len(zips)} zip{'s' if len(zips) != 1 else ''}** in `{make_ecotaxa.ZIP_DIR}/`, each into its project: "
                    + ("all are sent; for those already in EcoTaxa, the metadata are overwritten, **not the annotations**." if update
                       else "only the bins not yet in EcoTaxa are imported."))
        if st.button("Upload to EcoTaxa", type="primary"):
            start_upload(folder, None, update, len(zips))
            st.rerun()  # the whole page, so the panel refreshes itself every 5 s
        return
    ecotaxa_id = project_id_input("EcoTaxa project ID (the number in its address on the EcoTaxa site, …/prj/1234)",
                                  f"etx_id_{folder}", last, help="Your account must be allowed to annotate or manage it.")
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
    update = st.checkbox("Overwrite the metadata (**the annotations are not overwritten**)", key=f"etx_upd_{folder}",
                         help=update_help)
    st.markdown(f"**{len(zips)} zip{'s' if len(zips) != 1 else ''}** in `{make_ecotaxa.ZIP_DIR}/`: "
                + ("all are sent; for those already in EcoTaxa, the metadata are overwritten, **not the annotations**." if update else
                   "only the bins not yet in the EcoTaxa project are imported."))
    if st.button("Upload to EcoTaxa", type="primary"):
        start_upload(folder, int(ecotaxa_id), update, len(zips))
        st.rerun()  # the whole page, so the panel refreshes itself every 5 s


with tab_upload, st.container(key="job_panel_upload"):
    upload_panel()
