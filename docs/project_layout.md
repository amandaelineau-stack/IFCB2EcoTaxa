# Project folder and what each step writes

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
    07_ifdo/                                    step 6: iFDO compliant export (07_bodc/ in older projects)
    log/                                        progress and logs of the runs
    annotations_bup/                            annotation backups of the EcoTaxa projects (page Annotation backup)
```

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
    FEAT --> S5["5 · EcoTaxa tables and images"]
    META -->|"sample_ and object_ columns"| S5
    QC -->|"sample_qc_ columns,<br/>bad bins left out"| S5
    RAW -->|"images"| S5
    S5 --> ZIP[("06_ecotaxa_tsv_images/zips/<br/>one zip per bin")]
```

When a file changes after a step that reads it, that step must be done again: for example, the EcoTaxa tables after
the spreadsheet is corrected and step 3 saved again. Step 1 and *Current status* warn about it (*Order of the steps*).

In every figure of steps 2 and 3, only the bins flagged for a reason that figure shows are coloured, and the legend names the reason. The figures are saved as PNG in `02_raw_qc/figures/` and `04_sampling_metadata_qc/figures/`: `sampling_metadata_*.png` for the sampling metadata of step 3 (map, salinity, temperature…), `bins_*.png` for the values of the IFCB itself (concentration, ROIs, triggers, humidity).
