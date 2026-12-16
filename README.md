# IFCB2EcoTaxa

A reproducible, quality-controlled pipeline from Imaging FlowCytobot (IFCB) raw data to EcoTaxa.

Takes an IFCB cruise from the raw files to the EcoTaxa import files and the BODC export, in six steps. Every step runs **on the command line** (Python scripts) or **in a desktop app** (a [Streamlit](https://streamlit.io) page): both use the same code and write the same files, so a cruise can be started in one and finished in the other. Everything runs on your own computer, so no data leaves it, and the EcoTaxa tables are made by SeaSTAR. SeaSTAR ([NOC-OI/seastar](https://github.com/NOC-OI/seastar)) is installed as a package.

This app was first developed in a fork of SeaSTAR and published in its `devel` branch ([NOC-OI/seastar#17](https://github.com/NOC-OI/seastar/pull/17)); it is maintained here since December 2026.

**Go to:** [command line with Python](#command-line-with-python) · [the app](#the-app) · [the protocol](docs/PROTOCOL.md)

Each project has one folder per step, numbered so that they show in the order of the processing:

```
ifcb_sn<serial>_<cruise ID>_<name>_<samplingmode>/   e.g. ifcb_sn225_ce26008_ar7e_discrete (continuous or discrete)
    project.json                                the project information and sampling mode (step 1)
    01_raw/D<yyyymmdd>/<bin>.hdr .adc .roi      the IFCB files
    02_raw_qc/                                  step 2: bins_values.csv, bins_flags.csv, report, figures/
    03_metadata/                                metadata_for_ecotaxa_<YYYYMMDD-HHMMSS>.csv (step 3: used by the EcoTaxa tables
                                                AND the one to correct) and metadata_ecotaxa.json, nothing else
      archives/                                 <name>_original_<YYYYMMDD-HHMMSS> (UTC; your spreadsheet, moved there at the
                                                first Save, never changed, one per project) and the older
                                                metadata_for_ecotaxa_<YYYYMMDD-HHMMSS>.csv/.json
    04_sampling_metadata_qc/                    step 3: report, figures/
    05_blobs_features/                          step 4: features/, blobs/, feature_extractor_versions.csv
    06_ecotaxa_tsv_images/                      step 5: zips/
    07_bodc/                                    step 6: BODC export (iFDO)
    log/                                        progress and logs of the runs
```

| Step | What it does | Status |
|---|---|---|
| 1 · Project | Opens a project with **Browse…** or creates one with the right folder names. The **Project information**, the same for every bin and written to the EcoTaxa tables (IFCB operated by `sample_operator`, Metadata checked by `sample_meta_qc_by`, Data processed by `process_operator`, Research project `sample_project`, Ship `sample_ship`, Cruise `sample_cruise`), and the **sampling mode** of the project, continuous (underway, in situ) or discrete (Niskin, net), is chosen here (saved in `project.json`). Shows where each step stands, and, per day, the number of bins, complete bins (hdr + adc + roi), feature files and EcoTaxa zips, highlighting the days where they differ. | Done |
| 2 · Raw data QC | Before the features, from the `.adc` and `.hdr` files only: ROIs and volume analysed of each bin, particle concentration, and the instrument (`roiCount` and `triggerCount` of the `.hdr`, humidity), against time. Lists the bins that look failed, with the well-established checks only (incomplete run: less than half the run time expected for the syringe volume; more than 15 % fewer ROIs than triggers; the NOC IFCB QC procedure, in development, will add more) and the gaps in the sampling, so that failed acquisitions are moved out before spending time on their features. One row per bin, one column per value; the checked ones have a flag of the SeaDataNet L20 list managed by BODC (1 good value, 3 probably bad value, 4 bad value, 9 missing value). The checks go into the EcoTaxa tables as sample columns (one bin = one EcoTaxa sample; the `.hdr` settings too, made `sample_` from SeaSTAR's `acq_`): the volume analysed `sample_volume_analyzed_ml`, the run time `sample_qc_run_time_s` and its flag, the flag of the images per trigger `sample_qc_images_per_trigger_flag` (the ratio itself is `sample_roi_count` / `sample_trigger_count` of the same table), the worst flag `sample_qc_flag`, its causes `sample_qc_flag_causes`, the procedure in `process_qc_procedure` (the same text for every bin); and `sample_qc_gap_before_h` for the deployment (hours without a bin before the bin); the values without a flag stay in the app. The checks to come with the NOC IFCB QC procedure (cut images, core sample stream, images per trigger, saturated signal) are for version 2: no empty column is reserved for them. Shows the position of the ROIs of a bin in the camera field (ROI x against ROI y, as the IFCB dashboard). The cut images and the position and width of the stream are not shown: their calculation is not accurate yet (to be worked out with the NOC IFCB QC procedure). | Done |
| 3 · Sampling metadata and QC | Reads the spreadsheet of the samples (CSV or Excel) chosen with **Browse…**. For each EcoTaxa column of a shared list (latitude, longitude, depth, Niskin date and time, salinity, temperature, chlorophyll a, Niskin and CTD numbers, comment), you choose the spreadsheet column it comes from, or a value used when the spreadsheet has none (depth 5 m). Columns missing from the list can be added, and they stay available for the next projects, so every cruise gets the same column names. Depth goes to `sample_depth_*` and `object_depth_*`; dates and times are always text. Lists what to correct in the spreadsheet: probable typos in bin names (with the bin of `01_raw/` they most likely are), bins without metadata, values that are not numbers or outside the expected range, position jumps no ship could make, Niskin times after the IFCB analysis. **Save the metadata for the EcoTaxa tables** writes `03_metadata/metadata_for_ecotaxa_<YYYYMMDD-HHMMSS>.csv` (the table used by the EcoTaxa tables and the one to correct: open it in Excel, choose it in block A, Save again; at the first Save your spreadsheet moves, never changed, to `archives/<name>_original_<YYYYMMDD-HHMMSS>` in UTC, one per project) and `04_sampling_metadata_qc/sampling_metadata_qc_report_<YYYYMMDD-HHMMSS>.txt`. Fields of the list not in the spreadsheet go into the tables only with a value *If empty* (column *In the EcoTaxa tables*). Before the Save, *Compare with other EcoTaxa tables* checks the metadata column names and types against one EcoTaxa table of this project and of other projects (e.g. every `ifcb_…` of Y:\). Then the map and every environmental value against time and depth (written as PNG once the metadata are saved; in continuous mode, no concentration factor figure). | Done |
| 4 · Blobs and features extraction | [WHOI ifcb-features](https://github.com/WHOIGit/ifcb-features) v1.3.1 (August 2026): the 30 features of the WHOI MATLAB code and the blob masks. Runs in the background on several cores, skips the bins already done (or does again the days and bins you choose), shows the progress and the time left. The WHOI version (tag and commit) is recorded for each bin and goes to EcoTaxa as `process_feature_extractor` and `process_feature_extractor_release`. Then shows 12 images of a bin above their blob, to check the segmentation. | Done |
| 5 · EcoTaxa TSV and images | First what is still to check (warnings and flagged bins of steps 2 and 3). Then one zip per bin (`<cruise name>_<bin>.zip`, e.g. `pap2025new_D20250810T164958_IFCB225.zip`), made by `seastar ifcb_to_ecotaxa` in the background with the images, the features, the metadata of step 3 and the feature extractor version. The project information of step 1 is shown, with a link to change it. A box, checked by default, adds the blob of each image as a second image of the object (`img_rank` 1). Bins that already have their zip are skipped, or you choose days and bins to make again. The ROIs where WHOI finds no blob (`object_numblobs` 0, every feature 0) are not taken into account: they are left out of the table and the zip, and their number per bin is written to `sample_rois_without_blob` and to the log. Each feature file is checked first (one row per image), because SeaSTAR would make a zip without features ([issue #19](https://github.com/NOC-OI/seastar/issues/19)). Then **Upload to EcoTaxa**: type the EcoTaxa project ID, or create the EcoTaxa projects from the app: split into parts of at most 1,000,000 images (the default and the limit) (in time order, a bin is never split over two projects), titles proposed (`ifcb sn225 jc278 pap2025 continuous 1/3`…) and editable, private, empty or with the settings, taxonomy preset, sorting fields, members and contact of another project (shown in the table of the projects, and can be copied again later from any project); only the bins not yet in that project (or in another part of a project split in parts, `… 1/4`) are imported, with your own EcoTaxa login; the table of the EcoTaxa projects (bins, images expected, images already in EcoTaxa, first and last bin) stays on the page; each zip is tested before it is sent, and a damaged zip is named with how to make it again; a box imports the others again in update mode (metadata overwritten, annotations kept; EcoTaxa never replaces images this way). Still to add: a check of the column names and types of every table before the upload. | Done |
| 6 · BODC export | For the British Oceanographic Data Centre, in `07_bodc/`: `refs/<bin>.json` per bin (a UUID, kept when made again, and the SHA-256 of its `.adc`, `.hdr` and `.roi`) and `bodc_ifdo_metadata_<project>.xlsx`, the iFDO template filled with the header of the project (edited and saved on the page) and one row per bin: date and time, json, latitude, longitude and altitude (minus the depth) of step 3, UUID and SHA-256 of the json. After `bodc_submission_generator.py` (A. Baldwin, NOC). Runs in the background; bins whose json is newer than their raw files are not read again; bad bins left out unless asked. | Done |

## What each step writes and which step reads it

```mermaid
flowchart LR
    S1["1 · Project<br/>folders"] --> RAW[("01_raw/<br/>.hdr .adc .roi")]
    RAW --> S2["2 · Raw data QC"]
    S2 --> STATS[("02_raw_qc/bins_values.csv<br/>images, volume")]
    S2 --> QC[("02_raw_qc/bins_flags.csv<br/>QC flags, bad bins")]
    SHEET[("Sample spreadsheet")] --> S3["3 · Sampling metadata and QC"]
    RAW --> S3
    STATS -->|"figures"| S3
    S3 --> META[("03_metadata/metadata_for_ecotaxa_YYYYMMDD-HHMMSS.csv<br/>+ metadata_ecotaxa.json<br/>values and their types")]
    RAW --> S4["4 · Blobs and features extraction"]
    QC -->|"bad bins left out"| S4
    S4 --> FEAT[("05_blobs_features/<br/>features, blobs, WHOI version")]
    FEAT --> S5["5 · EcoTaxa TSV and images"]
    META -->|"sample_ and object_ columns"| S5
    QC -->|"sample_qc_ columns,<br/>bad bins left out"| S5
    RAW -->|"images"| S5
    S5 --> ZIP[("06_ecotaxa_tsv_images/zips/<br/>one zip per bin")]
```

When a file changes after a step that reads it, that step must be done again: for example, the EcoTaxa tables after
the spreadsheet is corrected and step 3 saved again. Step 1 and *Current status* warn about it (*Order of the steps*).

In every figure of steps 2 and 3, only the bins flagged for a reason that figure shows are coloured, and the legend names the reason. The figures are saved as PNG in `02_raw_qc/figures/` and `04_sampling_metadata_qc/figures/`: `sampling_metadata_*.png` for the sampling metadata of step 3 (map, salinity, temperature…), `bins_*.png` for the values of the IFCB itself (concentration, ROIs, triggers, humidity).

The step-by-step protocol, for the app and for the command line, with diagrams of what the pipeline does: [docs/PROTOCOL.md](docs/PROTOCOL.md).

## Command line with Python

Every step runs in Python, on Windows, Linux or WSL. Install once, from this folder (needs [git](https://git-scm.com), for WHOI ifcb-features and SeaSTAR):

```
cd IFCB2EcoTaxa
pip install -r requirements.txt
```

**Check the install.** Tested with Python 3.14 on Windows. This line must print `ok`:

```
python -c "import streamlit, ifcb_features, ifcbkit, seastartool; print('ok')"
```

**If a module is missing** (`No module named 'ifcb_features'`, `ifcbkit` or `seastartool`, in the app or in a script), its install failed. WHOI ifcb-features (with ifcbkit) and SeaSTAR are installed straight from GitHub, so check that `git --version` answers and that github.com can be reached from this computer, then run `pip install -r requirements.txt` again in this folder and read its error. On Windows, use the same Python as the app (`py -m pip …`, or the conda environment `ifcb_app` if there is one).

Then, for a cruise, in this order (`<project>` is the project folder, e.g. `Y:\ifcb_sn225_ce26008_ar7e_discrete`):

| Step | Command | Options |
|---|---|---|
| 1 · Create the project | `python scripts/create_project.py <parent folder> --serial 225 --cruise-id ce26008 --name ar7e --mode discrete --process-operator "Full Name"` | `<parent folder>` holds the projects (e.g. `Y:\`): the project is made inside it (`Y:\ifcb_sn225_ce26008_ar7e_discrete`). On an existing project, adds only its missing folders. Then copy the IFCB day folders (`DYYYYMMDD`) into `01_raw/` |
| Before each step | `python scripts/project_status.py <project> [<project> …]` | Bins, features and zips per day, the date of each step (raw data QC, features, metadata, EcoTaxa tables) and the steps done out of order: EcoTaxa zips older than their feature file, the metadata or the raw data QC, a spreadsheet changed after the metadata were saved, bins added after a step, and the warnings: incomplete bins, bins without features, no metadata, points to check, failed runs, WHOI version |
| 2 · Raw data QC | `python scripts/make_figures.py <project>` | Before the features: failed bins and gaps in `02_raw_qc/bins_qc_report_<YYYYMMDD-HHMMSS>.txt`, figures in `02_raw_qc/figures/`. Run it again after step 3 for the map and the environmental values |
| 2 · Image positions | `python scripts/show_positions.py <project> [<bin or day> ...]` | ROI x against ROI y of a bin; without a bin, the first 3 bins |
| 3 · Sampling metadata and QC | `python scripts/make_metadata.py <project> <spreadsheet> --mode continuous` | `--mode continuous` (underway, in situ) or `discrete` (Niskin, net) changes the mode of the project (default: the mode chosen in step 1, in `project.json`); one mode per project; in continuous mode the Niskin, station, volume, concentration factor and net fields are not asked for and get `not applicable` (concentration factor 1). Writes `03_metadata/metadata_for_ecotaxa_<YYYYMMDD-HHMMSS>.csv` (one row per bin, EcoTaxa column names) and prints the spreadsheet column used for each field and the points to check. Correct the spreadsheet (or choose the columns) and run it again: the file is written again, with the same file rules as the app (the first spreadsheet read moves to `archives/<name>_original_…`; with no spreadsheet given, the latest metadata_for_ecotaxa table is read: correct that one). `--check-only` only prints. `--map FIELD=COLUMN`, `--default FIELD=VALUE`, `--add-field oxygen:sample_oxygen:f:umol/kg:0:500`, `--sheet NAME`, `--bin-column COLUMN` |
| 4 · Blobs and features extraction | `python scripts/extract_features.py <project> --workers 8` | Skips the bins already done, so it can be run again after a stop. `--bins BIN_OR_DAY …`: only those bins (or days), done again. The bad bins of step 2 (`sample_qc_flag` 4 in `02_raw_qc/bins_flags.csv`: incomplete run, images lost) are left out, unless `--include-bad` (in the app: the box *Include the bad bins*, unchecked by default). |
| 4 · Blobs and features extraction | `python scripts/show_blobs.py <project> [<bin>]` | `--seed N` for other images, `--n 18` for more |
| 5 · EcoTaxa TSV and images | `python scripts/make_ecotaxa.py <project> --blobs` | The project information comes from step 1 (`project.json`); `--operator`, `--qcdby`, `--project-name`, `--ship`, `--cruise` replace it for one run. `--workers`; without `--blobs`, no blobs. `--bins BIN_OR_DAY …`: only those bins (or days), made again; a failure keeps the old zip `--include-bad`: also the bad bins of step 2 (left out by default). `--tables-only`: the table inside each zip already made is replaced by a new one (for example after corrected metadata or a new QC), much faster than new zips: same columns, `object_id`, `img_file_name` and `img_rank`, images kept; no table is written outside the zips. Only the zips whose new table differs (any row or value, apart from `process_date`/`process_time`) are written, unless `--all-tables` (in the app: *Zips to write: All of them*). |
| 6 · BODC export | `python scripts/make_bodc.py <project>` | Reads the header saved on the page of step 6 (`07_bodc/bodc_header.json`; the template's values the first time). `--bins BIN_OR_DAY …`: hashed again; `--include-bad`; `--workers` (files read at a time, 4) |
| Summary Classification per bin | `python scripts/summary_classification_per_bin.py --who Clayton -o summary.xlsx` | From EcoTaxa (read only; also on the *EcoTaxa statistics* page): one row per bin with Sample, Cruise, Concentration_factor, Latitude, Longitude, then one column per taxon = number of **validated** images (dubious, predicted and not classified left out). `--projects ID …` for chosen EcoTaxa projects; `--login EMAIL` if the token has expired |
| Annotation propagation | `python scripts/propagate_annotations.py --source ID [ID …] --target ID [ID …] [--overwrite] [--apply]` | Copies the validated and dubious annotations (category, status, annotator, date) of EcoTaxa projects into others (one into one, or the parts of a split project: each object goes to the target that holds it), matched by `object_id`, one import per target, through an import in update mode "Cla". Without `--apply`: preview only. Objects already annotated in the target are kept unless `--overwrite`; an image of another size is never copied. Record in `Documents/IFCB2EcoTaxa/annotation_propagation/`. Also the page *Annotation propagation* |
| Annotation backup | `python scripts/backup_annotations.py --projects ID [ID …] --dest FOLDER` (now), or `--create NAME --weekly DAY` / `--monthly N --at HH:MM` | A dated copy of the annotation table (validated and dubious objects: `object_id`, category, status, annotator, date, hierarchy) of EcoTaxa projects in a folder of your choice, now or by a Windows scheduled task (run at the next start if the computer was off). Also the page *Annotation backup* |
| Upload to EcoTaxa | `python scripts/upload_ecotaxa.py <project> --ecotaxa-id N` or `--parts` (the parts created in the app, `log/ecotaxa_parts.json`) | `--update`: also the bins already in EcoTaxa, in update mode (metadata overwritten, not the annotations nor the images). `--bins BIN_OR_DAY …`. Log in first in the app (EcoTaxa statistics page) |
| Blobs for zips made by `seastar ifcb_to_ecotaxa` | `python ifcb2ecotaxa/ecotaxa.py --blobs <project> <zip> [<zip> ...]` | Only for zips made without this pipeline (SeaSTAR run by hand): `make_ecotaxa.py --blobs` already adds them. Adds the WHOI blob of each image to the zip, as a second image of the same object (`img_rank` 1), so it can be seen in EcoTaxa next to the image. Running it twice adds nothing |

Every script has `--help`. The protocol gives examples and what each check means: [docs/PROTOCOL.md](docs/PROTOCOL.md).

## The app

<img src="docs/ifcb_app_icon.png" alt="IFCB2EcoTaxa app icon: the IFCB instrument, an arrow, and a grid of plankton vignettes" width="128" align="right">

The same six steps, one page each, in the menu on the left: **Current status** (one or several projects at once: bins, raw data QC, features, metadata and EcoTaxa tables with their dates, and the steps done out of order), group **Process pipeline** (steps 1 to 6), then group **EcoTaxa API**: **EcoTaxa statistics** (live and read only, with each person's own EcoTaxa account: classification progress of the IFCB projects, validated objects per taxon, living and not living), **Annotation propagation** (copies the validated and dubious annotations of EcoTaxa projects into others, for example the old parts of a split project into the new ones, after a preview with the images of both side by side) and **Annotation backup** (a dated copy of the annotation tables, now, every week or every month). The icon of each step tells where it stands for the project chosen: ✅ done, ⚠️ something to look at, ☐ to do, ⏳ running. **Browse…** buttons for the folders and the spreadsheet, progress bars, the figures and the images shown on the page.

On Windows:

1. Double-click `create_shortcut.bat` once: it puts an **IFCB2EcoTaxa** shortcut on the desktop.
2. Start the app from that shortcut. Keep the black window open while you use the app, and close it to stop the app.

The launcher (`start_ifcb_app.bat`) uses the conda environment `ifcb_app` when there is one, otherwise the Python of the computer. On the first start, it installs the requirements (Streamlit, pandas, Pillow, openpyxl, vl-convert, WHOI ifcb-features and SeaSTAR from the branch `feature/one-acquisition-per-bin` of [amandaelineau-stack/seastar](https://github.com/amandaelineau-stack/seastar), whose changes were merged into NOC-OI/seastar `main` ([#27](https://github.com/NOC-OI/seastar/pull/27)), until they are in a SeaSTAR release; an older SeaSTAR is replaced at start). Installing WHOI ifcb-features needs [git](https://git-scm.com).

On any system, after the install of the command line section: `python -m streamlit run app.py` in this folder.

The feature extraction and the EcoTaxa tables started from the app run as their own process. They go on if the browser tab is closed, as long as the computer stays on and awake. On one core, a bin of about 5,000 ROIs takes about 2 minutes to extract.

## Files

```
app.py                 starts the app (menu in three groups, icon of each step)
start_ifcb_app.bat     starts the app (installs what is missing)
create_shortcut.bat    desktop shortcut "IFCB2EcoTaxa"
requirements.txt
scripts/               the command line, one script per step (table above), and the API modules
ifcb2ecotaxa/          the shared code, no interface (project, metadata, qc, ecotaxa, ecotaxa_api) + common, ui
pages/                 the pages of the app
data/                  shared list of metadata fields, map outline, iFDO template, app icon
tests/                 tests, each run alone
docs/                  PROTOCOL.md, icon of the README
```

| File | Role |
|---|---|
| `scripts/create_project.py`, `project_status.py`, `make_figures.py`, `show_positions.py`, `extract_features.py`, `show_blobs.py`, `make_metadata.py`, `make_ecotaxa.py`, `upload_ecotaxa.py`, `make_bodc.py` | The command line, one script per step (table above). The app starts `extract_features.py`, `make_ecotaxa.py`, `upload_ecotaxa.py` and `make_bodc.py` itself |
| `scripts/summary_classification_per_bin.py`, `propagate_annotations.py`, `backup_annotations.py` | Additional modules through the EcoTaxa API; the token is kept in `Documents/.R/ecotaxa/token`, as the R package ecotaxarapi does (the password is never saved) |
| `scripts/make_icon.py` | Draws `data/ifcb_app.ico` and `docs/ifcb_app_icon.png` |
| `ifcb2ecotaxa/project.py` | Naming, creating and scanning a project folder |
| `ifcb2ecotaxa/metadata.py` | Builds `metadata_for_ecotaxa_<YYYYMMDD-HHMMSS>.csv` from the spreadsheet and the chosen columns, and the checks |
| `ifcb2ecotaxa/qc.py` | The quality check figures, used by the pages of steps 2 and 3 and by `make_figures.py` |
| `ifcb2ecotaxa/ecotaxa.py` | Changes the EcoTaxa zips made by SeaSTAR: blobs as `img_rank` 1 rows, renamed and added columns (also runs alone: table above) |
| `ifcb2ecotaxa/ecotaxa_api.py` | The EcoTaxa API calls (login, statistics, upload, annotations) |
| `ifcb2ecotaxa/common.py`, `ui.py` | Pieces shared by the pages: the project chosen, the background runs, where each step stands; the folder field with **Browse…** and the EcoTaxa project ID fields |
| `ifcb2ecotaxa/whoi/extract_slim_features.py` | Copied unchanged from WHOI ifcb-features v1.3.1 (MIT licence, `whoi/LICENSE`): this script is not part of the pip package |
| `pages/status.py` | The Current status page (`project.timeline`, also printed by `project_status.py`) |
| `pages/step1_project.py` … `pages/step6_bodc.py` | The pages of steps 1 to 6 |
| `pages/ecotaxa_api.py`, `annotation_propagation.py`, `annotation_backup.py` | The pages of the additional modules |
| `data/metadata_columns.csv` | The shared list of metadata fields: EcoTaxa column(s), type `f`/`t`, unit, value if empty, expected range. Columns added from the page are written here |
| `data/land-50m.json` | Land outline of the maps (Natural Earth 1:50m, public domain, from world-atlas, ISC licence), kept with the app so the maps work offline; the isobaths come from NOAA ETOPO1 (public domain), asked once per area and kept in `%LOCALAPPDATA%\ifcb_app\bathymetry` |
| `data/bodc_ifdo_template.xlsx` | The empty iFDO template of step 6 (from the JC282 submission) |
| `tests/test_project.py`, `test_metadata.py`, `test_ecotaxa.py`, `test_bodc.py`, `test_upload_ecotaxa.py` | Tests, each run alone: `python tests/test_project.py` … (no network drive and no EcoTaxa account needed) |

---

## Authors and credits

Amanda Elineau ([ORCID 0000-0001-6724-9095](https://orcid.org/0000-0001-6724-9095)), Hannah Baldwin
([0009-0000-4611-8758](https://orcid.org/0009-0000-4611-8758)), Emilie Houliez
([0000-0003-1670-6772](https://orcid.org/0000-0003-1670-6772)), Sophie Clayton
([0000-0001-7473-4873](https://orcid.org/0000-0001-7473-4873)), National Oceanography Centre, Southampton, United
Kingdom. Contact: Sophie Clayton.

Contributions (CRediT): AE: conceptualization, software, validation, visualization, writing – original draft.
HB: software (SeaSTAR), writing – review and editing. EH: methodology (quality control, table structure), data
curation (AR7E), writing – review and editing. SC: conceptualization, resources, supervision, funding acquisition,
writing – review and editing.

A paper describing IFCB2EcoTaxa is in preparation for *Frontiers in Marine Science* (Technology and Code):
Elineau A., Baldwin H., Houliez E., Clayton S. *IFCB2EcoTaxa: a reproducible, quality-controlled pipeline from
Imaging FlowCytobot raw data to EcoTaxa* (in preparation).

## Licence

GPL-3.0 (see `LICENSE`), as SeaSTAR. `whoi/extract_slim_features.py` is copied unchanged from
[WHOI ifcb-features](https://github.com/WHOIGit/ifcb-features) v1.3.1 (MIT licence, `whoi/LICENSE`). The BODC page
follows `bodc_submission_generator.py` by A. Baldwin (NOC).
