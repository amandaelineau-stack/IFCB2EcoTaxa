"""Pieces shared by the pages of the Process group (steps 1 to 6): the project chosen, cached scans of the network
drive, the background jobs and the progress of each step. The calculations are in project.py, metadata.py, qc.py."""
import json
import subprocess
import tempfile
from pathlib import Path

import pandas as pd
import streamlit as st

import metadata
import project

REPO = Path(__file__).resolve().parent.parent  # the repository
SCRIPTS = REPO / "scripts"  # the command line, started by the pages
MINUTES_PER_BIN = 2  # measured: ~2 min for a bin of ~5000 ROIs on one core
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0) | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
STEP_PAGES = {1: "app_pages/step1_project.py", 2: "app_pages/step2_raw_check.py", 3: "app_pages/step3_metadata.py",
              4: "app_pages/step4_features.py", 5: "app_pages/step5_ecotaxa.py", 6: "app_pages/step6_ifdo.py"}
STEP_TITLES = {1: "1 · Project", 2: "2 · Raw data QC", 3: "3 · Sampling metadata and QC", 4: "4 · Blobs and features extraction", 5: "5 · EcoTaxa tables and images", 6: "6 · iFDO compliant export"}
ICONS = {"done": "✅", "check": "⚠️", "todo": ":material/check_box_outline_blank:", "running": ":material/hourglass_top:"}


def plural_bins(n):
    return f"{n} bin{'s' if n != 1 else ''}"

# Reading a project on the network drive can take a minute: kept in memory, read again by rescan() or after 10 min
scan_project = st.cache_data(ttl=600, show_spinner="Reading the project folder (up to a minute on a network drive, this is normal)…")(project.scan_project)
bins_without_features = st.cache_data(ttl=600, show_spinner="Looking for the bins without features (up to a minute on a network drive)…")(
    project.bins_without_features)
_complete_bins = st.cache_data(ttl=600, show_spinner="Listing the bins (up to a minute on a network drive)…")(project.complete_bins)


def complete_bins(root):
    """The complete bins of 01_raw/, kept 10 min; an empty list is not kept (Y: disconnected: read again next time)."""
    bins = _complete_bins(root)
    if not bins:
        _complete_bins.clear()
    return bins


complete_bins.clear = _complete_bins.clear
bins_with_blobs = st.cache_data(ttl=600, show_spinner="Listing the blobs (up to a minute on a network drive)…")(project.bins_with_blobs)
latest_whoi_release = st.cache_data(ttl=24 * 3600, show_spinner=False)(project.latest_whoi_release)  # GitHub asked once a day


def whoi_release_notice():
    """Blue box when WHOI published an ifcb-features release newer than the installed one (Status page and step 4)"""
    installed, latest = project.whoi_version(), latest_whoi_release()
    if installed and latest and installed.split(" ")[0] != latest[0]:
        st.info(f"WHOI published ifcb-features **{latest[0]}** on {latest[1]} "
                f"([what changed](https://github.com/WHOIGit/ifcb-features/releases/tag/{latest[0]})); this app uses "
                f"{installed}. To use it, change the tag in `requirements.txt` and copy the new "
                "`extract_slim_features.py` into `whoi/`. Keep one version for all the bins of a cruise.")


def rescan():
    st.session_state["rescanned"] = True  # app.py shows a message once the project is read again
    scan_project.clear()
    bins_without_features.clear()
    complete_bins.clear()
    bins_with_blobs.clear()
    progress.clear()


def project_status(folder):
    if not folder:
        return False, "not chosen yet"
    if not folder.is_dir():
        return False, "folder not found"
    missing = [d for d in project.standard_dirs(str(folder)) if not (folder / d).is_dir()]
    if missing:
        return False, f"missing folder{'s' if len(missing) > 1 else ''}: {', '.join(missing)}"
    return True, ""  # the green tick says it: no text (Amanda, 2026-12-16)


LAST_PROJECT = Path.home() / ".ifcb_app_last_project.txt"


