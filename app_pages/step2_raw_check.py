"""Step 2: check the raw data before the features. From the .adc and .hdr of each bin: image counts and volume
analysed, failed bins and gaps, and the instrument (ROIs and triggers, humidity, ROI positions)."""
import os

import pandas as pd
import streamlit as st

import common
import ui
import metadata
import project
import qc

st.header("2 · Raw data QC")
ui.protocol_link("step-2--raw-data-qc")
folder = common.current_project()
st.caption("Before extracting the features, look for the bins that failed: they can be moved out of `01_raw/` (e.g. to "
           "`Failed_acquisitions_rawdata`) so that no time is spent on them. Everything here comes from the `.adc` and "
           "`.hdr` files: particle concentration = ROIs / volume analysed (0.25 mL/min × (runTime − inhibitTime)); "
           "the position of each ROI in the camera field shows the stream of particles.")

bins = common.complete_bins(str(folder))
if not bins:
    st.info("No complete bin in `01_raw/` yet (step 1).")
    st.stop()
known = common.known_stats(folder)
todo = [b for b in bins if b not in known]
if todo and not st.session_state.get(f"count_{folder}"):
    st.info(f"{len(todo)} bin(s) are not read yet, or were read before the instrument values were added. This reads "
            "their `.adc` and `.hdr` files once (about 25 s per bin on a slow network drive), then the values are kept "
            "in `02_raw_qc/bins_values.csv`. The feature extraction also reads them.")
    if st.button("Read the raw data", type="primary"):
        st.session_state[f"count_{folder}"] = True
        st.rerun()
    st.stop()
if todo:
    import time
    bar, t0 = st.progress(0.0, text=f"Reading the raw data of {len(todo)} bin(s)…"), time.time()

    def show(done, total):
        elapsed = time.time() - t0
        bar.progress(done / total, text=f"Reading the raw data: {done} / {total} bins · "
                                        f"{elapsed / 60:.0f} min so far · {project.time_left(done, total, elapsed)}. "
                                        "Saved every 20 bins: if you leave the page, it goes on from there next time.")
    stats = project.bin_stats(str(folder), bins, progress=show)
    bar.empty()
    common.progress.clear()
else:
    stats = project.bin_stats(str(folder), bins)

discrete = project.is_discrete(str(folder))
bin_problems = project.check_bins(stats, metadata.bin_time, discrete)
qc_file = project.write_qc(str(folder), stats, bin_problems)  # for the EcoTaxa tables, step 5
last = project.last_report(str(folder), "bins_qc_report")
if not last or os.path.getmtime(qc_file) > os.path.getmtime(last[0]):  # a report for each new result, as make_figures.py
    metadata.write_report(str(folder / project.RAW_CHECK), bin_problems, len(bins), f"{project.RAW_CHECK}/bins_values.csv",
                          "bins_qc_report")
rows = project.qc_rows(stats, bin_problems, discrete)
LABELS = {"sample_qc_images": "ROIs", "sample_volume_analyzed_ml": "mL analysed",
          "sample_qc_syringe_volume_ml": "Syringe volume (mL)", "sample_qc_run_time_s": "Run time (s)",
          "sample_qc_images_per_trigger": "roiCount / triggerCount", "sample_qc_humidity_pct": "Humidity (%)"}
FLAG_COLOURS = {3: "background-color: rgba(235,104,52,.30)", 4: "background-color: rgba(200,40,40,.40)",
                9: "background-color: rgba(120,120,120,.15)"}
bad = [r for r in rows if r["sample_qc_flag"] in (3, 4)]
gaps = [p for p in bin_problems if p["check"] == "Gap in the sampling"]
if bad:
    st.warning(f"**{len(bad)} bad bin(s)** (flag 4) out of {len(rows)}. "
               "Failed acquisitions can be moved out of `01_raw/` before the features; then **Rescan**.")
else:
    st.success(f"No bin to look at among the {len(rows)} bins.")
show_all = st.toggle("Show every bin", value=not bad, key=f"qc_all_{folder}")
shown = rows if show_all else bad
if shown:
    table = pd.DataFrame([{"Bin": r["bin"], **{LABELS[c]: r[c] for _, c, _, _ in project.QC_COLUMNS},
                           "Flag": r["sample_qc_flag"], "Reasons": r["sample_qc_flag_causes"]} for r in shown])
    flags = pd.DataFrame([{LABELS[c]: r[c + "_flag"] for _, c, check, _ in project.QC_COLUMNS if check}
                          | {"Flag": r["sample_qc_flag"]} for r in shown])
    styled = table.style.apply(lambda col: [FLAG_COLOURS.get(f, "") for f in flags[col.name]]
                               if col.name in flags.columns else [""] * len(col), axis=0)
    st.dataframe(styled, width="stretch", hide_index=True,
                 column_config={"Reasons": st.column_config.TextColumn(width="large")})
st.caption("One row per bin, one column per value measured: **red** = bad (flag 4), grey = not checked (flag 9); "
           "*Flag* is the worst of the bin (1 = good). Only the run time and roiCount / triggerCount are checked, the "
           "other values have no flag (the NOC IFCB QC procedure is in development). Flags of the SeaDataNet L20 list "
           f"(managed by BODC): 1 good value, 4 bad value, 9 missing value. The checks with a flag are saved in `{project.RAW_CHECK}/{project.QC_CSV}` and put in the EcoTaxa tables "
           "(step 5) as sample columns (one bin = one EcoTaxa sample): the volume analysed, the run time "
           "(`sample_qc_run_time_s`), each flag (`…_flag`; images per trigger = `sample_roi_count` / `sample_trigger_count` of the "
           "same table, so its flag only), the worst flag (`sample_qc_flag`), the reasons (`sample_qc_flag_causes`) and the procedure, "
           "so that doubtful bins are known before the classification and can be filtered in EcoTaxa. The values "
           "without a flag are shown here only.")
