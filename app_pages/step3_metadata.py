"""Step 3: the sample metadata (spreadsheet → EcoTaxa columns of metadata_columns.csv), their checks, and the map and
figures of the environmental values, before the EcoTaxa tables. The figures are saved as PNG in 04_sampling_metadata_qc/figures/."""
import os
import re
import sys
from pathlib import Path

import pandas as pd
import streamlit as st

import common
import ecotaxa
import metadata
import project
import qc
import ui

st.header("3 · Sampling metadata and QC")
folder = common.current_project()


def browse_file(key):
    """File dialog for the spreadsheet of the sample metadata."""
    if sys.platform == "darwin":
        path = ui.mac_choose("file", st.session_state.get(key) or folder / project.METADATA,
                             "Choose the spreadsheet of the sample metadata")
        if path:
            st.session_state[key] = str(Path(path))
        return
    import tkinter as tk
    from tkinter import filedialog
    root = tk.Tk()
    root.withdraw()
    root.wm_attributes("-topmost", 1)
    start = st.session_state.get(key) or str(folder / project.METADATA)
    path = filedialog.askopenfilename(initialdir=str(Path(start).parent) if Path(start).is_file() else start,
                                      parent=root, title="Choose the spreadsheet of the sample metadata",
                                      filetypes=[("Spreadsheets", "*.csv *.xlsx *.xlsm"), ("All files", "*.*")])
    root.destroy()
    if path:
        st.session_state[key] = str(Path(path))


@st.cache_data(show_spinner="Reading the spreadsheet…")
def read_sheet(path, sheet, mtime):  # mtime: read again when the file changes
    return metadata.read_spreadsheet(path, sheet)


@st.cache_data
def sheet_names(path, mtime):
    return pd.ExcelFile(path).sheet_names


ui.protocol_link("step-3--sampling-metadata-and-qc")

TYPES = {"f": "number [f]", "t": "text [t]"}
YELLOW = "background-color: #fff3b0"
PREVIEW = 200  # rows of the preview
EMPTY, NA, FLAGGED = "background-color: #fde2e1", "background-color: #eeeeee", "background-color: rgba(235,104,52,.35)"


def edit_list():
    """The list of EcoTaxa columns shared by every project: at the bottom of the page, apart from this project."""
    st.divider()
    with st.expander("⚙️ Shared list of EcoTaxa columns (all the projects)"):
        st.caption('**+** adds a row, the bin icon deletes the ticked rows, double-click a cell to change it; then **Save the list**.', help=f"The list shared by every project (`{Path(metadata.FIELDS_CSV).name}` of the app). In the toolbar of "
                   "the table (top right): **+** adds a row, the **bin** deletes the rows selected with the boxes on their "
                   "left; double-click a cell to change it. Then **Save the list**. Several EcoTaxa columns of one field are "
                   "separated by `;`. A removed field is no longer proposed; metadata already saved keep it until step 3 is "
                   "saved again. Latitude, longitude and depth cannot be removed.")
        list_mtime = Path(metadata.FIELDS_CSV).stat().st_mtime
        list_edited = st.data_editor(
            pd.DataFrame(metadata.load_fields(), columns=metadata.FIELD_KEYS), hide_index=True, width="stretch",
            num_rows="dynamic", key=f"fields_list_{list_mtime}",
            column_config={"field": st.column_config.TextColumn("Field", help="Lower-case letters, digits and _, e.g. oxygen"),
                           "ecotaxa_columns": st.column_config.TextColumn(
                               "EcoTaxa columns", help="Start with sample_ (or object_, acq_, process_), e.g. sample_oxygen_umol_kg"),
                           "type": st.column_config.SelectboxColumn("Type", options=["f", "t"], help="f = number, t = text"),
                           "unit": st.column_config.TextColumn("Unit"),
                           "default": st.column_config.TextColumn("If empty", help="Value used when the spreadsheet has none"),
                           "min": st.column_config.TextColumn("Lowest expected", help="Values outside the range are listed in the checks"),
                           "max": st.column_config.TextColumn("Highest expected"),
                           "description": st.column_config.TextColumn("Description")})
        if st.button("Save the list"):
            try:
                metadata.save_fields(list_edited.to_dict("records"))
            except ValueError as e:
                st.error("Nothing saved: " + str(e))
            else:
                st.session_state["table_message"] = "The list of EcoTaxa columns is saved."
                st.rerun()


