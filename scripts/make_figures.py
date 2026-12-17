"""Step 2 on the command line (and again after step 3): the quality check figures and the bin checks of a project.

    python scripts/make_figures.py <project folder>

Saves the map and the figures against time, depth (when it varies), longitude and latitude as PNG in 02_raw_qc/figures/ and 04_sampling_metadata_qc/figures/
(needs vl-convert-python), and the bins
that look failed and the gaps in the sampling in 02_raw_qc/bins_qc_report_<date>.txt. In each figure, only the bins flagged for
a reason shown by that figure are coloured, and the legend names the reason (the metadata points come from the last
04_sampling_metadata_qc/sampling_metadata_qc_report_<date>.txt). The instrument values (ROIs and triggers of the .hdr,
humidity) are plotted against time; python scripts/show_positions.py <project> <bin> shows the ROI positions of one bin. Uses the image counts of
02_raw_qc/bins_values.csv, made during the feature extraction; the bins not counted yet are counted first (their .adc files
are read once: slow on a network drive). The metadata come from 03_metadata/metadata_for_ecotaxa_<stamp>.csv (step 3).
"""
import argparse
import csv
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "ifcb2ecotaxa"))  # shared code
import metadata
import project
import qc


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("project")
    root = os.path.abspath(parser.parse_args().project)

    bins = project.complete_bins(root)
    if not bins:
        sys.exit(f"No complete bin in {os.path.join(root, project.RAW)}")
    known = project.load_stats(root)
    missing = sum(1 for b in bins if not project.stats_complete(known.get(b)))
    if missing:
        print(f"Reading the .adc and .hdr of {project.plural_bins(missing)}: about 25 s per bin on a slow network drive, this is "
              "normal. Saved every 20 bins: a stopped run goes on from there.", flush=True)
    stats = project.bin_stats(root, bins, progress=project.printer("Reading the raw data"))

    meta_csv = project.metadata_csv(root)
    meta_rows = None
    if meta_csv:
        with open(meta_csv, newline="", encoding="utf-8") as f:
            meta_rows = list(csv.DictReader(f))
    else:
        print("No metadata file yet (step 3): only the concentration and the instrument values are plotted.")

    problems = project.check_bins(stats, metadata.bin_time, project.is_discrete(root))
    last_metadata = project.last_report(root, "sampling_metadata_qc_report")  # its points are coloured in the figures too
    meta_problems = metadata.read_report(last_metadata[0]) if last_metadata and meta_rows else []
    df, variables, depth = qc.frame(stats, meta_rows, meta_problems + problems, project.is_discrete(root))
    saved = qc.save(root, qc.charts(df, variables, depth), df, force=True)
    report = metadata.write_report(os.path.join(root, project.RAW_CHECK), problems, len(bins), "02_raw_qc/bins_values.csv", "bins_qc_report")
    qc_file = project.write_qc(root, stats, problems)

    for line in project.raw_flags(project.qc_rows(stats, problems, project.is_discrete(root))):
        print(line)
    print(f"{len(bins)} bins, {len(problems)} point{'s' if len(problems) != 1 else ''} to check" + (":" if problems else "."))
    for p in problems:
        print(f"  {p['check']}: {p['bin']} {p['detail']}")
    print(f"\n{len(saved['files'])} figures in {project.RAW_CHECK}/figures/ and {project.METADATA_CHECK}/figures/: {', '.join(saved['files'])}")
    print(f"Report: {report}")
    print(f"QC results for the EcoTaxa tables (sample_qc_ columns): {qc_file}")


if __name__ == "__main__":
    main()
