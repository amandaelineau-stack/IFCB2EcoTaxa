"""Page pieces shared by the two pages of the app."""
import re
import subprocess
import sys
from pathlib import Path

import streamlit as st

import ecotaxa_api as api

PROTOCOL_URL = "https://github.com/amandaelineau-stack/IFCB2EcoTaxa/blob/main/docs/PROTOCOL.md"


def protocol_link(anchor):
    """One line under the title of a page: the explanations are in the protocol, not on the page (Amanda, 2026-12-16)."""
    st.caption(f"[📖 Protocol of this page]({PROTOCOL_URL}#{anchor})")


DEFAULT_PARENT = "Y:\\" if Path("Y:/").is_dir() else str(Path.home())


def mac_choose(what, start, prompt):
    """Finder dialog on a Mac ("folder" or "file"); the chosen path, or None if cancelled. tkinter cannot be used there:
    Streamlit runs the page outside the main thread and macOS then kills the app (NSException, Sophie, 2026-12-17)."""
    start = str(start or "")
    start = start if Path(start).is_dir() else str(Path(start).parent) if Path(start).parent.is_dir() else str(Path.home())
    script = ["on run argv", "set here to POSIX file (item 2 of argv)",
              f"POSIX path of (choose {what} with prompt (item 1 of argv) default location here)", "end run"]
    r = subprocess.run(["osascript"] + sum((["-e", line] for line in script), []) + [prompt, start],
                       capture_output=True, text=True)
    if r.returncode and "-128" not in r.stderr:  # -128 = Cancel; anything else: say it, the path can be typed
        st.warning(f"The Finder dialog did not open ({r.stderr.strip()}): type the path in the field.")
    return r.stdout.strip() or None


def browse(key):
    """Folder dialog of this computer (the app runs locally)."""
    if sys.platform == "darwin":
        path = mac_choose("folder", st.session_state.get(key) or DEFAULT_PARENT, "Choose the folder")
        if path:
            st.session_state[key] = str(Path(path))
        return
    import tkinter as tk
    from tkinter import filedialog
    root = tk.Tk()
    root.withdraw()
    root.wm_attributes("-topmost", 1)
    path = filedialog.askdirectory(initialdir=st.session_state.get(key) or DEFAULT_PARENT, parent=root)
    root.destroy()
    if path:
        st.session_state[key] = str(Path(path))


def folder_input(label, key, help_, status=None):
    """Folder field; `status` = (ok, text) is shown in its title, green when ok, red otherwise."""
    if status is not None:
        ok, text = status
        text = f" · {text}" if text else ""
        label = f":green[✅ **{label}**{text}]" if ok else f":red[⚠️ **{label}**{text}]"
    c1, c2 = st.columns([5, 1], vertical_alignment="bottom")
    c1.text_input(label, key=key, help=help_)
    c2.button("Browse…", key=f"b_{key}", on_click=browse, args=(key,), width="stretch")
    return Path(st.session_state[key]) if st.session_state.get(key) else None


def project_id_input(label, key, value=None, help=None):
    """An EcoTaxa project ID: a text field (a number field had + and − buttons, of no use for an ID). None when empty."""
    if key in st.session_state and not isinstance(st.session_state[key], str):  # kept from the number field of before
        st.session_state[key] = "" if st.session_state[key] is None else str(st.session_state[key])
    text = (st.text_input(label, value="" if value is None else str(value), key=key, placeholder="Project ID, e.g. 1234",
                          help=help) or "").strip()
    if text and not text.isdigit():
        st.warning(f"`{text}` is not a project ID: only digits, e.g. 1234.")
        return None
    return int(text) if text else None


@st.cache_data(ttl=60, show_spinner=False)
def project_info(token, projid):
    return api.project(token, projid)


def ids_input(token, col, label, key, default, help_):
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