meta_dir = folder / project.METADATA
saved = metadata.read_choices(meta_dir)
if st.session_state.get("meta_project") != str(folder):  # another project: show its own spreadsheet
    st.session_state["meta_project"] = str(folder)
    st.session_state["meta_file"] = project.metadata_csv(str(folder)) or saved.get("source_file", "")  # the one to correct
sheet_path = Path(st.session_state["meta_file"]) if st.session_state.get("meta_file") else None
ok = bool(sheet_path and sheet_path.is_file())
meta_rows, meta_problems = common.metadata_rows(folder), common.saved_metadata_problems(folder)
preview_saved = True  # the saved metadata, until a spreadsheet is read below
if st.session_state.get("table_message"):
    st.success(st.session_state.pop("table_message"))

# ======================================== A · the spreadsheet (source, read only)
box_a = st.container(border=True)
with box_a:
    st.subheader("A · Your spreadsheet")
    st.caption('One row per bin (CSV or Excel).', help="One row per bin (CSV or Excel). At the first Save it goes, never changed, to "
               f"`03_metadata/{metadata.ARCHIVE_DIR}/<name>_original_<date-time UTC>` (one per project). The Save writes "
               "`metadata_for_ecotaxa_<date-time>.csv`: used by the EcoTaxa tables AND the one to correct (open it in Excel, "
               f"then Save again: its columns already have the EcoTaxa names). The older ones go to `{metadata.ARCHIVE_DIR}/`.")
    c1, c2 = st.columns([5, 1], vertical_alignment="bottom")
    c1.text_input(f":green[✅ **Metadata spreadsheet** · found]" if ok else ":red[⚠️ **Metadata spreadsheet** · "
                  + ("file not found]" if sheet_path else "not chosen yet]"), key="meta_file",
                  help="One row per bin, with a column holding the bin name (e.g. D20250810T164958_IFCB225)")
    c2.button("Browse…", key="b_meta_file", on_click=browse_file, args=("meta_file",), width="stretch")
    if ok:
        used = saved.get("source_file") == str(sheet_path) or project.metadata_csv(str(folder)) == str(sheet_path)
        original = sorted(f"{metadata.ARCHIVE_DIR}/{p.name}" for p in (meta_dir / metadata.ARCHIVE_DIR).glob("*_original*"))
        st.markdown(f"📄 **Read now: `{sheet_path.name}`** · "
                    + ("the version used for the current EcoTaxa metadata (last Save)" if used else
                       "not saved yet: **Save** (block E) makes it the version used")
                    + (f" · original kept: `{'`, `'.join(original)}`" if original else ""))
    if saved:
        st.caption(f"Metadata last saved {saved['written'].replace('T', ' ')}: "
                   f"`03_metadata/{Path(project.metadata_csv(str(folder)) or '').name}` ({len(saved['columns'])} columns).")
    if ok:
        mtime = sheet_path.stat().st_mtime
        sheet = None
        if sheet_path.suffix.lower() != ".csv":
            sheet = st.selectbox("Sheet", sheet_names(str(sheet_path), mtime))
        rows, columns = read_sheet(str(sheet_path), sheet, mtime)
        with st.expander(f"👁 Look at the spreadsheet: {len(rows)} rows, {len(columns)} columns (the first 50 rows)"):
            st.dataframe(pd.DataFrame(rows[:50], columns=columns).astype(str), width="stretch", hide_index=True)

        same_file = saved.get("source_file") == str(sheet_path)  # the choices saved apply to that spreadsheet only
        bin_guess = saved.get("bin_column") if same_file else metadata.guess_bin_column(columns, rows)
        bin_column = st.selectbox("Column with the bin name", columns,
                                  index=columns.index(bin_guess) if bin_guess in columns else 0,
                                  help="Links each row to the images of that bin")
        mode = project.sampling_mode(str(folder))  # a basic information of the project, chosen in step 1
        mc1, mc2 = st.columns([4, 1], vertical_alignment="center")
        mc1.markdown(f"Sampling: **{metadata.MODES[mode]}** (set in step 1, for the whole project)")
        mc2.page_link(common.STEP_PAGES[1], label="Change it", icon="✏️")

