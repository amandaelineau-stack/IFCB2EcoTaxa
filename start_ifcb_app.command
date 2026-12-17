#!/bin/bash
# Starts IFCB2EcoTaxa in the web browser on a Mac (double-click this file in the Finder).
# Keep the Terminal window open while you use the app; close it to stop the app.
# Uses the conda environment ifcb_app when conda is installed and has it, otherwise a Python
# environment of its own in the folder .venv (made on the first start, from Python 3.11 or newer).
cd "$(dirname "$0")" || exit 1
echo
echo "  IFCB2EcoTaxa is starting. This takes about 20 to 60 seconds: it is normal."
echo "  Your web browser opens by itself when the app is ready."
echo "  Keep this window open while you use the app; close it to stop the app."
echo

PY=""
for c in "$HOME/miniconda3" "$HOME/anaconda3" "$HOME/miniforge3" "/opt/homebrew/Caskroom/miniconda/base" "/opt/miniconda3" "/opt/anaconda3"; do
    if [ -x "$c/envs/ifcb_app/bin/python" ]; then PY="$c/envs/ifcb_app/bin/python"; break; fi
done
if [ -z "$PY" ]; then
    if [ ! -x .venv/bin/python ]; then
        BASE=""
        for p in python3.14 python3.13 python3.12 python3.11 python3; do
            if command -v "$p" >/dev/null && "$p" -c "import sys; sys.exit(sys.version_info < (3, 11))"; then BASE="$p"; break; fi
        done
        if [ -z "$BASE" ]; then
            echo "  Python 3.11 or newer was not found. Install it from https://www.python.org/downloads/macos/"
            echo "  (or with Homebrew: brew install python), then double-click this file again."
            read -r -p "  Press Enter to close. "; exit 1
        fi
        echo "  First start: making a Python environment in .venv with $BASE..."
        "$BASE" -m venv .venv || { read -r -p "  Press Enter to close. "; exit 1; }
    fi
    PY=".venv/bin/python"
fi

echo "  [1/3] Checking the installed Python packages..."
"$PY" -c "import sys, importlib.util as u; sys.exit(any(u.find_spec(m) is None for m in ['streamlit', 'pandas', 'PIL', 'openpyxl', 'vl_convert', 'matplotlib', 'ifcb_features', 'seastartool']))" 2>/dev/null \
    || { echo "        Installing the missing packages: first start only, a few minutes (needs git)..."; "$PY" -m pip install -r requirements.txt; }
echo "  [2/3] Checking the versions of SeaSTAR and WHOI ifcb-features..."
# SeaSTAR other than the release of requirements.txt: replaced (same check as start_ifcb_app.bat)
"$PY" -c "import sys, importlib.metadata as m; sys.exit(m.version('seastartool') != '0.20')" 2>/dev/null \
    || { echo "        Updating SeaSTAR to 0.20..."; "$PY" -m pip install --force-reinstall --no-deps "seastartool==0.20"; }
"$PY" -c "import sys; sys.path.insert(0, 'ifcb2ecotaxa'); import project; sys.exit((project.whoi_version() or '').split(' ')[0] != project.whoi_required())" 2>/dev/null \
    || { echo "        Updating WHOI ifcb-features..."; "$PY" -m pip install --force-reinstall --no-deps "ifcb-features @ git+https://github.com/WHOIGit/ifcb-features.git@v1.3.1"; }
# Streamlit asks for an e-mail address on its first start: an empty one is saved here, so it does not wait
if [ ! -f "$HOME/.streamlit/credentials.toml" ]; then
    mkdir -p "$HOME/.streamlit"
    printf '[general]\nemail = ""\n' > "$HOME/.streamlit/credentials.toml"
fi
echo "  [3/3] Starting the app: the browser opens in a few seconds..."
echo
"$PY" -m streamlit run app.py --browser.gatherUsageStats false
read -r -p "  The app has stopped. Press Enter to close. "