def chosen_project():
    """The project chosen in step 1 (Path), or None. Remembered on this computer: a new tab, a reloaded page or the
    app started again opens the last project, without going back to step 1."""
    p = st.session_state.get("project")
    try:
        last = LAST_PROJECT.read_text(encoding="utf-8").strip()
    except OSError:
        last = ""
    if not p and last:
        st.session_state["project"] = p = last
    if not (p and Path(p).is_dir()):
        return None
    # a project of the temporary folder is a test copy: remembering it replaced the user's project (Amanda, 2026-12-15)
    if p != last and not Path(p).resolve().is_relative_to(Path(tempfile.gettempdir()).resolve()):
        try:
            LAST_PROJECT.write_text(p, encoding="utf-8")
        except OSError:
            pass  # not remembered: only step 1 is asked again next time
    return Path(p)


def current_project():
    """Top of the pages of steps 2 to 5: the project chosen in step 1, or a link to step 1 and stop."""
    folder = chosen_project()
    if not folder:
        st.info("Choose or create the IFCB project first.")
        st.page_link(STEP_PAGES[1], label="Go to 1 · Project", icon="➡️")
        st.stop()
    c1, c2 = st.columns([5, 1], vertical_alignment="center")
    c1.caption(f"Project: **{folder.name}** · `{folder}`")
    c2.button("Rescan", on_click=rescan, width="stretch", help="Read the folders again, e.g. after copying new data")
    return folder