@st.cache_data(ttl=600, show_spinner=False)
def table_metadata(root):
    """(table read, {metadata column: type}) of one EcoTaxa table of a project, or None."""
    h = ecotaxa.first_table_header(root)
    return (h["file"], ecotaxa.metadata_types(h)) if h else None


# not an st.fragment: during the rerun of the page Streamlit dropped or moved its elements (Amanda saw Compare twice)
def compare_tables(out_columns):
    """Block D: the metadata columns of the preview against one EcoTaxa table of this project and of other projects."""
    with st.expander("🔎 Compare with other EcoTaxa tables: same column names and types?"):
        st.caption("Names and [f]/[t] of the metadata columns of this preview against one EcoTaxa table of each project.",
                   help="This project (tables already made in step 5) and the projects of the folder below (or that "
                        "project itself). Only the first two rows of a table are read. A column missing or of another type "
                        "makes the projects harder to compare or merge in EcoTaxa: use the same spreadsheet column names "
                        "in block B, or rename the column in the shared list.")
        st.session_state.setdefault("compare_dir", str(folder.parent))
        other_dir = ui.folder_input("Other projects: a folder of projects, or one project", "compare_dir",
                                    "Each sub-folder named ifcb_… is read as a project (e.g. Y:\\); a folder named "
                                    "ifcb_… is read as one project")
        if st.button("Compare", key="compare_go"):
            if other_dir and other_dir.is_dir() and other_dir.name.lower().startswith("ifcb"):
                others = [other_dir]
            elif other_dir and other_dir.is_dir():
                others = sorted(p for p in other_dir.iterdir() if p.is_dir() and p.name.lower().startswith("ifcb"))
            else:
                others = []
                st.warning("Folder not found: only this project is compared.")
            subs = [folder] + [p for p in others if os.path.normcase(str(p)) != os.path.normcase(str(folder))]
            bar = st.progress(0.0)
            found, none = {}, []
            for i, p in enumerate(subs):
                bar.progress(i / len(subs), text=f"Reading one EcoTaxa table of {p.name} ({i + 1} / {len(subs)}), "
                                                 "a few seconds per project on a network drive…")
                got = table_metadata(str(p))
                name = p.name + (" (this project)" if p == folder else "")
                if got:
                    found[name] = got
                else:
                    none.append(p.name)
            bar.empty()
            st.session_state["compare_result"] = (found, none)
        result = st.session_state.get("compare_result")
        if not result:
            return
        found, none = result
        if not found:
            st.info("No EcoTaxa table found yet: nothing to compare with.")
        else:
            here = {c: t for c, t in out_columns.items() if c != "bin"}
            rows, diffs = ecotaxa.compare_metadata(here, {n: cols for n, (_, cols) in found.items()})
            st.dataframe(pd.DataFrame([{"Project": n, "Table read": f, "Metadata columns": len(cols),
                                        "Differences with this preview": "✅ none" if not diffs[n] else diffs[n]}
                                       for n, (f, cols) in found.items()]), width="stretch", hide_index=True)
            if rows:
                st.markdown("**Columns that differ** (— = absent; [f] number, [t] text):")
                st.dataframe(pd.DataFrame(rows).style.map(lambda v: EMPTY if v == "—" else ""), width="stretch",
                             hide_index=True)
            else:
                st.success("Same metadata columns and types in every table read.")
        if none:
            st.caption("No EcoTaxa table in: " + ", ".join(none))


def shown(cols):
    """sample_lat (+ object_lat): the sample_ column first, its object_ copy after (same value)."""
    cols = cols.split(";")
    main = [c for c in cols if not c.startswith("object_")] or cols
    copies = [c for c in cols if c not in main]
    return ", ".join(main) + (f" (+ {', '.join(copies)}, same value)" if copies else "")


