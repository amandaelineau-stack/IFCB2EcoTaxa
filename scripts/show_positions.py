"""Position of the images of a bin in the camera field (ROI x against ROI y), as a PNG (step 2 of the app).

    python scripts/show_positions.py <project folder> [<bin> ...]

The same plot as the RoiXY graph of IFCBacquire and the IFCB dashboard: the ROIs should form one compact band;
spread out or moved, they point to a bad flow (blocked needle, pump). Without a bin, the first 3 bins are shown.
Writes 02_raw_qc/figures/roi_positions_<bin>.png (needs vl-convert-python).
"""
import argparse
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "ifcb2ecotaxa"))  # shared code
import project
import qc


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("project")
    parser.add_argument("bins", nargs="*", help="bin names or days DYYYYMMDD")
    args = parser.parse_args()

    root = os.path.abspath(args.project)
    bins = project.complete_bins(root)
    if not bins:
        sys.exit(f"No complete bin in {os.path.join(root, project.RAW)}")
    stats = project.bin_stats(root, bins, progress=project.printer("Reading the raw data"))  # reads the .adc of the bins not counted yet
    if args.bins:
        shown, unknown = project.select_bins(root, args.bins)
        if unknown:
            sys.exit("Not a complete bin or day of 01_raw/: " + "; ".join(unknown))
    else:
        shown = bins[:3]
        print("Showing the first 3 bins.")
    frame_right = max(s.get("right_edge", 0) for s in stats.values())
    os.makedirs(project.figure_dir(root, "roi_positions_"), exist_ok=True)
    for b in shown:
        chart = qc.roi_chart(project.roi_positions(root, b), frame_right)
        path = os.path.join(project.figure_dir(root, "roi_positions_"), f"roi_positions_{b}.png")
        chart.properties(width=700, title=f"{os.path.basename(root)} · {b} · ROI positions").save(path, scale_factor=2)
        print(f"{b}: written {path}")


if __name__ == "__main__":
    main()
