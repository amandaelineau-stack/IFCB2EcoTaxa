# Changelog

Versions are named `<YYYYMMDD>_v<major>.<minor>` (`PIPELINE_VERSION` in `ifcb2ecotaxa/project.py`), written to every
EcoTaxa table as `process_ifcb_ecotaxa_pipeline_release`.

## 20270101_v1.1 (1 January 2027)

- `create_project.py`: a folder of the older name (without the sampling mode) is taken as the project only if it has
  `01_raw/`; a folder made by hand of the same name (e.g. `ifcb_sn138_rb2301_A16N`, the same as `…_a16n` on Windows)
  is no longer changed, the new project is made next to it.
- `make_ecotaxa.py`: a bin with no object left once the ROIs without blob are out gets no zip (it made one with an
  empty table, `ecotaxa_.tsv`, that EcoTaxa refused: "No object to import"); an empty zip of an older run is removed.
- `propagate_annotations.py`, `backup_annotations.py`: when EcoTaxa times out (504) on the validated or dubious
  objects of a project, every object is read and the status is kept on this side.
- Step 5, new EcoTaxa projects copied from another project: no EcoTaxa clone any more. A clone kept the column mapping
  of the old project, and a project of an older pipeline then refused the new tables ("Too many custom fields"). The
  new projects get the members, contact, taxonomy preset, sorting fields and CNN network of that project, never its
  prediction settings.

## 20261217_v1.0 (17 December 2026, first public release)

- Flagged bins said the same way everywhere (menu, steps 1 to 5, Current status, scripts): the bins of each flag with
  the SeaDataNet L20 name and their causes, e.g. *11 bins flag 4 (bad value): few ROIs per trigger 7, incomplete run 4*;
  map legend *run flag 4 (bad value)*, *metadata flag 3 or 9*, *no flag*; plurals written out (no more *bin(s)*).
- Repository organised in folders: `scripts/` (command line, now `python scripts/<script>.py`), `ifcb2ecotaxa/`
  (shared code), `app_pages/` (pages of the app), `data/`, `tests/`; README split into `docs/`.
- Lighter pages: explanations in the ? icons and a link to the protocol under each title; step 5 in two tabs (make the zips, upload).
- Python package (`pip install -e .`) with the `ifcb2ecotaxa` command; tests run on GitHub at each push.
- Six steps: 6 · iFDO compliant export is a step (folder `07_ifdo/`, script `make_ifdo.py`; called BODC export and `07_bodc/` until 17 December 2026, still read in older projects); Current status and the EcoTaxa API pages are additional modules.
- Step 1: project information (operator, metadata checked by, data processed by, research project, ship, cruise)
  typed once and written to every table.
- Step 3: spreadsheet moved once to `archives/<name>_original_<stamp>`; `metadata_for_ecotaxa_<stamp>.csv` is the
  table used and the one to correct; compare the columns with other EcoTaxa tables; initial and final volumes not
  applicable in continuous mode or with a concentration factor of 1.
- Step 5: one bin = one EcoTaxa sample, all bin values as `sample_` columns; ROIs without blob left out
  (`sample_rois_without_blob`); tables can be replaced inside the zips; upload to EcoTaxa, split into projects of at
  most 1,000,000 images.
- QC flags named with the SeaDataNet L20 list.
- Additional modules: annotation propagation and annotation backup (into `annotations_bup/` of the project by default).

## 20261207_v1.0

- First version in its own repository (before: a fork of SeaSTAR, NOC-OI/seastar#17).