if bin_problems:
    with st.expander(f"Why each bin is flagged ({len(bin_problems)} points, with the values of the cruise)"
                     + (f", and {len(gaps)} gap(s) in the sampling" if gaps else "")):
        st.dataframe(pd.DataFrame(bin_problems).drop(columns=["spreadsheet row", "hours"], errors="ignore"), width="stretch", hide_index=True,
                     column_config={"check": st.column_config.TextColumn("Check"), "bin": st.column_config.TextColumn("Bin"),
                                    "detail": st.column_config.TextColumn("Detail", width="large")})
with st.expander("What each check means"):
    st.markdown("""
Only the well-established checks, none of them compared with the rest of the cruise (a whole cruise with a problem
would look good). The NOC IFCB QC procedure, in development, will add more.

- **Incomplete run** (bad, flag 4): the run time is less than half the expected one. A 5 mL sample takes about
  1200 s; the expected time is scaled to the `SyringeSampleVolume` of the `.hdr`, or to its
  `altSyringeSampleVolume` when `sampleType` is Alternative (600 s for 5 mL, 300 s for 2.5 mL).
- **Few images per trigger** (bad, flag 4): `roiCount` / `triggerCount` of the `.hdr` under 0.85, i.e. more than
  15 % fewer ROIs than triggers, ROIs lost.
- **Gap in the sampling**: no bin for a long time (instrument stopped, or bins missing from `01_raw/`); not a flag, and
  not applicable to discrete samples (e.g. Niskin bottles analysed in batches): not checked when step 3
  was saved in discrete mode.
- The other values (ROIs, volume, humidity) are given without a flag, and the ROI x / ROI y plot below shows the
  flow of each bin. The cut images and the position and width of the stream are not shown: their calculation is not
  accurate yet (a long chain wider than the camera field counted as cut), to be worked out with the NOC IFCB QC
  procedure.""")

df, variables, _ = qc.frame(stats, None, bin_problems)
figures = qc.charts(df, variables, None)
HOW_TO_READ = ("Each point is a bin, against the time the IFCB analysed it. Only the bins flagged for a reason the figure "
               "shows are coloured, and the legend names the reason. Hover a point: *to check* lists every reason of the "
               "bin. Drag to pan, Shift + mouse wheel to zoom, double-click to reset.")
RUN = ["rois_per_ml", "roi_count", "triggers"]  # the values behind the sample_ columns of the .hdr in the EcoTaxa tables
names = [c for c, _, _ in variables]
groups = [("Run in the IFCB",
           "Concentration, ROIs and triggers. In the EcoTaxa tables (step 5): `sample_volume_analyzed_ml` (the volume "
           "analysed, from which the concentration is computed) and "
           "`sample_roi_count` and `sample_trigger_count` with `sample_qc_images_per_trigger_flag` (their ratio under 0.85: flag 4), summed up in `sample_qc_flag`, "
           "`sample_qc_flag_causes` (the procedure is in `process_qc_procedure`). The run time (`sample_qc_run_time_s`) is "
           "checked in the table above.", [c for c in names if c in RUN]),
          ("Humidity",
           "A value without a flag, shown here only, not in the EcoTaxa tables yet: once the NOC IFCB QC procedure sets "
           "its limits, it will be a check of the run, i.e. an `sample_qc_…` column with its flag.",
           [c for c in names if c not in RUN])]
groups = [g for g in groups if g[2]]
# One tab per subject, so that the page stays short (Amanda, 2026-12-09)
tabs = st.tabs(["🗺️ Map of the bins"] + [title for title, _, _ in groups] + ["Flow (ROI x / y)", "Table of values"])
with tabs[0]:
    saved_meta = common.metadata_rows(folder)
    if saved_meta:
        common.flag_map(qc.frame(stats, saved_meta, bin_problems + common.saved_metadata_problems(folder))[0])
    else:
        st.info("The IFCB records no position: the map of the bins appears once the metadata are saved (step 3).")
for tab, (title, where, cols) in zip(tabs[1:], groups):
    with tab:
        st.caption(where + " " + HOW_TO_READ)
        for i in range(0, len(cols), 2):
            for col, c in zip(st.columns(2), cols[i:i + 2]):
                col.altair_chart(figures[qc.figure_name(c, "time")][1], width="stretch")
with tabs[-2]:
    st.caption("ROI x against ROI y of every ROI of a bin, as the RoiXY graph of IFCBacquire and the plot of the IFCB "
               "dashboard. The ROIs should form one compact band: spread out, or moved, they point to a bad flow. A point "
               "is the top left corner of a ROI.")
    roi_bin = st.selectbox("Bin", bins, key=f"roi_bin_{folder}")
    frame_right = max(s.get("right_edge", 0) for s in stats.values())
    with st.spinner("Reading the .adc file (a few seconds on a network drive)…", show_time=True):
        rois = project.roi_positions(str(folder), roi_bin)
    if rois:
        st.altair_chart(qc.zoomable(qc.roi_chart(rois, frame_right)), width="stretch")
        st.caption(f"{len(rois)} ROIs")
with tabs[-1]:
    st.caption("The values of each bin, read from its `.adc` and `.hdr`.")
    st.dataframe(df, width="stretch", hide_index=True)
st.page_link(common.STEP_PAGES[3], label="Next: 3 · Sampling metadata and QC", icon="➡️")