if ok:
    fields = metadata.fields_for(mode)
    old = saved.get("mapping", {}) if same_file else {}
    # The choices made in the three tabs of block B, per spreadsheet, until the metadata are saved:
    # field -> column ("" = left out; one column per field) and field -> value if empty
    chosen = st.session_state.setdefault("chosen_sources", {}).setdefault(str(sheet_path), {})
    chosen_defaults = st.session_state.setdefault("chosen_defaults", {}).setdefault(str(sheet_path), {})
    sources = {f["field"]: chosen[f["field"]] if f["field"] in chosen else
               old.get(f["field"], {}).get("source", metadata.guess_source(f, columns) or "") or "" for f in fields}
    defaults = {f["field"]: chosen_defaults.get(f["field"], old.get(f["field"], {}).get("default", f["default"])) for f in fields}
    # A spreadsheet column named like a column a used field already fills (object_lat while latitude comes from
    # sample_lat) is a copy: left out, not proposed (Amanda, 2026-12-14: sample_ and object_ get the same value)
    copies = {c for f in fields if sources[f["field"]] in columns for c in f["ecotaxa_columns"].split(";")} - set(sources.values())
    copies |= set(metadata.BIN_COLUMNS) | set(metadata.FLAG_COLUMNS) | set(metadata.SAMPLING_COLUMNS)  # computed by the app
    copied = [c for c in columns if str(c).strip().lower() in copies]
    new, discrete = metadata.discrete_columns(metadata.new_columns(columns, rows, bin_column, set(sources.values()) | set(copied)),
                                              rows, mode)
    if copied:
        box_a.caption("Left out: " + ", ".join(f"`{c}`" for c in copied) + ". The position and depth chosen in block B fill both "
                      "the `sample_` and the `object_` columns, always with the same value; the date, time, flag and sampling type "
                      "columns are computed by the app.")
    if discrete:
        box_a.info("Continuous sampling: these columns of discrete samples are left out: "
                   + ", ".join(f"`{c}`" for c in discrete) + ". Choose *Discrete sampling* if the project is Niskin or net samples.")
    state = hash((tuple(new), tuple(sources.items()), tuple(defaults.items()), Path(metadata.FIELDS_CSV).stat().st_mtime))
    used = [f for f in fields if sources[f["field"]]]
    missing = [f for f in fields if not sources[f["field"]]]

    # ======================================== B · spreadsheet columns -> EcoTaxa columns (settings)
    with st.container(border=True):
        st.subheader("B · Match the columns: spreadsheet → EcoTaxa",
                     help="Settings, not data: which EcoTaxa columns each column of your spreadsheet fills. The EcoTaxa "
                          "names come from one list shared by all the projects, so every cruise gets the same columns. One "
                          "tab at a time, each with its button; nothing is written before **Save** in block E.")
        competing = metadata.competing_columns(new, rows, fields, sources)
        if competing:
            by = {g["field"]: g["ecotaxa_columns"] for g in fields}
            st.warning("**Several columns of the spreadsheet for the same EcoTaxa column**: only one goes to the EcoTaxa "
                       "tables. Check that the one used is the right one (e.g. the corrected values), else tick the other "
                       "in the tab *To add*.\n" + "\n".join(
                           f"- `{by[f].replace(';', '`, `')}`: **{cols[0]}** used; also " + ", ".join(f"`{c}`" for c in cols[1:])
                           for f, cols in competing.items()))
        tab_new, tab_used, tab_missing = st.tabs([f"➕ To add ({len(new)})", f"✅ Used ({len(used)})",
                                                  f"∅ Not in the spreadsheet ({len(missing)})"])

        with tab_new:  # columns of the spreadsheet not used yet: map them, then validate
            st.markdown("**Columns of your spreadsheet not used yet**: tick **Use**, then **Use the ticked columns**",
                        help="Not in the EcoTaxa tables for now. For each column the closest field of the list is proposed "
                             "first (e.g. `sal_corrected` → `sample_salinity_pss`, in place of the column it uses now); "
                             "otherwise a new EcoTaxa column (`sample_…`): correct its name, type and unit if needed. "
                             "Unticked columns stay out of the EcoTaxa tables.")
            if new:
                proposals = [metadata.propose_field(c, rows, fields) for c in new]
                unused = pd.DataFrame([{
                    "Spreadsheet column": c,
                    "EcoTaxa columns": p["ecotaxa_column"].replace(";", ", "),
                    "Proposed": (f"in the list, instead of {sources[p['field']]}" if sources.get(p["field"]) else "in the list")
                                if p["existing"] else "new EcoTaxa column",
                    "Type": TYPES[p["type"]], "Unit": p["unit"], "Use": False} for c, p in zip(new, proposals)])
                with st.form(f"unused_{state}"):
                    got = st.data_editor(unused.style.apply(lambda col: [YELLOW] * len(col), subset=["Spreadsheet column", "Proposed"]),
                                         hide_index=True, width="stretch", disabled=["Spreadsheet column", "Proposed"], key="unused_table",
                                         column_config={"Type": st.column_config.SelectboxColumn(options=list(TYPES.values())),
                                                        "Use": st.column_config.CheckboxColumn(help="This column fills these EcoTaxa columns")})
                    if st.form_submit_button("Use the ticked columns", type="primary"):
                        done, errors = [], []
                        for r in got.to_dict("records"):
                            if not r["Use"]:
                                continue
                            column = r["Spreadsheet column"]
                            cols = ";".join(c.strip().lower() for c in re.split(r"[;,]", r["EcoTaxa columns"] or "") if c.strip())
                            same = [f["field"] for f in fields if f["ecotaxa_columns"] == cols]
                            if same:  # a field of the list: only its column changes (the one before goes back to To add)
                                name = same[0]
                            else:
                                name = cols.split(";")[0].split("_", 1)[-1]  # a new field is named after its column
                                try:
                                    metadata.add_field(name, cols, "f" if r["Type"] == TYPES["f"] else "t", r["Unit"] or "",
                                                       description=column)
                                except ValueError as e:
                                    errors.append(f"`{column}`: {e}")
                                    continue
                            chosen[name] = column
                            done.append(f"`{column}` → `{cols.replace(';', '`, `')}`")
                        message = ("Used: " + "; ".join(done) + ". Save the metadata (block E) to keep it." if done else "")
                        if errors:
                            message += " Not used: " + "; ".join(errors)
                        st.session_state["table_message"] = message or "No column ticked."
                        st.rerun()
            else:
                st.caption("Every column of the spreadsheet is used (or holds the bin names).")

        with tab_used:  # columns used: check them, then validate
            st.markdown("**Columns of your spreadsheet used**: check them",
                        help="Each column fills these EcoTaxa columns. Choose another column if it is not the right one, "
                             "untick **Use** to leave it out (it goes back to *To add*), then **Apply the changes**.")
            used_table = pd.DataFrame([{
                "Spreadsheet column": sources[f["field"]], "EcoTaxa columns": shown(f["ecotaxa_columns"]),
                "Type": TYPES[f["type"]], "Unit": f["unit"], "If empty": defaults[f["field"]], "Use": True} for f in used],
                columns=["Spreadsheet column", "EcoTaxa columns", "Type", "Unit", "If empty", "Use"])
            with st.form(f"used_{state}"):
                got = st.data_editor(used_table, hide_index=True, width="stretch", disabled=["EcoTaxa columns", "Type", "Unit"], key="used_table",
                                     column_config={"Spreadsheet column": st.column_config.SelectboxColumn(options=columns),
                                                    "If empty": st.column_config.TextColumn(help="Used when the spreadsheet has no value")})
                if st.form_submit_button("Apply the changes"):
                    for f, r in zip(used, got.to_dict("records")):
                        chosen[f["field"]] = (r["Spreadsheet column"] or "") if r["Use"] else ""
                        chosen_defaults[f["field"]] = str(r["If empty"] or "")
                    st.session_state["table_message"] = "Changes applied. Save the metadata (block E) to keep them."
                    st.rerun()

        with tab_missing:  # fields of the list without a column in this spreadsheet: for information
            st.markdown("**EcoTaxa columns of the shared list that your spreadsheet does not have**: for information",
                        help="A column with a value **If empty** goes into the EcoTaxa tables with that value for every bin "
                             "(e.g. 5 m for the depth of the underway intake): ✅ in *In the EcoTaxa tables*. Without a value "
                             "it is left out of the tables. To add or remove EcoTaxa columns: **Shared list of EcoTaxa "
                             "columns**, at the bottom.")
            missing_table = pd.DataFrame([{
                "In the EcoTaxa tables": "✅" if defaults[f["field"]] or (mode == "continuous" and f.get("sampling")) else "—",
                "EcoTaxa columns": shown(f["ecotaxa_columns"]), "Type": TYPES[f["type"]], "Unit": f["unit"],
                "Description": f["description"], "If empty": defaults[f["field"]]} for f in missing],
                columns=["In the EcoTaxa tables", "EcoTaxa columns", "Type", "Unit", "Description", "If empty"])
            with st.form(f"missing_{state}"):
                got = st.data_editor(missing_table, hide_index=True, width="stretch", key="missing_table",
                                     disabled=["In the EcoTaxa tables", "EcoTaxa columns", "Type", "Unit", "Description"])
                if st.form_submit_button("Apply the values if empty"):
                    for f, r in zip(missing, got.to_dict("records")):
                        chosen_defaults[f["field"]] = str(r["If empty"] or "")
                    st.session_state["table_message"] = "Values if empty applied. Save the metadata (block E) to keep them."
                    st.rerun()

    mapping = {f["field"]: {"source": sources[f["field"]], "default": defaults[f["field"]]} for f in fields}
    bins = common.complete_bins(str(folder))
    out_columns, out, problems = metadata.build(rows, bin_column, mapping, bins, mode)
    if not out:
        named = sum(bool(project.BIN_RE.search(metadata.as_text(r.get(bin_column)))) for r in rows)
        st.error(f"**No bin of the spreadsheet matches a bin of this project.** Column with the bin name: "
                 f"`{bin_column}`, {named} of its {len(rows)} rows hold a bin name; the project has {len(bins)} complete "
                 "bins in `01_raw/`" + (" (is the drive reachable?)" if not bins else "")
                 + ". Check the column chosen in block A, and that the spreadsheet is the one of this project.")

    # ======================================== C · checks
    with st.container(border=True):
        st.subheader("C · Points to check and correct")
        if problems:
            summary = pd.Series([p["check"] for p in problems]).value_counts()
            st.warning("".join("**{}**{}{}  \n".format(*x.partition(":")) for x in project.metadata_flags(out))
                       + f"{len(problems)} point{'s' if len(problems) != 1 else ''} to check before the EcoTaxa tables, "
                       "one per line below: correct the spreadsheet, then choose it again.")
            st.dataframe(pd.DataFrame(problems), width="stretch", hide_index=True,
                         column_config={"check": st.column_config.TextColumn("Check", width="medium"),
                                        "detail": st.column_config.TextColumn("Detail", width="large")})
            if "Position jump" in summary:
                st.caption("Position jump: faster than a ship (> 20 knots) since the bin before. Often a typo in lat/lon, "
                           "a position copied from the next row, or Niskin samples without their Niskin date and time.")
            if "Repeated coordinate" in summary:
                st.caption("Repeated coordinate (continuous mode): the latitude or the longitude is exactly the one of the "
                           "bin before while the other changed, so one of the two was probably copied. Hover the orange "
                           "point on the map.")
        else:
            st.success("No problem found in the spreadsheet.")

    # ======================================== D · preview of what will be written, then save
    with st.container(border=True):
        st.subheader("D · Preview of the metadata of the final EcoTaxa table")
        st.info(f"**Look at it before saving**: {len(out)} bins × {len(out_columns) - 1} columns"
                + (f" (first {PREVIEW} rows shown)" if len(out) > PREVIEW else "") + ".")
        preview = pd.DataFrame(out[:PREVIEW], columns=list(out_columns)).fillna("").astype(str)
        def cell_colours(r):
            na = metadata.not_applicable_columns(r.to_dict(), mode)
            return [FLAGGED if c == "bin" and r.get("sample_metadata_flag") in ("3", "9")
                    else NA if c in na or v == metadata.NOT_APPLICABLE else EMPTY if v == "" else ""
                    for c, v in r.items()]
        styled = preview.style.apply(cell_colours, axis=1)
        st.dataframe(styled, width="stretch", hide_index=True, height=min(420, 38 + 35 * len(preview)),
                     column_config={c: st.column_config.Column(f"{c} [{t}]") for c, t in out_columns.items() if c != "bin"})
        st.caption("[f] number, [t] text · pink: empty · grey: not applicable · orange bin: metadata missing or out of "
                   "range (`sample_metadata_flag` 9 or 3)")
        compare_tables(out_columns)

    # ======================================== E · save: nothing is used by step 5 before it
    saved_csv = project.metadata_csv(str(folder))
    preview_now = pd.DataFrame(out, columns=list(out_columns)).fillna("").astype(str)
    preview_saved = bool(saved_csv) and preview_now.equals(
        pd.read_csv(saved_csv, dtype=str, keep_default_na=False).reindex(columns=preview_now.columns))

    # not an st.fragment: during the rerun of the page Streamlit dropped its elements (block E vanished after Save)
    def save_block():
        with st.container(border=True):
            st.subheader("E · 💾 Save the metadata for the EcoTaxa tables")
            status = st.empty()  # filled below: after a Save, its result replaces the old state at once
            looked = st.checkbox("I have looked at the preview (block D)", key=f"looked_{state}")
            clicked = st.button("💾 Save the metadata for the EcoTaxa tables", type="primary", disabled=not out or not looked,
                         width="stretch",
                         help="Writes 03_metadata/metadata_for_ecotaxa_<YYYYMMDD-HHMMSS>.csv (UTC time of the save), used by "
                              "step 5 and the one to correct; the older ones go to 03_metadata/archives/. The first spreadsheet "
                              f"read goes to {metadata.ARCHIVE_DIR}/<name>_original_<date-time>. Nothing is saved "
                              "before this click: click again after correcting the spreadsheet, then make the zips of the "
                              "corrected bins again.")
            if clicked:
                status.empty()
                with st.spinner("Saving the metadata (a few seconds, longer on a network drive)…", show_time=True):
                    used = metadata.write(meta_dir, out_columns, out, mapping, str(sheet_path), bin_column, mode)
                    report = metadata.write_report(str(folder / project.METADATA_CHECK), problems, len(out), used)
                new_csv = project.metadata_csv(str(folder))
                message = (f"✅ **Metadata saved**: `{Path(new_csv).name}` in `{Path(new_csv).parent}`, {len(out)} bins, "
                           f"{len(out_columns) - 1} columns, used by step 5. From the spreadsheet `{Path(used).name}`. Check report: `{project.METADATA_CHECK}/{Path(report).name}`.")
                status.success(message)
                st.session_state["saved_message"] = message
                common.progress.clear()
                st.session_state["meta_project"] = None  # shows the version used, the one to correct next
                st.rerun()
            if st.session_state.get("saved_message"):
                status.success(st.session_state.pop("saved_message"))
            elif not saved_csv:
                status.error("**Not saved yet.** Step 5 has no metadata until you click **Save** below.")
            else:
                if preview_saved:
                    status.success(f"**Saved.** Step 5 uses `{saved_csv}`, which is what the preview shows.")
                else:
                    status.warning(f"**Not saved: the preview differs from the saved file** `{saved_csv}`, which step 5 "
                                   "still uses. Click **Save** below to use the preview instead.")

    save_block()
    meta_rows, meta_problems = out, problems

