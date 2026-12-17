# For developers: files of the repository

```
app.py                 starts the app (menu in three groups, icon of each step)
start_ifcb_app.bat     starts the app (installs what is missing)
create_shortcut.bat    desktop shortcut "IFCB2EcoTaxa"
start_ifcb_app.command starts the app on a Mac (double-click in the Finder; own .venv unless conda env ifcb_app)
requirements.txt
scripts/               the command line, one script per step (see [command_line.md](command_line.md)), and the API modules
ifcb2ecotaxa/          the shared code, no interface (project, metadata, qc, ecotaxa, ecotaxa_api) + common, ui
app_pages/             the pages of the app (not pages/: Streamlit would list that folder in the menu)
data/                  shared list of metadata fields, map outline, iFDO template, app icon
tests/                 tests, each run alone
docs/                  PROTOCOL.md, icon of the README
```

| File | Role |
|---|---|
| `scripts/create_project.py`, `project_status.py`, `make_figures.py`, `show_positions.py`, `extract_features.py`, `show_blobs.py`, `make_metadata.py`, `make_ecotaxa.py`, `upload_ecotaxa.py`, `make_ifdo.py` | The command line, one script per step (see [command_line.md](command_line.md)). The app starts `extract_features.py`, `make_ecotaxa.py`, `upload_ecotaxa.py` and `make_ifdo.py` itself |
| `scripts/summary_classification_per_bin.py`, `propagate_annotations.py`, `backup_annotations.py` | Additional modules through the EcoTaxa API; the token is kept in `Documents/.R/ecotaxa/token`, as the R package ecotaxarapi does (the password is never saved) |
| `scripts/make_icon.py` | Draws `data/ifcb_app.ico` and `docs/ifcb_app_icon.png` |
| `ifcb2ecotaxa/project.py` | Naming, creating and scanning a project folder |
| `ifcb2ecotaxa/metadata.py` | Builds `metadata_for_ecotaxa_<YYYYMMDD-HHMMSS>.csv` from the spreadsheet and the chosen columns, and the checks |
| `ifcb2ecotaxa/qc.py` | The quality check figures, used by the pages of steps 2 and 3 and by `make_figures.py` |
| `ifcb2ecotaxa/ecotaxa.py` | Changes the EcoTaxa zips made by SeaSTAR: blobs as `img_rank` 1 rows, renamed and added columns (also runs alone: table above) |
| `ifcb2ecotaxa/ecotaxa_api.py` | The EcoTaxa API calls (login, statistics, upload, annotations) |
| `ifcb2ecotaxa/common.py`, `ui.py` | Pieces shared by the pages: the project chosen, the background runs, where each step stands; the folder field with **Browse…** and the EcoTaxa project ID fields |
| `ifcb2ecotaxa/whoi/extract_slim_features.py` | Copied unchanged from WHOI ifcb-features v1.3.1 (MIT licence, `whoi/LICENSE`): this script is not part of the pip package |
| `app_pages/status.py` | The Current status page (`project.timeline`, also printed by `project_status.py`) |
| `app_pages/step1_project.py` … `app_pages/step6_ifdo.py` | The pages of steps 1 to 6 |
| `app_pages/ecotaxa_api.py`, `annotation_propagation.py`, `annotation_backup.py` | The pages of the additional modules |
| `data/metadata_columns.csv` | The shared list of metadata fields: EcoTaxa column(s), type `f`/`t`, unit, value if empty, expected range. Columns added from the page are written here |
| `data/land-50m.json` | Land outline of the maps (Natural Earth 1:50m, public domain, from world-atlas, ISC licence), kept with the app so the maps work offline; the isobaths come from NOAA ETOPO1 (public domain), asked once per area and kept in `%LOCALAPPDATA%\ifcb_app\bathymetry` |
| `data/ifdo_template.xlsx` | The empty iFDO template of step 6 (from the JC282 submission) |
| `tests/test_project.py`, `test_metadata.py`, `test_ecotaxa.py`, `test_ifdo.py`, `test_upload_ecotaxa.py` | Tests, each run alone: `python tests/test_project.py` … (no network drive and no EcoTaxa account needed) |

## Package

`pyproject.toml` makes the repository a Python package (`pip install -e .` from a clone): the dependencies are read
from `requirements.txt`, and the `ifcb2ecotaxa` command (`ifcb2ecotaxa/cli.py`) runs the scripts of `scripts/` and
the app. Only the editable install is supported for now: the scripts, the pages and `data/` stay in the clone, and the
app writes new fields into `data/metadata_columns.csv`. Not on PyPI yet: PyPI refuses dependencies installed from
GitHub (WHOI ifcb-features, SeaSTAR until a release with NOC-OI/seastar#27).

## Tests

The tests run on GitHub at each push and pull request (`.github/workflows/tests.yml`, Windows, Python 3.14).

Each test runs alone, without a network drive or an EcoTaxa account:

```
python tests/test_project.py
python tests/test_metadata.py
python tests/test_ecotaxa.py
python tests/test_ifdo.py
python tests/test_upload_ecotaxa.py
```

## How the code is organised

The scripts and the app share the same code in `ifcb2ecotaxa/`: a step gives the same files whether it was run from
the app or from the command line. Imports are plain (`import project`): `app.py`, each script and each test put
`ifcb2ecotaxa/` (and `scripts/`) on the Python path. The pages of the app start the long runs (features, EcoTaxa zips,
upload, iFDO compliant export) as their own process with the scripts of `scripts/`.