# ---------------------------------------------------------------- background jobs (features, EcoTaxa zips)
def extraction_status(root, job="features"):
    """Content of log/<job>_status.json (features or ecotaxa), with 'running' added; None if never run."""
    try:
        status = json.loads((Path(root) / "log" / f"{job}_status.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    status["running"] = not status["finished"] and pid_alive(status["pid"])
    return status


def mark_started(root, job, proc, total, **extra):
    """Write log/<job>_status.json as soon as the process is started: the script writes its own a few seconds later
    (after listing the folders, slow on Y:), and until then the page would read the last, finished run."""
    if proc is None:
        return
    from datetime import datetime
    status = {"pid": proc.pid, "started": datetime.now().isoformat(timespec="seconds"), "total": total, "done": 0,
              "errors": [], "finished": None, **extra}
    (Path(root) / "log" / f"{job}_status.json").write_text(json.dumps(status), encoding="utf-8")


def pid_alive(pid):
    out = subprocess.run(["tasklist", "/FI", f"PID eq {pid}", "/NH"], capture_output=True, text=True,
                         creationflags=NO_WINDOW).stdout
    return str(pid) in out


def stop_extraction(pid):
    subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"], capture_output=True, creationflags=NO_WINDOW)


def minutes(n_bins, workers):
    """A bin runs on one core only: the cores work in rounds."""
    return -(-n_bins // workers) * MINUTES_PER_BIN


def duration(minutes):
    return f"{minutes / 60:.1f} h" if minutes >= 90 else f"{max(1, round(minutes))} min"


def preparing(status):
    """Under the bar of a background job, while no bin is done yet: what it does (the bar alone at 0 looked stuck)."""
    if not status["done"]:
        from datetime import datetime
        s = round((datetime.now() - datetime.fromisoformat(status["started"])).total_seconds())
        st.info(f"⏳ Preparing ({s} s): reading the project on the drive, then the first bins. Up to a few minutes on a "
                "network drive, this is normal.")


def bin_choice(folder, key, todo, done_label, replace_labels=None):
    """Which bins to run (steps 4, 5 and 6), as three separate choices: all bins or chosen days/bins; bins already
    done (not in `todo`; `done_label` says what "done" means) skipped or replaced; bad bins of step 2 (flag 4) left
    out unless the box is checked (--include-bad). Returns (None, n, include_bad) for every bin not done yet (the
    script's default), else (names for --bins, which are done again even if done, n, include_bad).
    `replace_labels` = (title, skip, replace): another meaning of the second choice (step 5, tables inside the zips:
    only the tables that changed, or all); the bins are then always those of `todo`; read the choice in
    st.session_state[f"{key}_replace_{folder}"]."""
    bins = complete_bins(str(folder))
    bad = set(project.bad_bins(str(folder)))
    c1, c2 = st.columns(2)
    which = c1.radio("Bins", ["all", "chosen"], key=f"{key}_mode_{folder}",
                     format_func=lambda m: f"All bins ({len(bins)})" if m == "all" else "Chosen days or bins")
    title, skip_text, replace_text = replace_labels or (
        f"Bins already done ({done_label})", f"Skip them ({len(set(bins) - set(todo) - bad)})", "Replace them (overwrite)")
    replace = c2.radio(title, ["skip", "replace"], key=f"{key}_replace_{folder}",
                       format_func=lambda m: skip_text if m == "skip" else replace_text) == "replace"
    if replace_labels:
        replace = False  # the bins to run are those of `todo` either way
    if which == "all":
        chosen = bins
    else:
        per_day = {}
        for b in bins:
            per_day[b[:9]] = per_day.get(b[:9], 0) + 1
        d1, d2 = st.columns(2)
        days = d1.multiselect("Days", list(per_day), key=f"{key}_days_{folder}",
                              format_func=lambda d: f"{d} ({per_day[d]} bins)")
        picked = d2.multiselect("Bins", [b for b in bins if b[:9] not in days], key=f"{key}_bins_{folder}")
        chosen = [b for b in bins if b[:9] in days or b in picked]
    include = st.checkbox(f"Include the bad bins ({len(bad)} with flag 4 in the raw data QC)", value=False,
                          key=f"{key}_bad_{folder}", disabled=not bad,
                          help="Bins flagged bad in step 2 (incomplete run, images lost) are not processed by default: "
                               "see the table of step 2 for their reasons.")
    if not replace:
        chosen = [b for b in chosen if b in set(todo)]
    n = len([b for b in chosen if include or b not in bad])
    if which == "all" and not replace:
        return None, n, include
    return compact(chosen, bins), n, include


def compact(chosen, bins):
    """`chosen` for --bins, with a whole day written DYYYYMMDD: 1400 bin names are too long for a Windows command line."""
    chosen = set(chosen)
    days = {}
    for b in bins:
        days.setdefault(b[:9], []).append(b)
    return [n for d, day in days.items()
            for n in ([d] if all(b in chosen for b in day) else [b for b in day if b in chosen])]


# ---------------------------------------------------------------- what the steps know of each other
def known_stats(root):
    """Bins counted in 02_raw_qc/bins_values.csv with every value (the others need their .adc read, step 2)."""
    return {b: s for b, s in project.load_stats(str(root)).items() if project.stats_complete(s)}


def metadata_rows(root):
    path = project.metadata_csv(str(root))
    return pd.read_csv(path, dtype=str, keep_default_na=False).to_dict("records") if path else None


def saved_metadata_problems(root):
    """The points of the last sampling metadata QC (the report written with the metadata file of step 3)."""
    report = project.last_report(str(root), "sampling_metadata_qc_report")
    return metadata.read_report(report[0]) if report and metadata_rows(root) is not None else []


def flag_map(df):
    """The map of steps 2 and 3 on a real background map (zoom with the mouse wheel), one point per bin coloured by
    qc.map_status (red bad run, orange metadata to check, blue nothing to report), the reasons on hover; then a line
    with the numbers of bins. The PNG of 04_sampling_metadata_qc/figures/ is qc.position_map (a fixed map).
    The map is the JSON of st.map (a pydeck layer of our own drew huge discs, 2026-11-26), made pickable and given the
    bin, status and reasons, inside a pydeck Deck that carries the tooltip: st.pydeck_chart only calls its to_json()."""
    import pydeck as pdk
    from streamlit.elements import map as st_map

    import qc
    _, counts = qc.position_map(df)  # the numbers, with the bins without a position
    if not {"object_lat", "object_lon"} <= set(df.columns):
        return
    pos = df.assign(status=qc.map_status(df)).dropna(subset=["object_lat", "object_lon"])
    if pos.empty:
        return
    rgb = {s: [int(c[i:i + 2], 16) for i in (1, 3, 5)] + [255] for s, c in qc.STATUSES}
    pos = pos.assign(lat=pos["object_lat"].round(4), lon=pos["object_lon"].round(4), color=pos["status"].map(rgb),
                     reasons=pos["to check"].fillna("") if "to check" in pos.columns else "",
                     top=(pos["status"] != "nothing to report").astype(int)).sort_values("top")  # flagged on top
    span_km = 111 * max(pos["lon"].max() - pos["lon"].min(), pos["lat"].max() - pos["lat"].min(), 0.01)
    # metres: a point is about 1/250 of the cruise wide (st.map keeps at least 3 pixels)
    spec = json.loads(st_map.to_deckgl_json(pos[["lat", "lon"]].assign(color="#000000"), "lat", "lon",
                                            span_km * 1000 / 250, "color", None))
    layer = spec["layers"][0]
    layer["data"] = pos[["bin", "lat", "lon", "status", "reasons", "color"]].to_dict("records")
    layer["getFillColor"], layer["pickable"] = "@@=color", True
    deck = pdk.Deck(tooltip={"html": "<b>{bin}</b><br/>{status}<br/>lat {lat}, lon {lon}<br/>{reasons}"})
    deck.to_json = lambda: json.dumps(spec)
    st.pydeck_chart(deck)
    st.caption(" · ".join(f"{s}: {n}" for s, n in counts.items()) + ". 🔴 bad run of the raw data QC (flag 4) · "
               "🟠 metadata missing or out of range (`sample_metadata_flag` 9 or 3), or a position to check · 🔵 nothing "
               "to report. Mouse wheel to zoom, drag to move, hover a point for its reasons. The positions come from "
               "the metadata of step 3 (the columns chosen there, e.g. lat_corrected): the IFCB records none.")


def flagged_bins(root):
    """{bin: [reasons]} of the last sampling metadata QC and of the bin checks: what is still to check before EcoTaxa."""
    stats = known_stats(root)
    problems = saved_metadata_problems(root) + (project.check_bins(stats, metadata.bin_time, project.is_discrete(str(root))) if stats else [])
    out = {}
    for p in problems:
        if p["bin"] and p["check"] != "Gap in the sampling":
            out.setdefault(p["bin"], []).append(f"{p['check']}: {p['detail']}")
    return out


def _progress(folder):
    """{step: (state, text)} with state in ICONS: shown in the menu and on the page of step 1. From the cached scan
    of the project (one listing of each folder): the menu is drawn on every page."""
    s = scan_project(str(folder))
    days = list(s["days"].values())
    n_bins = sum(d["complete_bins"] for d in days)
    n_all = sum(d["bins"] for d in days)
    n_feat = sum(d["features"] for d in days)
    n_zip = sum(d["ecotaxa_zips"] for d in days)
    out = {1: ("done", f"{plural_bins(n_bins).replace('bin', 'complete bin')} in 01_raw/" + (f", {n_all - n_bins} incomplete" if n_all > n_bins else ""))
           if n_bins else ("todo", "no IFCB bin in 01_raw/ yet")}
    if not n_bins:
        return out
    stats = known_stats(folder)
    counted = sum(1 for b in complete_bins(str(folder)) if b in stats)
    if counted < n_bins:
        out[2] = ("todo", f"{plural_bins(n_bins - counted)} not checked yet")
    else:
        n = len({p["bin"] for p in project.check_bins(stats, metadata.bin_time, project.is_discrete(str(folder))) if p["check"] != "Gap in the sampling"})
        out[2] = ("check", f"{plural_bins(n)} to look at") if n else ("done", "no bin to look at")
    feat = extraction_status(folder)
    bad = set(project.bad_bins(str(folder)))  # not processed by default: they do not keep a step from being done
    left = sum(1 for b in bins_without_features(str(folder)) if b not in bad)
    if feat and feat.get("running"):
        out[4] = ("running", f"running: {feat['done']} / {plural_bins(feat['total'])}")
    elif left:
        out[4] = ("todo", f"{plural_bins(left)} without features")
    elif feat and feat.get("errors"):
        out[4] = ("check", f"{plural_bins(len(feat['errors']))} failed in the last run")
    else:
        out[4] = ("done", "every bin has its features")
    if metadata_rows(folder) is None:
        out[3] = ("todo", "no metadata saved yet")
    else:
        n = len({p["bin"] for p in saved_metadata_problems(folder) if p["bin"]})
        out[3] = ("check", f"{plural_bins(n)} with a point to check") if n else ("done", "metadata saved, no point to check")
    eco = extraction_status(folder, "ecotaxa")
    upload = extraction_status(folder, "ecotaxa_upload")
    if eco and eco.get("running"):
        out[5] = ("running", f"running: {eco['done']} / {plural_bins(eco['total'])}")
    elif upload and upload.get("running"):  # the upload to EcoTaxa is part of step 5 too (Amanda)
        out[5] = ("running", f"uploading to EcoTaxa: {upload['done']} / {plural_bins(upload['total'])}")
    elif n_zip < n_bins - len(bad):  # done when every bin but the bad ones has its zip
        # shortcut: counts, not which bins have a zip; a bad bin made into a zip hides a good bin without one
        out[5] = ("todo", f"{plural_bins(n_bins - len(bad) - n_zip)} without a zip"
                  + (f" ({n_feat - n_zip} ready: features done)" if n_feat > n_zip else ""))
    elif eco and eco.get("errors"):
        out[5] = ("check", f"{plural_bins(len(eco['errors']))} failed in the last run")
    else:
        out[5] = ("done", f"{n_zip} zip{'s' if n_zip != 1 else ''}")
    # 6 · iFDO compliant export (last step of the pipeline since 2026-12-14, Amanda): a reference file per good bin, then the iFDO sheet
    ifdo_dir = Path(folder) / project.ifdo_dir(str(folder))
    refs = {p.stem for p in (ifdo_dir / "refs").glob("*.json")}
    left = sum(1 for b in complete_bins(str(folder)) if b not in bad and b not in refs)
    run = extraction_status(folder, "ifdo")
    if run and run.get("running"):
        out[6] = ("running", f"running: {run['done']} / {plural_bins(run['total'])}")
    elif left:
        out[6] = ("todo", f"{plural_bins(left)} without an iFDO reference file")
    elif run and run.get("errors"):
        out[6] = ("check", f"{plural_bins(len(run['errors']))} failed in the last run")
    elif not any(ifdo_dir.glob("*ifdo_metadata_*.xlsx")):  # bodc_ifdo_metadata_ before 2026-12-17
        out[6] = ("todo", "iFDO spreadsheet not written yet")
    else:
        out[6] = ("done", "reference files and iFDO spreadsheet written")
    return out


progress = st.cache_data(ttl=20, show_spinner=False)(_progress)


def states(folder):
    """progress(), plus a run started from step 4, 5 or 6 in this session: shown at once (the cached progress can be
    20 s old), and its end too, even when the page of the step is not open (its progress panel refreshes on its own,
    not the menu)."""
    out = dict(progress(folder))
    for job, step, flag in (("features", 4, "extraction_started"), ("ecotaxa", 5, "ecotaxa_started"),
                            ("ifdo", 6, "ifdo_started")):
        if st.session_state.get(flag):
            run = extraction_status(folder, job)
            if run is None or not run.get("finished"):
                out[step] = ("running", f"running: {run['done']} / {plural_bins(run['total'])}" if run else "starting")
            else:
                st.session_state.pop(flag)
                progress.clear()
                return states(folder)
    return out