# ---------------------------------------------------------------- figures of the metadata
st.subheader("Sampling metadata: maps and figures")
stats = common.known_stats(folder)
if not meta_rows:
    st.info("The map and the figures appear once a spreadsheet is chosen above.")
    edit_list()
    st.stop()
if not stats:
    st.info("The figures need the image counts of each bin: read the raw data in step 2 first.")
    st.page_link(common.STEP_PAGES[2], label="Go to 2 · Raw data QC", icon="➡️")
    edit_list()
    st.stop()
bin_problems = project.check_bins(stats, metadata.bin_time, project.is_discrete(str(folder)))
df, variables, depth = qc.frame(stats, meta_rows, meta_problems + bin_problems, project.is_discrete(str(folder)))


# Drawn again only when the values change: drawing them took ~14 s for PAP2025 (1421 bins), at every click of the page
@st.cache_resource(max_entries=4, show_spinner="Drawing the maps and figures…")
def draw_charts(df, variables, depth):
    return qc.charts(df, variables, depth)


@st.cache_resource(max_entries=4, show_spinner=False)
def draw_globe(lon, lat):
    return qc.locator_globe(lon, lat)


figures = draw_charts(df, variables, depth)
TOP_MAPS = [("rois_per_ml", "Particle concentration (images mL⁻¹)"), ("sample_chla_mg_m3", "Chlorophyll a (mg m⁻³)")]
on_top = {c for c, _ in TOP_MAPS}
shown_vars = [(c, title) for c, title, by_depth in variables if by_depth]  # the instrument values are in step 2
# One tab per subject, so that the page stays short (Amanda, 2026-12-09)
tabs = st.tabs(["🗺️ Maps", "🚩 Quality flags"] + [title for _, title in shown_vars] + ["Table of values"])
with tabs[0]:
    globe_col = text_col = st  # one under the other: side by side, the globe overlapped the text on a laptop screen
    placed = df.dropna(subset=["object_lon", "object_lat"]) if {"object_lon", "object_lat"} <= set(df.columns) else df.iloc[0:0]
    if len(placed):
        globe_col.altair_chart(draw_globe(placed["object_lon"], placed["object_lat"]), width="content")
    text_col.caption("Each point is a bin, coloured by its value (violet low, yellow high).",
                     help="The globe shows where the cruise is (red frame). Dark grey: the coast (Natural Earth 1:50m); "
                          "blue: the isobaths 200, 1000, 2000 and 4000 m, with their depth (NOAA ETOPO1; not drawn "
                          "offline). Shift + mouse wheel to zoom, drag to move, double-click to reset; hover a point for "
                          "its values.")
    # One map per row: at their fixed size (true proportions) two side by side overflowed a laptop screen
    for c, title in TOP_MAPS:
        st.markdown(f"**{title}**")
        key = qc.figure_name(c, "map")
        if key in figures:
            st.altair_chart(figures[key][1], width="content")
        else:
            st.info("No value or no position for this variable.")
    if qc.BATHY_ERROR:
        st.caption(f":orange[The isobaths could not be drawn ({qc.BATHY_ERROR['reason']}); tried again next time.]")
