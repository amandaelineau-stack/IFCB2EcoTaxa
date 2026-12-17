"""6 · iFDO compliant export, the last step of the pipeline: the iFDO metadata spreadsheet of a project and one reference file per bin (make_ifdo.py, in the background)."""
import os
import subprocess
import sys

import pandas as pd
import streamlit as st

import common
import ui
import make_ifdo
import project

st.header("6 · iFDO compliant export")
ui.protocol_link("step-6--ifdo-compliant-export")
folder = common.current_project()
root = str(folder)
st.caption('The iFDO spreadsheet and one reference file per bin, for an iFDO compliant export to a data centre.', help=f"In `{project.ifdo_dir(root)}/`: the iFDO spreadsheet (FAIR digital "
           "objects for images: one header for the project, one row per bin) and `refs/<bin>.json` per bin, with a "
           "UUID and the SHA-256 of its .adc, .hdr and .roi. Positions and depths come from step 3.")
if not project.metadata_csv(str(folder)):
    st.warning("No metadata yet (step 3): the bins will have no latitude, longitude or altitude.")


def start_ifdo(n, names=None, include_bad=False):
    (folder / "log").mkdir(exist_ok=True)
    cmd = [sys.executable, str(common.SCRIPTS / "make_ifdo.py"), root]
    if names:
        cmd += ["--bins", *names]
    if include_bad:
        cmd.append("--include-bad")
    err = open(folder / "log" / "ifdo_errors_python.log", "a", encoding="utf-8")
    proc = subprocess.Popen(cmd, cwd=common.REPO, stdout=subprocess.DEVNULL, stderr=err, creationflags=common.NO_WINDOW)
    common.mark_started(folder, "ifdo", proc, n)
    st.session_state["ifdo_started"] = True


# ---------------------------------------------------------------- the header
st.subheader("1 · Header of the project")
header = make_ifdo.read_header(root)
saved = any((folder / project.ifdo_dir(root) / h).is_file() for h in (make_ifdo.HEADER_JSON, make_ifdo.OLD_HEADER_JSON))
st.caption("Edit the values in the **Value** column, then **Save the header**. A new project starts from the template "
           "(JC282 values) with its own name, a new set UUID and the year of its first bin: fill in at least "
           "image-project, image-context and image-event, and check the abstract. The latitude and longitude bounds "
           "are filled from the bins." + ("" if saved else " :orange[Not saved yet for this project.]"))
table = pd.DataFrame([{"Field": f, "Value": header.get(f, str(v)), "Allowed values": str(a), "Explanation": str(e)}
                      for f, v, a, e in make_ifdo.template_header() if f not in make_ifdo.BOUNDS])
edited = st.data_editor(table, hide_index=True, width="stretch", height=420, key=f"ifdo_header_{folder}",
                        disabled=["Field", "Allowed values", "Explanation"],
                        column_config={"Value": st.column_config.TextColumn(width="large")})
if st.button("Save the header", type="secondary" if saved else "primary"):
    make_ifdo.save_header(root, {**header, **dict(zip(edited["Field"], edited["Value"].fillna("")))})
    st.success("Saved. Write the spreadsheet below to put it in the .xlsx.")

# ---------------------------------------------------------------- the files
st.subheader("2 · Reference files and spreadsheet")
ifdo_status = common.extraction_status(folder, "ifdo")


@st.fragment(run_every=5 if ifdo_status and ifdo_status["running"] else None)
def ifdo_panel():
    status = common.extraction_status(folder, "ifdo")
    if status and status["running"]:
        if not (ifdo_status and ifdo_status["running"]):  # started by the button of this fragment, which reran it alone, without
            st.rerun()  # its 5-s refresh (the bar stayed at 0): the whole page again, with the refresh this time
        st.session_state["ifdo_started"] = True
        done, total = status["done"], status["total"]
        from datetime import datetime
        elapsed = (datetime.now() - datetime.fromisoformat(status["started"])).total_seconds()
        st.progress(done / total if total else 1.0,
                    text=f"Reading the raw files: {done} / {total} bins · {project.time_left(done, total, elapsed)} · "
                         f"started {status['started'].replace('T', ' ')}")
        common.preparing(status)
        st.caption("You can close this tab: the run goes on while this computer is on.")
        st.button("Stop", key="stop_ifdo", on_click=common.stop_extraction, args=(status["pid"],))
        return
    if st.session_state.pop("ifdo_started", False):
        st.rerun()
    if status and status["finished"]:
        msg = f"Last run: {project.plural_bins(status['done'])} hashed, finished {status['finished'].replace('T', ' ')}"
        if status["errors"]:
            st.warning(msg + f", {len(status['errors'])} error(s):")
            st.code("\n".join(status["errors"]), language=None)
        else:
            st.success(msg + ", no error. The log is in `log/ifdo_<date>.log`.")
        if status.get("no_position"):
            with st.expander(f"{project.plural_bins(len(status['no_position']))} without latitude/longitude in step 3"):
                st.code("\n".join(status["no_position"]), language=None)
    elif status:
        st.warning(f"The last run stopped before the end ({status['done']} / {status['total']} bins). Run it again: "
                   "the reference files already made are kept.")

    xlsx = make_ifdo.xlsx_path(root)
    if os.path.isfile(xlsx):
        with open(xlsx, "rb") as f:
            st.download_button(f"Download {os.path.basename(xlsx)}", f.read(), file_name=os.path.basename(xlsx))

    todo, done = make_ifdo.plan(root)
    names, n, include_bad = common.bin_choice(folder, "ifdo", todo, "reference file up to date")
    if names is not None and not n:
        st.caption("Nothing to do: choose days or bins, or replace the bins already done (their UUID is kept).")
        return
    st.markdown(f"**{n} bin{'s' if n != 1 else ''}** to read and hash" + (f" ({len(done)} up to date)" if done else "")
                + ". Every file is read in full: on Y:\\ count about the time of the raw data QC. "
                  "At the end the spreadsheet is written again, with every bin and the header saved above.")
    st.button("Write the iFDO files" if n else "Write the spreadsheet again", type="primary",
              on_click=start_ifdo, args=(n, names, include_bad))


with st.container(key="job_panel_ifdo"):  # app.py: not greyed out at each 5-s refresh
    ifdo_panel()
