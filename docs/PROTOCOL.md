# IFCB → EcoTaxa processing protocol

How to take the data of one Imaging FlowCytobot (IFCB) cruise from the raw files to the files imported into
EcoTaxa, at the National Oceanography Centre. It covers the two ways of working:

- **the app** (Windows or Mac, in the web browser): every step, with the checks and the figures;
- **the command line** (Python): every step too, with the same checks and figures, for scripts or for a remote machine.

Tools: the IFCB → EcoTaxa app ([amandaelineau-stack/IFCB2EcoTaxa](https://github.com/amandaelineau-stack/IFCB2EcoTaxa)),
[WHOI ifcb-features](https://github.com/WHOIGit/ifcb-features) v1.3.1 for the features, and SeaSTAR
([NOC-OI/seastar](https://github.com/NOC-OI/seastar); the branch of pull request #22 until it is released) for
the EcoTaxa tables.

---

## 1. What the pipeline does

```mermaid
flowchart LR
    subgraph IFCB["IFCB bin (one sample)"]
        HDR[".hdr<br/>run settings,<br/>runTime, inhibitTime"]
        ADC[".adc<br/>one line per trigger,<br/>position of each image"]
        ROI[".roi<br/>the images"]
    end
    SHEET["Sample spreadsheet<br/>(CSV or Excel)<br/>lat, lon, depth, Niskin…"]

    IFCB --> S2["2 · Raw data QC<br/>failed bins, ROIs,<br/>triggers, humidity"]
    S2 -->|"failed bins moved out"| S3["4 · Blobs and features extraction<br/>WHOI ifcb-features v1.3.1"]
    S3 --> FEAT["30 features per image<br/>+ blob (outline) of each image"]
    SHEET --> S4["3 · Sampling metadata and QC<br/>same EcoTaxa columns<br/>for every cruise, checks,<br/>map and figures"]
    IFCB --> S4
    S4 --> META["metadata_for_ecotaxa_YYYYMMDD-HHMMSS.csv<br/>one row per bin"]
    FEAT --> S5["5 · EcoTaxa tables and images<br/>SeaSTAR"]
    META --> S5
    IFCB --> S5
    S5 --> ZIP["One zip per bin<br/>images + blobs + table"]
    ZIP -->|"import"| ECO[("EcoTaxa")]
```

| Step | What it does | App (menu Process pipeline) | Command line |
|---|---|---|---|
| 1 · Project | Creates or opens the project folder; per day, bins, features and zips; where each step stands | ✅ | `create_project.py`, `project_status.py` |
| 2 · Raw data QC | From the `.adc` and `.hdr` only: ROIs and volume of each bin, failed bins, gaps, the instrument (ROIs and triggers of the `.hdr`, humidity), the position of the ROIs of a bin | ✅ | `make_figures.py`, `show_positions.py` |
| 3 · Sampling metadata and QC | Turns the sample spreadsheet into `metadata_for_ecotaxa_<YYYYMMDD-HHMMSS>.csv`, with the shared EcoTaxa column names, lists the errors; map and environmental values against time and depth | ✅ | `make_metadata.py`, then `make_figures.py` |
| 4 · Blobs and features extraction | Measures 30 morphological features of every image and saves its blob (WHOI MATLAB-compatible); images above their blobs | ✅ | `extract_features.py`, `show_blobs.py` |
| 5 · EcoTaxa tables and images | What is still to check, then one zip per bin with images, blobs, features, metadata and versions | ✅ | `make_ecotaxa.py` |
| 6 · iFDO compliant export | Reference file per bin (UUID, SHA-256 of its raw files) and the iFDO spreadsheet, for a data centre | ✅ | `make_ifdo.py` |

### What each step writes and which step reads it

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
    FEAT --> S5["5 · EcoTaxa tables and images"]
    META -->|"sample_ and object_ columns"| S5
    QC -->|"sample_qc_ columns,<br/>bad bins left out"| S5
    RAW -->|"images"| S5
    S5 --> ZIP[("06_ecotaxa_tsv_images/zips/<br/>one zip per bin")]
```

When a file changes after a step that reads it, that step must be done again: for example, the EcoTaxa tables after
the spreadsheet is corrected and step 3 saved again. Step 1 and *Current status* warn about it (*Order of the steps*).

The raw data are checked before the features, so that no time is spent extracting bins that failed. The app and the
scripts use the same code and write the same files, so a project can be started in one and finished in the other.
On the command line nobody looks at the column choices of step 3 before they are used: the script prints them, so
read them, and read the checks it prints before step 5.

In the app, the menu on the left has three groups: **Current status** (where one or several projects stand, with
the date of each step and the steps done out of order), **Process pipeline** (steps 1 to 6) and **EcoTaxa API**. The icon of each step tells where it stands: ✅ done, ⚠️ something to look at, ☐ to do, ⏳ running.

---

## 2. The project folder

One folder per cruise and instrument, named `ifcb_sn<serial>_<cruise ID>_<name>_<samplingmode>`, e.g. `Y:\ifcb_sn225_ce26008_ar7e_discrete`: the sampling mode (`continuous` or `discrete`) ends the name, as a cruise with both is two projects. Projects made before 9 December 2026 have no mode in their name (e.g. `Y:\ifcb_sn225_ce26008_ar7e`).

```
ifcb_sn225_ce26008_ar7e/
├── project.json                             the sampling mode of the project (step 1)
├── 01_raw/D<yyyymmdd>/<bin>.hdr .adc .roi     the IFCB files, as copied from the instrument
├── 02_raw_qc/                             step 2
│   ├── bins_values.csv                         images, volume analysed, instrument values of each bin
│   ├── bins_flags.csv                           the flags, put in the EcoTaxa tables
│   ├── bins_qc_report_<YYYYMMDD-HHMMSS>.txt                 the bins that look failed and the gaps
│   └── figures/bins_*.png          instrument figures
├── 03_metadata/
│   ├── archives/                       <name>_original_<YYYYMMDD-HHMMSS> (UTC; your spreadsheet, moved there at the
│   │                                   first Save, never changed, one per project), the older metadata_for_ecotaxa_*
│   ├── metadata_for_ecotaxa_<YYYYMMDD-HHMMSS>.csv  written by step 3 (UTC time of the Save)
│   └── metadata_ecotaxa.json                 its column types and the choices made
├── 04_sampling_metadata_qc/                        step 3
│   ├── sampling_metadata_qc_report_<YYYYMMDD-HHMMSS>.txt             the points to check, with their spreadsheet rows
│   └── figures/sampling_metadata_*.png               map and environmental values
├── 05_blobs_features/                              step 4
│   ├── features/D<yyyymmdd>/<bin>_features_v4.csv        (+ multiblob/)
│   ├── blobs/D<yyyymmdd>/<bin>_blobs_v4.zip
│   ├── feature_extractor_versions.csv        WHOI version used for each bin
│   └── figures/blobs_<bin>_seed<n>.png       images above their blobs (show_blobs.py)
├── 06_ecotaxa_tsv_images/                               step 5
│   └── zips/<name>_<bin>.zip                 the files to import into EcoTaxa
├── 07_ifdo/                                  step 6: iFDO compliant export (07_bodc/ in older projects)
└── log/                                      what each run did (see section 7)
```

Every date-time in a file name (spreadsheet versions, metadata file, QC reports, logs) is `YYYYMMDD-HHMMSS` in UTC.
A bin is named `D<yyyymmdd>T<hhmmss>_IFCB<serial>`, the time the IFCB started analysing it (UTC). It needs its
three files. Failed acquisitions and bead runs should be moved out of `01_raw/` (for example to
`Failed_acquisitions_rawdata/` and `raw_beads/`) before step 4: step 2 helps to find them.

---

## 3. Before you start

### App (Windows)

1. Install [git](https://git-scm.com) and Python 3.11 or newer (or Miniconda).
2. Get the code: `git clone https://github.com/amandaelineau-stack/IFCB2EcoTaxa.git`.
3. Double-click `IFCB2EcoTaxa\create_shortcut.bat` once: an **IFCB2EcoTaxa** shortcut appears on the desktop.
4. Start the app from the shortcut. On the first start, the launcher installs the requirements (a few minutes).
   Keep the black window open while you use the app; close it to stop the app.

### App (Mac, not tested yet)

1. Install [git](https://git-scm.com) and Python 3.11 or newer (python.org or `brew install python`), or Miniconda.
2. Get the code: `git clone https://github.com/amandaelineau-stack/IFCB2EcoTaxa.git`.
3. Double-click `IFCB2EcoTaxa/start_ifcb_app.command` in the Finder. It uses the conda environment `ifcb_app` when
   there is one, otherwise it makes its own Python environment in `IFCB2EcoTaxa/.venv` and installs the requirements
   there (first start only, a few minutes). Keep the Terminal window open while you use the app; close it to stop the app.
   To start it from the Dock, drag the file there.
4. Not on a Mac yet: the weekly or monthly annotation backups (they are Windows scheduled tasks); a backup now works.

### Command line (Windows, Linux or WSL)

```bash
git clone https://github.com/amandaelineau-stack/IFCB2EcoTaxa.git
cd IFCB2EcoTaxa
pip install -r requirements.txt        # in a conda environment or a venv
```

Run the scripts from `IFCB2EcoTaxa`. Each script prints its help with `--help`.

---

## 4. Protocol with the app

```mermaid
flowchart TD
    A([Start the app from the desktop shortcut]) --> B["1 · Project<br/>Browse… or Create a new project"]
    B --> C{"Every day: bins = complete bins?"}
    C -->|no| C1["Copy the missing .hdr/.adc/.roi,<br/>or move the bin out of 01_raw/"] --> B
    C -->|yes| R["2 · Raw data QC<br/>Read the raw data, look at the flagged bins,<br/>the figures and the image positions"]
    R --> R1{"Failed bins?"}
    R1 -->|yes| R2["Move them out of 01_raw/<br/>(e.g. Failed_acquisitions_rawdata), Rescan"] --> R
    R1 -->|no| E["3 · Choose the spreadsheet, map its columns,<br/>Save the metadata for the EcoTaxa tables"]
    E --> F{"Points to check?<br/>a point far from the others?"}
    F -->|yes| F1["Correct the spreadsheet<br/>(typos in bin names, values…)"] --> E
    F -->|no| D["4 · Run the feature extraction<br/>(background, ~2 min per bin per core),<br/>look at the images and their blobs"]
    D --> I["5 · Bins to look at first: nothing left?<br/>Project information of step 1,<br/>blobs box → Package tables and images"]
    I --> K([Import the zips into EcoTaxa])
    I --> L["6 · iFDO compliant export: header of the project,<br/>reference files and iFDO spreadsheet"]
```

One page per step, in the menu on the left (group **Process pipeline**). The project chosen in step 1 stays chosen on the
other pages; each page shows it at the top, with a **Rescan** button.

### Step 1 · Project

- **Existing project:** *Open an existing project* → **Browse…** → the project folder. The title turns green when
  the folder has all the standard sub-folders; otherwise click **Create the missing folders**.
- **New cruise:** *Create a new project* → serial number (e.g. `225`), cruise ID (`ce26008`), name (`ar7e`), the
  folder that holds the projects (`Y:\`) → **Create project**. Then copy the IFCB day folders into `01_raw/`.
- **Project information**, the same for every bin, saved in `project.json` by **Save the project information** (typed values are lost without it) and written to every EcoTaxa
  table in step 5: **IFCB operated by** (who ran the IFCB, `sample_operator`, required), **Metadata checked by**
  (`sample_meta_qc_by`), **Data processed by** (who processes the data with this pipeline, `process_operator`), full
  names of at least 5 characters (SeaSTAR); **Research project** (`sample_project`: the research project or programme, not the EcoTaxa project; e.g. `ce26008_AR7E`), **Ship**
  (`sample_ship`), **Cruise** (`sample_cruise`). Project and cruise are proposed from the project name; older projects
  get the names typed in step 5 before 2026-12-14. SeaSTAR's `acq_operator`, the same as `sample_operator`, is removed
  from the tables.
- **Where the project stands**: one line per step, with its icon and what is left; click a step to open it.
- Check the table per day: the numbers of **bins** and **complete bins** must be equal. Days where the numbers differ
  are highlighted. After copying new data, click **Rescan the project**.

### Step 2 · Raw data QC

- Click **Read the raw data** if the page asks: it reads the `.adc` and `.hdr` of the bins not read yet (about 25 s
  per bin on the network drive; the feature extraction also reads them). A bar shows the bins read and the time
  left. It is saved every 20 bins: if the page is left, the next run goes on from there.
- The page then writes `02_raw_qc/bins_flags.csv` (put in the EcoTaxa tables by step 5) and the report
  `02_raw_qc/bins_qc_report_<YYYYMMDD-HHMMSS>.txt`, again each time the results change: nothing to click.
- Read the bins flagged 4 (bad value) and their causes, e.g. *11 bins flag 4 (bad value): few ROIs per trigger 7,
  incomplete run 4* (the checks are in section 6 below; *What each check means* on the page).
  **Move the failed acquisitions out of `01_raw/`** (e.g. to `Failed_acquisitions_rawdata/`) and click **Rescan**, so
  that step 4 does not spend time on them.
- Look at the figures against time: concentration in ROIs mL⁻¹, ROIs recorded (`roiCount` of the `.hdr`), triggers
  (`triggerCount`), humidity. ROIs well under the triggers: ROIs lost (*Few ROIs per trigger*). **In each figure, only the bins flagged
  for a reason that figure shows are coloured, and the legend names the reason** (a bin with several reasons takes
  the colour of the main one). Hover a point: *to check* lists every reason of the bin. Drag to pan, Shift + mouse
  wheel to zoom, double-click to go back.
- Look at **Position of the images in the camera field** (ROI x against ROI y of one bin):
  the ROIs should form one compact band. Spread out or moved, the flow is bad (blocked needle, pump). The cut images
  and the position and width of the stream are not computed any more: not accurate yet (a long chain wider than the
  camera field counted as cut), to be worked out with the NOC IFCB QC procedure.
- The table of step 2 has one row per bin and one column per value measured; red cells are bad (flag 4), grey
  cells not checked (flag 9). The flags are the SeaDataNet L20 flags (managed by BODC): 1 good value, 3 probably bad value, 4 bad value,
  9 missing value. Only the well-established checks, none compared with the rest of the cruise (a whole cruise with a
  problem would look good): *Incomplete run* (run time < half the expected, 1200 s per 5 mL of the `SyringeSampleVolume`
  of the `.hdr`, or of `altSyringeSampleVolume` when `sampleType` is Alternative) and *Few ROIs per trigger* (`roiCount` / `triggerCount` of the `.hdr` under 0.85), both bad (4). The other
  values (ROIs, volume, humidity) are given without a flag; the NOC IFCB QC
  procedure, in development, will add checks. *Gap in the sampling* is not a flag, and is not applicable to discrete
  samples (Niskin bottles analysed in batches): it is not checked once step 3 is saved in discrete mode. *Why each bin is flagged* gives each reason with its values.
- The result of the checks is saved in `02_raw_qc/bins_flags.csv` and goes into the EcoTaxa tables. One bin = one EcoTaxa sample = one acquisition (SeaSTAR makes one acquisition per bin, `acq_id` = the bin). In EcoTaxa an acquisition is a subsample, and an IFCB sample is never split (one Niskin bottle, one net, one stretch of continuous sampling = one bin), so since 2026-12-14 (Amanda Elineau, after the EcoTaxa team) every value of the bin is a `sample_` column: the sampling (position, depth, continuous, Niskin or net, environment), how the instrument was set up for the run (the settings and counts of the `.hdr`, written `acq_` by SeaSTAR and renamed by step 5: `sample_sample_type`, `sample_camera_gain`, `sample_syringe_sample_volume_ml`, PMT voltages and thresholds (`sample_pmt_a_high_voltage_v`…) and their `alt_` versions, `sample_trigger_count`, `sample_roi_count`) and the checks of the run. Only `acq_id` (= the bin) stays `acq_`; the instrument and its serial number (SeaSTAR's `acq_instrument` and `acq_sn`, the instrument, not the sample) become `process_acq_instrument` (`IFCB`) and `process_acq_instrument_sn` (the number only, e.g. `225`). The `process_` columns are in this order: id, instrument, serial number, pixel size, feature extractor and versions (WHOI, SeaSTAR, this pipeline), QC procedure, date, time, operator. `object_` = each image with the values of its trigger (`object_peak_a_v`, `object_time_of_flight_us`…; every number column ends with its unit).
  The check columns: the volume analysed (`sample_volume_analyzed_ml`, for concentrations); the run time
  (`sample_qc_run_time_s`) with its flag; the flag of the ROIs per trigger (`sample_qc_images_per_trigger_flag`: the ratio
  is `sample_roi_count` / `sample_trigger_count` of the same table, so it is not repeated); the worst flag of the bin
  (`sample_qc_flag`), its causes (`sample_qc_flag_causes`, `ok` if none) and the procedure (`process_qc_procedure`, the same text for every bin); the hours
  without a bin before the bin (`sample_qc_gap_before_h`, a check of the deployment, 0 if no gap, no flag; empty for discrete samples). The checks
  to come with the NOC IFCB QC procedure (cut images, core sample stream, ROIs per trigger, saturated signal) are
  for version 2: no empty column is reserved for them. EcoTaxa accepts 60 free `sample_` columns: about 56 for
  PAP2025, 51 for AR7E (step 5 warns above 60). History: `acq_qc_` columns from 2026-12-07 to 12-14, `sample_acq_qc_`
  from 2026-11-25 to 12-07, `sample_qc_` before (SeaSTAR then made one acquisition per trigger). Doubtful bins are
  known before the classification, and can be filtered in EcoTaxa (e.g. `sample_qc_flag` = 1). A later QC procedure
  can write the same file: step 5 only reads it. EcoTaxa accepts 60 `sample_` columns: step 5 warns if a project
  could get more.

### Step 3 · Sampling metadata and QC

The page has four framed blocks, in order: **A** your spreadsheet (its latest version), **B** the matching of its
columns to the EcoTaxa columns (settings), **C** the checks, **D** the preview of what will be written, then Save.

1. **A · Your spreadsheet**: **Browse…** → the sample spreadsheet (CSV or Excel; choose the sheet). It needs one row
   per bin and a column with the bin name; the app finds that column. *Look at the spreadsheet* shows its first rows.
   **Versions of the spreadsheet** (Amanda, 2026-12-14). At the first **Save** your spreadsheet moves, never changed,
   to `archives/<name>_original_<YYYYMMDD-HHMMSS>` (UTC; copied if it was outside the project): one original per
   project. The root of `03_metadata/` then holds only `metadata_for_ecotaxa_<YYYYMMDD-HHMMSS>.csv` and
   `metadata_ecotaxa.json`. That table is used by the EcoTaxa tables AND is the one to correct: the field points to it;
   open it in Excel, correct, Save again (its columns have the EcoTaxa names, the app matches them by name). Each Save
   writes a new table; the older one goes to `archives/` with its `.json`. A Save that changes nothing changes no file.
   A spreadsheet chosen later goes to `archives/<name>_<YYYYMMDD-HHMMSS>` (never a second original). To add a column
   left out, choose the original in `archives/` again. (`<name>_original` without date-time at the root, from before
   14 December 2026: moved to `archives/` at the next Save.)
2. **B · Match the columns**: three tabs, each validated with its own button (nothing is written before Save):
   - **➕ To add** (yellow): the columns of the spreadsheet not used yet; for each, the closest field of the list is proposed
     first (`sal`, `sal_corrected`, `Salinity (PSS)` are all `sample_salinity_pss`, in place of the column it uses
     now, e.g. `lat_corrected` instead of `lat`); otherwise a new EcoTaxa column (`sample_…`, type, unit) to correct
     if needed. Tick **Use** → **Use the ticked columns**. Unticked columns stay out of the EcoTaxa tables.
   - **✅ Used**: the columns of the spreadsheet used; check them; choose another column, change **If empty**, or untick
     **Use** to leave a column out (it goes back to *To add*) → **Apply the changes**. One column per field.
   - **∅ Not in the spreadsheet**: the EcoTaxa columns of the list your spreadsheet does not have, for information: they get **If empty** for every
     bin (5 m for the depth of the underway intake) → **Apply the values if empty**. Only the ones with a value go into the
     EcoTaxa tables (✅ in *In the EcoTaxa tables*); a column without a value is left out of the tables.
   `make_metadata.py` prints the unused columns with a ready `--map` (or `--add-field`) line.

   **Sampling mode**: a basic information of the project, chosen in step 1 (when the project is created, or changed
   there later) and saved in `project.json` at the root of the project; block A only shows it. On the command line:
   `create_project.py --mode`, or `make_metadata.py --mode continuous|discrete`, which changes it. One mode per project: a cruise with both continuous and discrete samples is two projects.
   - *Continuous sampling* (underway intake, in situ; the default): the fields of discrete samples are not asked for
     (column `sampling` of `metadata_columns.csv`: Niskin date, time, bottle, CTD cast, Niskin salinity, station,
     initial and final volumes, concentration factor, net name and mesh). They are written anyway, so every cruise
     has the same columns: `not applicable` for text, `sample_concentration_factor` = 1, other numbers empty; never
     counted as missing. Spreadsheet columns that look like them are left out (listed). `sample_sampling_type` =
     `continuous`.
   - *Discrete sampling (Niskin, net)*: every field is asked for. A row with a net value (`sample_net_name`,
     `sample_net_mesh_um`) is a net sample (`sample_sampling_type` = `net`), its Niskin fields `not applicable`;
     otherwise a Niskin sample (`niskin`), its net fields `not applicable`. Empty for a bin not in the spreadsheet.
     Initial and final volumes apply only to a concentrated sample: concentration factor 1, they do not apply (left
     empty, not counted as missing, even if the spreadsheet gives them); factor above 1, both are required (else the
     bin is flagged 9 and the check *Volumes of a concentrated sample* lists it). Number columns stay empty rather than
     `not applicable`: EcoTaxa takes no text in a `[f]` column.
   Choices saved before the modes: discrete if a Niskin field had a column, else continuous.
   A field added by mistake, or to correct: see the **Shared list of EcoTaxa columns** below.
3. **C · Points to check and correct**: read the **points to check** (also in `04_sampling_metadata_qc/sampling_metadata_qc_report_<YYYYMMDD-HHMMSS>.txt` once written). They do not stop the EcoTaxa
   tables: every bin gets its row, and three columns say how complete it is, `sample_metadata_flag` (1 every field
   filled, 3 a doubtful value: out of range, position jump, repeated coordinate, Niskin time after the analysis,
   concentration factor; 9 a value missing or the bin not in the spreadsheet; SeaDataNet L20 flags, as the QC),
   `sample_metadata_flag_causes` (why, e.g. `Out of range: salinity; Position jump`, `ok` if none) and
   `sample_metadata_missing` (the empty fields, `ok` if none). The classification can start in EcoTaxa; once the
   spreadsheet is corrected, save step 3 again and make these bins again in step 5 (*Chosen days or bins*, *Replace them*). A bin added
   to `01_raw/` after step 3 gets its date, time and values *If empty*, flagged 9.

| Check | What to do |
|---|---|
| Bin name typo? | Correct the bin name in the spreadsheet: the app gives the bin of `01_raw/` it most likely is |
| Bin without metadata | Add its row, or accept the values *If empty*: its EcoTaxa table is made anyway, flagged |
| Bin not in 01_raw/ | A row for a bin that does not exist: remove it or find the bin |
| Not a number / Out of range | Correct the value (ranges are in `metadata_columns.csv`) |
| Position jump | A latitude or longitude typo, or a Niskin sample without its Niskin date and time |
| Repeated coordinate | Continuous mode only: the latitude or the longitude is exactly the one of the bin before while the other changed, so one was probably copied (e.g. at midnight when joining the ship navigation) |
| Niskin after analysis | The Niskin date or time is wrong |
| Same bin in several rows | Keep one row |

   **D · Preview** has a box *Compare with other EcoTaxa tables*: the metadata columns of the preview (names and
   `[f]`/`[t]`; not the columns added by steps 2 and 5) against ONE EcoTaxa table of this project (if step 5 was run)
   and of each project `ifcb_…` of a folder chosen with **Browse…** (Y:\ by default, or one project). Only the first two
   rows of a table are read (in a zip, its .tsv only), and only this box is reloaded: about 40 s for the 15 IFCB projects of Y:. It lists, per
   project, the number of differences, then the columns missing somewhere or of another type, so that every project
   gets the same column names and types before the tables are made.

4. **E · Save the metadata for the EcoTaxa tables.** Nothing is saved before this click: the page only shows the
   preview and the checks. The block says whether the preview is saved: red *Not saved yet*, orange *the preview
   differs from the saved file*, green *Saved*. It writes `03_metadata/metadata_for_ecotaxa_<YYYYMMDD-HHMMSS>.csv`
   (UTC time of the Save; the older one goes to `archives/`), which step 5 puts in the EcoTaxa tables.
   The maps and figures of the page are written as PNG (`04_sampling_metadata_qc/figures/`) only once the preview is
   saved: written at each change of the preview, they made every click wait.
   Correct the spreadsheet and choose it again until the list is empty or explained, and click again after each
   correction.

Rules applied to every cruise:

- Depth: 5 m by default, the spreadsheet value wins; written to `sample_depth_min_m/max_m` **and**
  `object_depth_min/max`.
- `object_date/time` and `sample_date/time`: the time the IFCB analysed the bin (from its name). The Niskin
  sampling time goes to `sample_niskin_date/time`. Dates and times are always text `[t]`.
- **⚙️ Shared list of EcoTaxa columns (all the projects)** (at the bottom of the page): **+** adds a field (name starting with `sample_`, type,
  unit, expected range), the bin deletes the selected rows, a double-click changes a cell; then **Save the list**.
  The list is checked first and is shared by every project. On the command line: `--add-field`, `--remove-field`.

Then, on the same page, **Sampling metadata: map, and each value against time and depth**: the map, and the particle concentration and every numeric field against
time and depth (in continuous mode, not the fields of discrete samples, such as the concentration factor, 1 for every bin). As in step 2, a point is coloured only in the figures that show its problem, with the reason in the
legend (e.g. *Out of range* in the salinity, *Position jump* on the map). A point far from the others is often a typo.
The figures of steps 2 and 3 are saved automatically in `02_raw_qc/figures/` and `04_sampling_metadata_qc/figures/`.

### Step 4 · Blobs and features extraction

- The page shows the WHOI version installed (e.g. `v1.3.1 (commit 1d0687e)`) and tells you when WHOI has
  published a newer release. Keep one version for the whole cruise.
- **Include the bad bins** (unchecked by default): the bins flagged bad in step 2 (flag 4) are not processed
  unless it is checked. The menu, step 1 and *Current status* count them apart.
- **Bins**: *All bins* or *Chosen days or bins*; then the bins already done: *Skip them* (the default) or *Replace them (overwrite)*, to
  extract them again (for example a bin that failed).
- Choose the number of cores (leave one or two free) → **Run the feature extraction**.
- The extraction runs in its own process: you can close the tab, but the computer must stay on and awake. The
  progress bar and **Stop** come back when you reopen the page. Bins already done are skipped, so a stopped
  run can simply be started again.
- Then look at **Images and their blobs**: the blob should cover the particle, not the background or a bubble.

### Step 5 · EcoTaxa tables and images

- **ROIs without blob are not taken into account**: after SeaSTAR, the objects where WHOI found no blob
  (`object_numblobs` 0, every feature 0, often a faint particle or noise: about 1 % of the ROIs for PAP2025) are removed from the
  table and the zip; their number per bin goes to `sample_rois_without_blob` (just after `sample_roi_count`, which
  still counts them) and to the log ("N ROIs without blob left out").
- **Bins to look at first** lists the warnings (bins left out, no metadata, runs that failed) and every bin still
  flagged in steps 2 and 3, with its reasons. Correct what can be corrected first.
- The **project information** of step 1 (operator, checker, processor, project, ship, cruise) is shown, with a link to
  change it; the button stays disabled while the operator is missing.
- Keep **Add the blob of each image as a second image (img_rank 1)** checked, unless blobs are not wanted.
- **Include the bad bins** (unchecked by default), as in step 4.
- **Bins**: *All bins* or *Chosen days or bins*; then the bins already done: *Skip them* (the default) or *Replace them (overwrite)*, for example the bins
  whose row of the spreadsheet was corrected (save the metadata of step 3 again first). The new zip replaces the old one only once
  it is complete.
- **Package tables and images.** It runs in the background like step 4. Zips already made are skipped, unless chosen.
- Before SeaSTAR, each feature file is checked: a `roi_number` column and one row per image. A bin that fails gets
  no zip and is listed with the reason: extract its features again. (SeaSTAR itself would make a zip without any
  feature: [issue #19](https://github.com/NOC-OI/seastar/issues/19).)

```mermaid
sequenceDiagram
    participant P as Page (step 5)
    participant M as make_ecotaxa.py
    participant S as SeaSTAR ifcb_to_ecotaxa
    participant B as ecotaxa.add_blobs
    P->>M: start (operator, project, ship, cruise, blobs)
    loop each bin without its zip
        M->>M: one-row metadata and version files for the bin
        M->>S: .hdr .adc .roi + features + metadata + --bindcol
        S-->>M: <NAME>_<bin>.zip (images + ecotaxa_<bin>.tsv)
        opt blobs checked
            M->>B: add the blob of each image (img_rank 1)
        end
        M-->>P: progress (log/ecotaxa_status.json)
    end
```

Each object of the EcoTaxa table has two rows when blobs are added: the image (`img_rank` 0) and its blob
(`img_rank` 1), with the same `object_id` and the same values.

```mermaid
sequenceDiagram
    participant P as Page (step 5)
    participant M as make_ecotaxa.py
    participant S as SeaSTAR ifcb_to_ecotaxa
    participant B as ecotaxa.add_blobs
    P->>M: start (operator, project, ship, cruise, blobs)
    loop each bin without its zip
        M->>M: one-row metadata and version files for the bin
        M->>S: .hdr .adc .roi + features + metadata + --bindcol
        S-->>M: <NAME>_<bin>.zip (images + ecotaxa_<bin>.tsv)
        opt blobs checked
            M->>B: add the blob of each image (img_rank 1)
        end
        M-->>P: progress (log/ecotaxa_status.json)
    end
```

Each object of the EcoTaxa table has two rows when blobs are added: the image (`img_rank` 0) and its blob
(`img_rank` 1), with the same `object_id` and the same values.

### Step 6 · iFDO compliant export

For an iFDO compliant export to a data centre, in `07_ifdo/` (`07_bodc/` in a project made before 17 December 2026: still used, nothing is moved). Fill in and **Save the header** of the project (at least image-project, image-context and image-event; check the abstract), then **Write the iFDO files**: a reference file `refs/<bin>.json` per bin (a UUID, kept when made again, and the SHA-256 of its `.adc`, `.hdr` and `.roi`) and `ifdo_metadata_<project>.xlsx`, one row per bin with the positions and depths of step 3. It runs in the background; every raw file is read in full, so count about the time of the raw data QC on a network drive.

### Annotation propagation (additional module)

Copies the annotations of EcoTaxa projects into other EcoTaxa projects, for example from the old EcoTaxa projects of
a cruise into the projects of its new zips, so that nothing classified by hand is lost. One project into another, or
the parts of a split project into the new parts: each object goes to the target that holds the same `object_id`.
Page *Annotation propagation* (menu *EcoTaxa API*; the targets proposed are the EcoTaxa projects created in step 5
for the open project), or:

```
python scripts/propagate_annotations.py --source 20688 20687 20685 20020 --target 24544 24545 24546 24547 24548          # preview
python scripts/propagate_annotations.py --source 20688 20687 20685 20020 --target 24544 24545 24546 24547 24548 --apply  # copy
```

- The page runs the preview and the copy in the background (they go on if the tab is closed; hourglass in the menu)
  and shows one row per project: objects, read, to copy, copied, state (e.g. *EcoTaxa import: 40 %*).

- What is copied: the **validated and dubious** objects of the source, with the 7 columns of EcoTaxa's "just
  annotations" export: `object_annotation_status`, `_person_name`, `_person_email`, `_date`, `_time`, `_category`,
  `_category_id` (`object_annotation_hierarchy` is made by EcoTaxa at export, not imported).
- Objects are matched by `object_id` = bin name + ROI number (in EcoTaxa `img_file_name` becomes an internal path, different in each project).
- The preview counts, for each object: *copied* (predicted or not classified in the target), *kept* (validated or
  dubious there with another category; *overwritten* with the box *Overwrite the annotations already in the target*,
  `--overwrite`), *already the same*, *image differs* (same `object_id`, image of another size: not the same object,
  never copied), *not in the target* (e.g. a ROI without blob, left out of the new zips).
- Visible check: 8 objects drawn at random, the image of the source next to the image of the target; the copy button
  stays disabled until *I have looked at the images above: they are the same objects* is ticked.
- The copy is an EcoTaxa import in update mode "Cla" of a table `object_id` + these 7 columns, so the annotator and
  the date of each annotation are kept (not replaced by yours).
- Every run has a folder `Documents/IFCB2EcoTaxa/annotation_propagation/<date>_<sources>_to_<targets>/`: `status.json`
  (the progress of each project), `plan.csv` (every object, what happens to it and its target project),
  `source.json` (the annotations to copy) and, after the copy, `ecotaxa_annotations_<target>.tsv` (one table per
  target, one EcoTaxa import each).

### Annotation backup (additional module)

A dated copy of the annotation table of EcoTaxa projects (one project, or the parts of a split project) in a folder of
your choice (proposed on the page: `annotations_bup/` of the IFCB project chosen in step 1), now, every week (day and time) or every month (day 1 to 28 and time). Page *Annotation backup* (menu
*EcoTaxa API*), or:

```
python scripts/backup_annotations.py --projects 24544 24545 --dest "Y:\ifcb_sn225_jc278_pap2025_continuous\annotations_bup"   # now
python scripts/backup_annotations.py --create PAP2025 --projects 24544 24545 --dest "Y:\ifcb_sn225_jc278_pap2025_continuous\annotations_bup" --weekly MON --at 18:00
python scripts/backup_annotations.py --list
python scripts/backup_annotations.py --delete PAP2025
```

- One file per project and per backup, `<project ID>_<title>_annotations_<YYYYMMDD-HHMMSS UTC>.tsv`, older files kept:
  `object_id` (bin name + ROI number, e.g. `D20250529T092035_IFCB225_00182`: the original id of the import tables,
  `orig_id` in EcoTaxa), the 7 annotation columns above and
  `object_annotation_hierarchy`, for every validated or dubious object. It can be imported again (update,
  classification) into any EcoTaxa project holding the same bins.
- A weekly or monthly backup is a Windows scheduled task (*IFCB2EcoTaxa annotation backup - <name>*) that runs even
  with the app closed. If the computer is off or asleep at that time, Windows runs it as soon as it is on again
  (late, not lost). It needs the folder (VPN for Y: or X:) and a valid EcoTaxa login at that time; the result of the
  last run (or the error: login expired, folder not reachable) is shown on the page.
- Saved backups and their last result: `Documents/IFCB2EcoTaxa/annotation_backup/<name>.json`.

---

## 5. Protocol on the command line

```mermaid
flowchart LR
    N["python scripts/create_project.py &lt;parent&gt;<br/>--serial --cruise-id --name"] --> A
    S["python scripts/project_status.py &lt;project&gt;<br/>(before each step)"] -.-> A
    A["Project folder<br/>with 01_raw/"] --> R["2 · python scripts/make_figures.py<br/>python scripts/show_positions.py"]
    R --> C["3 · python scripts/make_metadata.py<br/>&lt;project&gt; &lt;spreadsheet&gt;<br/>then make_figures.py"]
    C --> B["4 · python scripts/extract_features.py<br/>&lt;project&gt; --workers N"]
    B --> D["5 · python scripts/make_ecotaxa.py &lt;project&gt;<br/>--blobs"]
    D --> E["06_ecotaxa_tsv_images/zips/*.zip"]
    F["Zips made earlier with<br/>seastar ifcb_to_ecotaxa"] --> G["python ifcb2ecotaxa/ecotaxa.py --blobs<br/>&lt;project&gt; &lt;zips&gt;"]
```

### Create the project

```bash
python scripts/create_project.py Y:\ --serial 225 --cruise-id jc278 --name pap2025new --mode continuous
```

- The first argument, `Y:\` here, is the **parent folder**: the folder that holds the projects, not the project
  itself. The project folder is made inside it, named from `--serial`, `--cruise-id` and `--name`
  (`ifcb_sn<serial>_<cruise id>_<name>_<samplingmode>`, `--mode continuous` by default). On a local disk: `python scripts/create_project.py D:\IFCB --serial 225 ...` makes
  `D:\IFCB\ifcb_sn225_jc278_pap2025new\`.
- Creates `Y:\ifcb_sn225_jc278_pap2025new\` with the standard folders (section 2). If the project already exists, only
  its missing folders are created; nothing already there is changed.
- Then copy the day folders (`DYYYYMMDD`) of the IFCB into `01_raw/`.

### Where the project stands

```bash
python scripts/project_status.py Y:\ifcb_sn225_jc278_pap2025new
python scripts/project_status.py Y:\ifcb_sn225_jc278_pap2025new Y:\ifcb_sn225_ce26008_ar7e
```

- Then the date of each step (raw data QC, features, metadata, EcoTaxa tables), the bins of each flag with their causes
  (e.g. *4 bins flag 3 (probably bad value): position jump 2, repeated coordinate 2*; a bin with several causes counts
  once in the bins and once in each cause), and the steps done out of order: EcoTaxa zips older than their feature file, the metadata or the raw data QC, a spreadsheet changed after the metadata were saved, bins added after a step (the Current status page of the app).

- Writes nothing. Prints, per day, the bins in `01_raw/`, the complete bins (`.hdr` + `.adc` + `.roi`), the feature
  files and the EcoTaxa zips; days where they differ are marked with `<` (the table of step 1 in the app).
- Then the same warnings as the app: bins missing a file (they are left out), bins without features, no metadata
  file, points still to check in the last metadata and bins checks, last runs that failed or stopped, a WHOI
  version different from the last extraction or a newer WHOI release. Run it before each step.
- `extract_features.py` and `make_ecotaxa.py` print the warnings of their step before they start, then one line per
  bin, then the failed bins.

### Raw data QC (step 2)

```bash
python scripts/make_figures.py Y:\ifcb_sn225_jc278_pap2025new
```

- Saves the map and the figures as PNG in `02_raw_qc/figures/` and `04_sampling_metadata_qc/figures/`, and the bins that look failed and the gaps in the sampling in
  `02_raw_qc/bins_qc_report_<YYYYMMDD-HHMMSS>.txt`; prints the list.
- Reads the `.adc` and `.hdr` of the bins not read yet (slow on Y:\; the feature extraction also reads them). Before
  the metadata, it plots the concentration and the instrument values only; run it again after step 3 for the map
  and the environmental values. Move the failed bins out of `01_raw/` before step 4.
- Writes `02_raw_qc/bins_flags.csv`, the result of the checks for the EcoTaxa tables (`sample_qc_` columns, see the app
  protocol, step 2).
- As in the app, each figure colours only the bins flagged for a reason it shows, with the reason in the legend (the
  metadata points come from the last `04_sampling_metadata_qc/sampling_metadata_qc_report_<YYYYMMDD-HHMMSS>.txt`).

### Position of the images in the camera field

```bash
python scripts/show_positions.py Y:\ifcb_sn225_jc278_pap2025new
python scripts/show_positions.py Y:\ifcb_sn225_jc278_pap2025new D20250810T164958_IFCB225 D20250811
```

- ROI x against ROI y of every ROI of a bin, in `02_raw_qc/figures/roi_positions_<bin>.png`. Without a bin: the first 3 bins.

### Sampling metadata and QC (step 3)

What it does: the sample spreadsheet of the cruise (CSV or Excel, one row per bin, its own column names) becomes
`03_metadata/metadata_for_ecotaxa_<YYYYMMDD-HHMMSS>.csv`, one row per bin of `01_raw/` with the EcoTaxa column names of the shared list
`metadata_columns.csv` (`sample_lat`, `sample_depth_min_m`, `sample_niskin_time`…), so that every cruise has the same
columns. Step 5 joins this file to the EcoTaxa table of each bin.

```bash
python scripts/make_metadata.py Y:\ifcb_sn225_jc278_pap2025new Y:\ifcb_sn225_jc278_pap2025new\metadata\jc278_metadata.xlsx --mode continuous
```

`--mode continuous` (underway intake, in situ: the default) or `--mode discrete` (Niskin bottles, nets): one mode per
project, saved in `project.json` (step 1; `--mode` changes it). A cruise with both is two projects.

1. The first run guesses the spreadsheet column of each field from its name, writes the file and prints, field by
   field, the column used (or the default value), then the columns of the spreadsheet not used, with a ready
   `--map` line for each.
2. Read that list. A field filled from the wrong column, or not filled: run again with `--map FIELD=COLUMN`
   (`--map depth_min="Depth (m)"`), or `--default FIELD=VALUE` for a value that is the same for every bin. The choices
   are saved: the next run, of this script or of the app, starts from them.
3. Then read the points to check (bins of `01_raw/` without a row, bin-name typos, numbers out of range, position jumps,
   Niskin time after the analysis): correct the spreadsheet and run the same command again, until the list is empty or
   explained. Each run writes the file again, and the list in `04_sampling_metadata_qc/sampling_metadata_qc_report_<YYYYMMDD-HHMMSS>.txt`.

- `--check-only` prints the same and writes nothing (to try a `--map` first).
- The columns come from, in this order: `--map FIELD=COLUMN` and `--default FIELD=VALUE`; the choices saved by the
  app or an earlier run for the same spreadsheet; the columns whose names look like the field. For example
  `--map depth_min="Depth (m)" --map depth_max="Depth (m)" --default depth_min=5`. `--map chla=` leaves a field out.
- `--sheet NAME` for an Excel sheet other than the first, `--bin-column COLUMN` if the bin names are not found.
  Without a spreadsheet path, it uses the one of the last run.
- A value that is not in the list of fields yet (e.g. oxygen): add it with
  `--add-field FIELD:COLUMN:TYPE[:UNIT[:MIN[:MAX[:DEFAULT[:DESCRIPTION]]]]]` and map it in the same command:
  `--add-field oxygen:sample_oxygen:f:umol/kg:0:500 --map oxygen="O2 (umol/kg)"`. TYPE is `f` (number) or `t` (text);
  the EcoTaxa column starts with `sample_`, `object_`, `acq_` or `process_`; MIN and MAX are the expected range (out of
  it = a point to check). The field goes into `metadata_columns.csv`, the list shared by every project (also
  with `--check-only`), and a number field gets its own QC figures. Running the same command again adds nothing.
- Then run `python scripts/make_figures.py <project>` again: the map and the environmental values against time and
  depth, with the metadata points coloured.

### Blobs and features extraction (step 4)

```bash
python scripts/extract_features.py Y:\ifcb_sn225_jc278_pap2025new --workers 14
```

- Skips the bins that already have a feature file; safe to run again after a stop. The bad bins of step 2 (`sample_qc_flag` 4 in `02_raw_qc/bins_flags.csv`: incomplete run, images lost) are left out, unless `--include-bad` (in the app: the box *Include the bad bins*, unchecked by default).
- One bin or one day at a time: `--bins D20250810T164958_IFCB225 D20250811` does only those bins (a day = all its
  bins), even if they already have features: the new files replace the old ones. A name that is not in `01_raw/` stops
  the script before anything is done, with the closest bin names.
- Prints one line per bin and the failed bins at the end; the same lines go to `log/features_<YYYYMMDD-HHMMSS>.log`.

### Images and their blobs

```bash
python scripts/show_blobs.py Y:\ifcb_sn225_jc278_pap2025new D20250810T164958_IFCB225 --seed 1
```

- Saves 12 images of the bin above their blob in `05_blobs_features/figures/blobs_<bin>_seed<seed>.png` and opens it. Check that each
  blob covers the particle, not the background or a bubble.
- Without a bin, shows the first bin with blobs and gives the range of bins. `--seed 2`, `3`… picks other images,
  `--n 18` shows more. All images have the same scale, so their sizes can be compared.

### EcoTaxa zips (step 5)

After the metadata file (step 3):

```bash
python scripts/make_ecotaxa.py Y:\ifcb_sn225_jc278_pap2025_continuous --blobs --workers 8
```

The operator, project, ship and cruise come from step 1 (`project.json`); `--operator "Full Name"`, `--qcdby`,
`--project-name`, `--ship`, `--cruise` replace them for one run.

- Without `--blobs`, the zips have no blobs.
- `--tables-only` (in the app: *Create or update* → *Update the tables in the zips (images kept)*): the table inside each zip already made is replaced
  by a new one, much faster than new zips (no image is made again): same columns, `object_id`, `img_file_name` and
  `img_rank` as the old table (blob rows kept); images of objects no longer in the table leave the zip. No table is
  written outside the zips (Amanda, 2026-12-14: no wrong table left anywhere). A bin without zip fails: make its zip
  first. Each new table is compared with the one inside the zip (every row and value, by column name, apart from
  `process_date`/`process_time`): only the zips whose table changed are written, unless `--all-tables` (in the app:
  *Zips to write: All of them*); the log says `table unchanged, zip kept` for the others. Imported into EcoTaxa as an update, the zip changes the metadata and QC columns of the objects already there
  (found by their `object_id`): for a corrected spreadsheet or a new QC.
- Skips the bins that already have their zip; a failed bin leaves no zip. The bad bins of step 2 (`sample_qc_flag` 4 in `02_raw_qc/bins_flags.csv`: incomplete run, images lost) are left out, unless `--include-bad` (in the app: the box *Include the bad bins*, unchecked by default). Each feature file is checked first (a
  `roi_number` column, one row per image): a bin that fails is listed, with no zip.
- One bin or one day at a time: `--bins …`, as for the features. The bins are made again even if they have their
  zip; the new zip replaces the old one only once it is complete, so a failure keeps the old zip. For example, after
  correcting one row of the spreadsheet: `make_metadata.py` (all the project, a few seconds), then
  `make_ecotaxa.py … --bins <that bin>`.
- Prints one line per bin and the failed bins at the end; the same lines go to `log/ecotaxa_<YYYYMMDD-HHMMSS>.log`.
- **Upload to EcoTaxa** (after the zips): log in first on the *EcoTaxa statistics* page (your own account, allowed
  to annotate or manage the EcoTaxa project), type the **EcoTaxa project ID** (in the address of the project,
  `…/prj/1234`): its title is shown. No project yet? The app proposes the EcoTaxa projects to create: one, or
  several parts when the zips hold more images than **Most images per EcoTaxa project** (1,000,000 by default and at most: above
  that, prediction and annotation get very slow on the EcoTaxa server). The bins are split in time order into parts of
  about the same size, and a bin (one EcoTaxa sample) is never split over two projects. The titles are proposed
  (the project folder name with spaces, e.g. `ifcb sn225 jc278 pap2025 continuous 1/3`, `2/3`…) and can be edited in the table; **Create the N EcoTaxa projects** makes them in one
  go, private and managed by you, empty or with the settings, taxonomy preset, sorting fields, members and contact of another project (not its
  images; EcoTaxa itself copies only the settings, the app sets the rest); each zip is sent to your EcoTaxa file
  area, where EcoTaxa unpacks it into a folder of its name, then that folder is imported; your
  account must be allowed to create projects. Their numbers and bins are kept in `log/ecotaxa_parts.json`: each zip
  then goes to its part (a bin added later goes to the part of its time); **Forget these projects** forgets
  that list (kept as `.old`). Only the bins that are not yet a sample of that project, or of another part of
  it (a project split in parts, `… 1/4`, `… 2/4`, is checked as a whole), are imported, one zip after the other, in
  the background. **Overwrite the metadata (the annotations are not overwritten)** imports them again in update mode, into the part that
  holds them: their metadata (TSV columns) are replaced, their annotations (classification) are kept. EcoTaxa never replaces the
  images of existing objects: to replace images, delete those samples in EcoTaxa, then upload without the box.

### Upload to EcoTaxa (step 5)

```bash
python scripts/upload_ecotaxa.py Y:\ifcb_sn225_jc278_pap2025_continuous --ecotaxa-id 20685 [--update] [--bins BIN_OR_DAY ...]
python scripts/upload_ecotaxa.py Y:\ifcb_sn225_jc278_pap2025_continuous --parts   # the parts created in the app (log/ecotaxa_parts.json)
```

Uses the EcoTaxa login of the app (log in on the EcoTaxa statistics page first). Imports the zips of
`06_ecotaxa_tsv_images/zips/` whose bin is not yet a sample of the EcoTaxa project or of another part of it;
`--update` imports the others again in update mode (values replaced, classification kept, images NOT replaced).
Progress in `log/ecotaxa_upload_status.json`, one line per bin in `log/ecotaxa_upload_<YYYYMMDD-HHMMSS>.log`.

### Blobs for zips made with SeaSTAR directly

```bash
python ifcb2ecotaxa/ecotaxa.py --blobs Y:\ifcb_sn225_ce26008_ar7e "Y:\ifcb_sn225_ce26008_ar7e\06_ecotaxa_tsv_images\zips\*.zip"
```

Only for zips made outside this pipeline, by running `seastar ifcb_to_ecotaxa` by hand (as for AR7E): those zips
have the images but not their blobs. `make_ecotaxa.py --blobs` (or the box in step 5) already adds them, so this is
not needed for its zips. For each image, the script takes its WHOI blob (the mask of the particle, step 4, in
`05_blobs_features/blobs/`) and adds it to the zip as a second image of the same object: same `object_id` and
values, `img_file_name` `<id>_blob.png`, `img_rank` 1. In EcoTaxa the blob is then shown next to the image, to check
the segmentation. A zip that already has its blobs is left as it is.

### iFDO compliant export (step 6)

```bash
python scripts/make_ifdo.py <project folder>
```

Reads the header saved on the page of step 6 (`07_ifdo/ifdo_header.json`). `--bins BIN_OR_DAY …` hashes them again, `--include-bad` adds the bins flagged 4.

## 6. Checks and what they mean

| Where | Check | Usual cause |
|---|---|---|
| 1, `project_status.py` | Bins ≠ complete bins | A file missing in `01_raw/` |
| 1, 5, `project_status.py` | Bins without features / without zip | A step not run yet, or bins that failed |
| 4 | Bin name typo? | A digit typed wrong or two digits swapped in the spreadsheet |
| 4 | Position jump (> 20 knots) | A lat/lon typo, or Niskin samples analysed in batches without their Niskin time |
| 4 | Repeated coordinate (continuous mode) | A latitude or longitude copied from the next or previous row |
| 4 | Out of range | A typo (salinity 350 for 35.0), or a unit error |
| 2 | Incomplete run (run time < half the expected: 1200 s per 5 mL of `SyringeSampleVolume`, so 600 s for 5 mL), flag 4 | A run stopped early |
| 2 | Few ROIs per trigger (`roiCount` / `triggerCount` of the `.hdr` under 0.85: more than 15 % fewer ROIs than triggers), flag 4 | Triggers without a ROI: ROIs lost |
| 2 | Gap in the sampling (not a flag; not checked for discrete samples) | Instrument stopped, or bins missing from `01_raw/` |
| 2 | ROI x against ROI y of a bin (a plot, no flag) | Spread out or moved: bad flow (blocked needle, pump) |
| 3 | Blob not on the particle | Segmentation problem: check focus and the image |

Step 2 keeps only the well-established checks, none of them using the cruise as its reference (a whole cruise with a
problem would look good): they were chosen with the NOC IFCB team on 2026-11-23. ROIs, volume and humidity are given
as values without a flag. The cut images and the position and width of the stream were shown until 2026-12-07 and
removed (Emilie Houliez): their calculation is not accurate yet. The NOC IFCB QC procedure, in development (there is
no consensus on these indicators in the IFCB community yet), will add checks, the flow and the cut images first. Sources of what IFCB users already look at: the RoiXY graph of the acquisition software
IFCBacquire and its "Bad flow, ROIs appear spread out over large area" issue in the
[IFCB field guide](https://github.com/mrun0205/IFCB_FieldGuide) (sections 6 and 8); the ROI x / ROI y plot shown by
default for each bin by the [WHOI IFCB dashboard](https://github.com/WHOIGit/ifcbdb); the
[QC script of the California IFCB network](https://github.com/NTrautman/IFCB) (ROIy against ROIx per sample, images
per trigger < 0.9, run < 1000 s and < 2.5 mL, humidity). [iRfcb](https://github.com/EuropeanIFCBGroup/iRfcb)
(`ifcb_qc_sample`) and [ifcbkit](https://github.com/WHOIGit/ifcbkit) ≥ 0.4 (`ifcbkit.qc`) check the integrity of the
files.

---

## 7. What is written where

| File | Written by | Content |
|---|---|---|
| `05_blobs_features/…` | step 4 | features, blobs, WHOI version per bin |
| `log/features_<YYYYMMDD-HHMMSS>.log`, `log/features_status.json` | step 4 | each bin done or failed |
| `02_raw_qc/bins_values.csv` | step 2 (or 3) | images, mL analysed and concentration per bin |
| `03_metadata/metadata_for_ecotaxa_<YYYYMMDD-HHMMSS>.csv` / `metadata_ecotaxa.json` | step 3 | metadata with the EcoTaxa names, types and choices |
| `02_raw_qc/bins_flags.csv` | step 2 | the result of the raw data QC per bin, put in the EcoTaxa tables (`sample_qc_` columns) |
| `04_sampling_metadata_qc/sampling_metadata_qc_report_<YYYYMMDD-HHMMSS>.txt` | step 3 | the points to check, with their spreadsheet rows |
| `04_sampling_metadata_qc/figures/sampling_metadata_*.png`, `02_raw_qc/figures/bins_*.png` | steps 2 and 3 | the sampling metadata figures (map, environmental values) and the acquisition figures (concentration, ROIs, triggers, humidity); the older `qc_*.png` are removed when they are made again |
| `05_blobs_features/figures/blobs_<bin>_seed<n>.png` | `show_blobs.py` | images above their blobs |
| `06_ecotaxa_tsv_images/zips/<NAME>_<bin>.zip` | step 5 | the files to import into EcoTaxa |
| `log/ecotaxa_<YYYYMMDD-HHMMSS>.log`, `log/ecotaxa_settings.json` | step 5 | each zip done or failed, the names typed |

In EcoTaxa, `process_feature_extractor` (e.g. `whoi_v4_release131`) and `process_feature_extractor_release`
(e.g. `v1.3.1 (commit 1d0687e)`) say which WHOI version measured the features; `process_ifcb_ecotaxa_pipeline_release` (e.g.
`20261207_v1.0`) and `process_seastar_release` (e.g. `0.20`)
which versions of this pipeline and of SeaSTAR made the table. The three versions are also shown on the Status page
and printed by `project_status.py`.

---

## 8. When something goes wrong

| Symptom | What to do |
|---|---|
| The page is slow or a button stays grey | The network drive is slow: wait for the first reading; then **Rescan the project** only when needed |
| "WHOI ifcb-features is not installed" / "SeaSTAR is not installed" | Close the app and start it again from the shortcut: the launcher installs them (git is needed) |
| The extraction or the zips stopped | Run again: what is done is skipped |
| A bin failed in step 4 or 5 | Read its line in the log; often a damaged or incomplete bin: move it out of `01_raw/` |
| Wrong metadata in a zip already made | Correct the spreadsheet, write the metadata file again, delete that zip, make the tables again |
| The figures are not saved | The page still works; `vl-convert` is missing: start the app again from the shortcut |