with tabs[1]:
    counts = qc.status_counts(df)
    flags = qc.flag_chart(df)
    if flags is not None:
        st.altair_chart(flags, width="content")
    st.markdown(" · ".join(f"**{s}**: {n} bin{'s' if n > 1 else ''}" for s, n in counts.items()))
    st.caption('🔴 run flag 4 (bad value) · 🟠 metadata flag 3 or 9 · 🔵 no flag. Hover a point for its reasons.', help="🔴 run flag 4 (bad value) in the raw data QC (step 2) · 🟠 metadata flag 3 (probably bad value) or 9 "
               "(missing value) in `sample_metadata_flag` · 🔵 no flag. Hover a point for its "
               "reasons. Bin-name typos and bins without metadata are in block C only. The positions are the "
               "columns chosen above (e.g. lat_corrected): the IFCB records none.")
for tab, (c, title) in zip(tabs[2:], shown_vars):
    with tab:
        st.caption('A point far from the others is often a typo.', help="Against the time the IFCB analysed the bin, against depth (only when the depth varies: not for an "
                   "underway intake at a constant depth), against longitude (west → east) and latitude (south → north), "
                   "and along the track. A point far from the others is often a typo; only the bins flagged for a reason "
                   "the figure shows are coloured, and the legend names the reason.")
        kinds = ("time", "depth", "longitude", "latitude") + (() if c in on_top else ("map",))  # no map twice
        shown = [(a, figures[k][1]) for a in kinds for k in [qc.figure_name(c, a)] if k in figures]
        plots = [chart for kind, chart in shown if kind != "map"]
        for i in range(0, len(plots), 2):
            for col, chart in zip(st.columns(2), plots[i:i + 2]):
                col.altair_chart(chart, width="stretch")
        for kind, chart in shown:
            if kind == "map":
                st.altair_chart(chart, width="content")  # its own row, at its fixed size (true proportions)
        if not shown:
            st.info("No value for this variable.")
with tabs[-1]:
    st.caption("The values plotted, one row per bin.")
    st.dataframe(df, width="stretch", hide_index=True)
if not preview_saved:  # PNG of the saved metadata only: written at each change of the preview, it took up to a minute a click
    st.caption("The figures are saved as PNG (in `04_sampling_metadata_qc/figures/`) once the metadata are saved (block E).")
else:
  try:  # every figure of steps 2 and 3 as PNG in the figures/ folder of their step, written again only when the data change
    with st.spinner("Saving the figures (up to a minute when the data changed, this is normal)…",
                    show_time=True):
        saved_figures = qc.save(folder, figures, df)
    st.caption(f"The figures of steps 2 and 3 are saved as PNG in `02_raw_qc/figures/` and `04_sampling_metadata_qc/figures/` ({len(saved_figures['files'])} files, "
               f"{saved_figures['saved'].replace('T', ' ')}).")
  except Exception as e:  # e.g. vl-convert not installed yet: the page still works
    st.caption(f":orange[The figures could not be saved: {e}]")
edit_list()
