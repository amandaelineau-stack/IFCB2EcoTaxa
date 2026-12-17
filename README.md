# IFCB2EcoTaxa

[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.25333868.svg)](https://doi.org/10.5281/zenodo.25333868)

A reproducible, quality-controlled pipeline to process data obtained from the McLane Imaging FlowCytobot (IFCB) and package it for import into the [EcoTaxa](https://ecotaxa.obs-vlfr.fr) web platform.

Takes a dataset from an IFCB deployment from the raw files to the EcoTaxa import files and an iFDO-compliant export (in our case to BODC), in six steps. Every step runs **on the command line** (Python scripts) or **in a desktop app** (a [Streamlit](https://streamlit.io) page): both use the same code and write the same files, so processing the deployment can be started in one and finished in the other. Everything runs locally on your own computer, so no data leaves it, and the EcoTaxa tables are compiled using the SeaSTAR package. SeaSTAR ([NOC-OI/seastar](https://github.com/NOC-OI/seastar)) is installed as a package.

This app was first developed within a fork of the SeaSTAR repository and published in its `devel` branch ([NOC-OI/seastar#17](https://github.com/NOC-OI/seastar/pull/17)); it has been maintained separately in this repository since December 2026.

<img src="docs/images/workflow.png" alt="The six steps of IFCB2EcoTaxa, from the IFCB raw files to EcoTaxa and BODC" width="640">

## Authors and credits

- Amanda Elineau ([ORCID 0000-0001-6724-9095](https://orcid.org/0000-0001-6724-9095)): National Oceanography Centre, Southampton, United Kingdom; Sorbonne Université, CNRS, Institut de la Mer de Villefranche (IMEV), Villefranche-sur-Mer, France
- Emilie Houliez ([ORCID 0000-0003-1670-6772](https://orcid.org/0000-0003-1670-6772)): National Oceanography Centre, Southampton, United Kingdom
- Hannah Baldwin ([ORCID 0009-0000-4611-8758](https://orcid.org/0009-0000-4611-8758)): National Oceanography Centre, Southampton, United Kingdom
- Sophie Clayton ([ORCID 0000-0001-7473-4873](https://orcid.org/0000-0001-7473-4873)): National Oceanography Centre, Southampton, United Kingdom

**A technical manuscript describing IFCB2EcoTaxa is in preparation and will be submitted to a journal in January 2027. We will share a preprint here once it has been submitted.**

## The six steps

| Step | What it does |
|---|---|
| 1 · Project | Creates or opens a project folder; project information and sampling mode (continuous or discrete) |
| 2 · Raw data QC | Volume analysed, particle concentration, run QC flags (SeaDataNet L20), from the `.adc` and `.hdr` files only |
| 3 · Sampling metadata and QC | Matches your sample spreadsheet to a shared list of EcoTaxa columns; checks, maps and figures |
| 4 · Blobs and features extraction | WHOI ifcb-features v1.3.1, runs in the background on several cores |
| 5 · EcoTaxa tables and images | One zip per bin made by SeaSTAR, then uploaded to EcoTaxa (split into projects capped at 1,000,000 images each). **The upload requires an EcoTaxa account** |
| 6 · iFDO compliant export | iFDO metadata spreadsheet and one reference file per bin, for a data centre (in our case BODC, the British Oceanographic Data Centre) |

Additional modules, through the EcoTaxa API. **They require an EcoTaxa account** ([ecotaxa.obs-vlfr.fr](https://ecotaxa.obs-vlfr.fr)): each person logs in with their own.

| Module | What it does |
|---|---|
| EcoTaxa statistics | Classification progress of the IFCB projects, validated objects per taxon, and a summary table per bin (read only) |
| Annotation propagation | Copies the validated and dubious annotations of EcoTaxa projects into others (for example from old projects into new ones of the same bins), matched by `object_id` (bin name + ROI number), after a preview; the source projects are never changed |
| Annotation backup | A dated copy of the annotation tables of EcoTaxa projects in a folder of your choice, now, every week or every month |

## Install

Requires Python (tested with 3.14 on Windows) and [git](https://git-scm.com). From this folder:

```
git clone https://github.com/amandaelineau-stack/IFCB2EcoTaxa
cd IFCB2EcoTaxa
pip install -e .
python -c "import streamlit, ifcb_features, ifcbkit, seastartool; print('ok')"
```

This installs the dependencies and the `ifcb2ecotaxa` command: `ifcb2ecotaxa app` starts the app,
`ifcb2ecotaxa <script> [options]` runs a script of `scripts/` from any folder (e.g. `ifcb2ecotaxa make-ecotaxa <project> --blobs`),
`ifcb2ecotaxa --help` lists them. `pip install -r requirements.txt` (dependencies only) also works.

## Start

<img src="docs/ifcb_app_icon.png" alt="IFCB2EcoTaxa app icon: the IFCB instrument, an arrow, and a grid of plankton vignettes" width="128" align="right">

The same six steps, one page each, in the menu on the left: **Current status** (one or several projects at once: bins, raw data QC, features, metadata and EcoTaxa tables with their dates, and the steps done out of order), group **Process pipeline** (steps 1 to 6), then group **EcoTaxa API**: **EcoTaxa statistics** (live and read only, with each person's own EcoTaxa account: classification progress of the IFCB projects, validated objects per taxon, living and not living), **Annotation propagation** (copies the validated and dubious annotations of EcoTaxa projects into others, for example the old parts of a split project into the new ones, after a preview with the images of both side by side) and **Annotation backup** (a dated copy of the annotation tables, now, every week or every month). The icon of each step tells where it stands for the project chosen: ✅ done, ⚠️ something to look at, ☐ to do, ⏳ running. **Browse…** buttons for the folders and the spreadsheet, progress bars, the figures and the images shown on the page.

On Windows:

1. Double-click `create_shortcut.bat` once: it puts an **IFCB2EcoTaxa** shortcut on the desktop.
2. Start the app from that shortcut. Keep the black window open while you use the app, and close it to stop the app.

The launcher (`start_ifcb_app.bat`) uses the conda environment `ifcb_app` when there is one, otherwise the Python of the computer. On the first start, it installs the requirements (Streamlit, pandas, Pillow, openpyxl, vl-convert, WHOI ifcb-features and SeaSTAR 0.20 from PyPI, the first release with one EcoTaxa acquisition per bin, [NOC-OI/seastar#27](https://github.com/NOC-OI/seastar/pull/27); another SeaSTAR version is replaced at start). Installing WHOI ifcb-features needs [git](https://git-scm.com).

On a Mac (not tested yet): double-click `start_ifcb_app.command` in the Finder. It makes its own Python environment in `.venv` (or uses the conda environment `ifcb_app`) and installs the same requirements on the first start; keep the Terminal window open while you use the app. If the Finder refuses to open it, run `chmod +x start_ifcb_app.command` once in this folder. The weekly or monthly annotation backups are Windows scheduled tasks: not on a Mac yet.

On any system, after the install above: `python -m streamlit run app.py` in this folder.

The feature extraction and the EcoTaxa table generation processes started from the app run as their own processes. They will continue to run even if the browser tab is closed, as long as the computer stays on and awake. On one core, a bin of about 5,000 ROIs takes about 2 minutes to extract.

On the command line, one script per step, e.g. `python scripts/make_ecotaxa.py <project> --blobs`: see [docs/command_line.md](docs/command_line.md).

## Documentation

| Document | For |
|---|---|
| [docs/PROTOCOL.md](docs/PROTOCOL.md) | Protocol for the six steps and the additional modules, in the app and on the command line, and what each check means |
| [docs/steps.md](docs/steps.md) | What each step does, in detail, and the EcoTaxa columns it writes |
| [docs/project_layout.md](docs/project_layout.md) | The folders of a project and which step writes and reads each file |
| [docs/command_line.md](docs/command_line.md) | Every script and its options, install problems |
| [docs/developers.md](docs/developers.md) | The files of this repository and the tests |
| [CHANGELOG.md](CHANGELOG.md) | What changed in each version |
| [CONTRIBUTING.md](CONTRIBUTING.md) | Reporting a problem, proposing a change |

## How to cite

Elineau A., Houliez E., Baldwin H., Clayton S. IFCB2EcoTaxa: a reproducible, quality-controlled pipeline from Imaging FlowCytobot raw data to EcoTaxa. Zenodo. https://doi.org/10.5281/zenodo.25333868 (all versions; each release has its own DOI on Zenodo). See also [CITATION.cff](CITATION.cff) (GitHub: *Cite this repository*).

## Licence

GPL-3.0 only (see `LICENSE`), as SeaSTAR. `ifcb2ecotaxa/whoi/extract_slim_features.py` is copied unchanged from
[WHOI ifcb-features](https://github.com/WHOIGit/ifcb-features) v1.3.1 (MIT licence, `ifcb2ecotaxa/whoi/LICENSE`). The BODC page
follows `bodc_submission_generator.py` by H. Baldwin (NOC).
