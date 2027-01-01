"""EcoTaxa import zips of an IFCB project with SeaSTAR, one zip per bin, run in the background by the app.

    python scripts/make_ecotaxa.py <project folder> [--blobs] [--workers N] [--bins BIN_OR_DAY ...] [--include-bad] [--tables-only]
                           [--operator "Full Name"] [--qcdby "Full Name"] [--project-name NAME] [--ship SHIP] [--cruise CRUISE]

The operator, project, ship and cruise are the project information typed in step 1 (project.json); the options
replace them for this run only.

Each zip has the images, the WHOI features, the metadata of step 3 (03_metadata/metadata_for_ecotaxa_<stamp>.csv) and the
feature extractor version; with --blobs, the blob of each image as a second image (img_rank 1).
Bins that already have their zip are skipped. With --bins, only those bins (or all the bins of a day, e.g.
D20260729) are made, even if they have their zip: the new zip replaces the old one once complete. Zips: 06_ecotaxa_tsv_images/zips/<cruise name>_<bin>.zip (e.g. pap2025new_D20250810T164958_IFCB225.zip).
The bad bins of the raw data QC (sample_qc_flag 4 in 02_raw_qc/bins_flags.csv) are left out, unless --include-bad.
A bin with no object left once the ROIs without blob are out gets no zip: EcoTaxa refuses an empty table.
With --tables-only, the table inside each zip already made is replaced by a new one (corrected metadata, new QC),
without making the images again (much faster): same columns as the table of a zip, same object_id, img_file_name and
img_rank as in the old table (blob rows kept); images of objects no longer in the table leave the zip. No table outside
the zips (Amanda, 2026-12-14: no wrong table left anywhere). Every bin with a zip by default; a bin without zip is an error.
A zip is written only when its new table differs from the one inside (every row and value, apart from process_date and
process_time); --all-tables writes every zip.
Progress is written to log/ecotaxa_status.json (read by the app) and log/ecotaxa_<date>.log.
"""
import argparse
import csv
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "ifcb2ecotaxa"))  # shared code
import ecotaxa
import metadata
import project

ZIP_DIR = project.ZIP_DIR


def zip_path(root, bin_name):
    """The zip of a bin."""
    info = project.scan_name(root)
    prefix = info["cruise_name"] + "_" if info else ""  # lower case, as the project folder (was upper case before 2026-11-23)
    return os.path.join(root, ZIP_DIR, prefix + bin_name + ".zip")


def plan(root, tables_only=False):
    """(bins to do, bins without features, bins already done). Tables only: every bin with a zip is to do."""
    bins = project.complete_bins(root)
    without = set(project.bins_without_features(root))
    with_features = [b for b in bins if b not in without]
    out_dir = os.path.join(root, ZIP_DIR)
    # one listing: a check per bin is slow on Y:. Lower case: the older AR7E_<bin>.zip names count too
    made = {f.lower() for f in os.listdir(out_dir)} if os.path.isdir(out_dir) else set()
    done = [b for b in with_features if os.path.basename(zip_path(root, b)).lower() in made]
    if tables_only:
        return done, sorted(without), []
    return [b for b in with_features if b not in set(done)], sorted(without), done


def one_row_csv(path, folder, name, bin_name, key="bin", blank=()):
    """The rows of `path` for this bin only, in a small CSV: SeaSTAR reads a whole metadata table for every image."""
    if not os.path.isfile(path):
        return None
    with open(path, newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        rows = [r for r in reader if r[key] == bin_name]
        fields = reader.fieldnames
    if not rows:
        return None
    out = os.path.join(folder, name)
    with open(out, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fields)
        w.writeheader()
        w.writerows([{**r, **{c: "" for c in blank if c in r}} for r in rows[-1:]])  # the last row: a re-extracted bin has its latest version last
    return out


def metadata_csv(root, folder, bin_name):
    """The metadata row of this bin; a bin added to 01_raw/ after step 3 gets one from the saved choices (date, time and
    the values 'If empty', sample_metadata_flag 9), so that it still gets its EcoTaxa table."""
    path = one_row_csv(project.metadata_csv(root) or "", folder, "metadata.csv", bin_name)
    choices = metadata.read_choices(os.path.join(root, project.METADATA))
    if path or not choices.get("mapping"):
        return path
    columns, out, _ = metadata.build([], choices.get("bin_column", ""), choices["mapping"], [bin_name],
                                     metadata.saved_mode(choices))
    path = os.path.join(folder, "metadata.csv")
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, list(columns))
        w.writeheader()
        w.writerows(out)
    return path


def make_one(root, bin_name, raw_path, args, bindcols, stats=None):
    features_dir = os.path.join(root, project.FEATURES_DIR)
    problem = project.feature_file_problem(root, bin_name, stats)
    if problem:  # SeaSTAR would make a zip without features and no error
        raise RuntimeError(problem + ": run extract_features.py --bins " + bin_name)
    out = zip_path(root, bin_name)
    if args.tables_only and not os.path.isfile(out):
        raise RuntimeError("no zip yet: make the zip first (the table goes inside the zip)")
    with tempfile.TemporaryDirectory() as tmp:
        new = os.path.join(tmp, "table.tsv" if args.tables_only else os.path.basename(out))  # replaces `out` only once complete: a failed redo keeps the old zip
        inputs = [raw_path + ext for ext in (".hdr", ".adc", ".roi")]
        inputs.append(project.feature_file(features_dir, bin_name))
        for p in (metadata_csv(root, tmp, bin_name),
                  one_row_csv(os.path.join(root, project.RAW_CHECK, project.QC_CSV), tmp, "qc.csv", bin_name,
                              blank=["sample_qc_gap_before_h"] if project.is_discrete(root) else []),
                  one_row_csv(os.path.join(features_dir, project.VERSIONS_CSV), tmp, "versions.csv", bin_name)):
            if p:
                inputs.append(p)
        cmd = [sys.executable, "-m", "seastartool", "ifcb_to_ecotaxa", "-i", *inputs, "--operator", args.operator]
        for option, value in (("--qcdby", args.qcdby), ("--project", args.project_name), ("--ship", args.ship),
                              ("--cruise", args.cruise)):
            if value:
                cmd += [option, value]
        cmd += ["--bindcol", "feature_extractor_release:t:process_feature_extractor_release", *bindcols, "-o", new]
        if args.tables_only:
            cmd.append("--tableonly")
        run = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace",
                             creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        errors = [l for l in run.stdout.splitlines() if l.startswith("[ERR]")]
        if run.returncode != 0 or not os.path.isfile(new):
            last = (run.stderr.strip().splitlines() or run.stdout.strip().splitlines() or ["no message"])[-1]
            raise RuntimeError(f"SeaSTAR failed: {last}")
        if args.tables_only:  # the structure of the table of a zip (Amanda): img_ columns back, before what follows
            ecotaxa.add_image_columns(new, bound={b.split(":")[-1] for b in bindcols})
        # QC columns empty for now (the checks of each trigger and of each image are to come); the versions that made
        # the table; the process_ columns in the order of ecotaxa.PROCESS_ORDER (Amanda, 2026-12-14). One call: the
        # zip is rewritten once.
        versions = {"process_seastar_release": project.seastar_version() or "",
                    "process_ifcb_ecotaxa_pipeline_release": project.PIPELINE_VERSION,
                    "process_operator": project.process_operator(root), "process_qc_procedure": project.QC_PROCEDURE}
        # acq_operator out: the same as sample_operator. The other acq_ columns of SeaSTAR become sample_: an EcoTaxa
        # acquisition is a subsample, an IFCB sample is never split (Amanda and the EcoTaxa team, 2026-12-14)
        # ROIs where WHOI found no blob are not taken into account (Amanda, 2026-12-14): out of the table and the zip,
        # their number in sample_rois_without_blob
        try:
            no_blob = ecotaxa.drop_without_blob(new)
        except ecotaxa.NoObject as e:  # an empty table: EcoTaxa refuses the zip ("No object to import")
            if not args.tables_only and os.path.isfile(out):
                os.remove(out)  # an empty zip of an older run
            # shortcut: no marker file, so the bin is tried again at each run (one SeaSTAR call); add one if it gets slow
            return f"{e}: no zip, nothing for EcoTaxa"
        values = versions | {ecotaxa.NO_BLOB_COLUMN: str(no_blob)}
        ecotaxa.add_columns(new, dict.fromkeys(versions, "t") | {ecotaxa.NO_BLOB_COLUMN: "f"}, values,
                            after={ecotaxa.NO_BLOB_COLUMN: "sample_roi_count"}, drop=("acq_operator",),
                            rename=ecotaxa.acq_to_sample, order=ecotaxa.PROCESS_ORDER, convert=ecotaxa.CONVERT)
        blobs = ecotaxa.add_blobs(new, root) if args.blobs and not args.tables_only else 0
        in_zip = ""
        if args.tables_only:  # the new table replaces the one inside the zip, images kept (Amanda)
            updated = os.path.join(tmp, "updated.zip")
            # same object_id, with the blob rows the zip had; without --all-tables only a table that changed is written
            written, missing = ecotaxa.table_into_zip(new, out, updated, only_if_changed=not args.all_tables)
            if not written:
                return UNCHANGED
            new = updated
            in_zip = ", table of the zip replaced" + (f" ({missing} images missing in the zip)" if missing else "")
        put(new, out)
    return (f"{len(errors)} missing values, {no_blob} ROI{'s' if no_blob != 1 else ''} without blob left out"
            + (f", {blobs} blobs" if blobs else "") + in_zip)


UNCHANGED = "table unchanged, zip kept"


def put(new, out):
    """`new` copied to `out`, never half a file under its real name (copy: tmp and out may be on two drives)."""
    # one .part per process: two runs on the same bin (two laptops, a double click) wrote into the same .part and left
    # corrupt zips (PAP2025, 2026-12-15); now the last rename wins with a whole zip
    part = f"{out}.{os.getpid()}.part"
    shutil.copyfile(new, part)
    for i in range(5):  # Windows refuses the rename while another program (antivirus, sync) reads the file
        try:
            os.replace(part, out)
            break
        except PermissionError:
            if i == 4:
                raise
            time.sleep(2 * (i + 1))


def options_text(args):
    """The choices of a run in words, shown with its progress bar and its result (Amanda: which options were ticked)."""
    out = ["only the tables inside the zips (images kept)" if args.tables_only else "zips with the images and their table"]
    if args.tables_only:
        out.append("zips written: " + ("all of them" if args.all_tables else "only those whose table changed"))
    else:
        out.append(f"blobs: {'yes' if args.blobs else 'no'}")
    out.append(f"bins: chosen days or bins ({', '.join(args.bins[:4])}{', …' if len(args.bins) > 4 else ''}), made again"
               if args.bins else "bins: all" + ("" if args.tables_only else ", the ones already done skipped"))
    out.append("bad bins: included" if args.include_bad else "bad bins: left out")
    out.append(f"{args.workers} at a time")
    return " · ".join(out)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("project")
    parser.add_argument("--operator", help="Full name of the person who ran the IFCB (sample_operator); default: step 1")
    parser.add_argument("--qcdby", help="Full name of the person who checked the metadata; default: step 1")
    parser.add_argument("--project-name", help="sample_project, e.g. ce26008_AR7E; default: step 1")
    parser.add_argument("--ship", help="default: step 1")
    parser.add_argument("--cruise", help="default: step 1")
    parser.add_argument("--blobs", action="store_true", help="add the blob of each image as a second image (img_rank 1)")
    parser.add_argument("--workers", type=int, default=max(1, (os.cpu_count() or 2) - 2))
    parser.add_argument("--bins", nargs="+", metavar="BIN_OR_DAY",
                        help="only these bins (names, or days DYYYYMMDD), made again even if they have their zip")
    parser.add_argument("--include-bad", action="store_true",
                        help="also the bad bins of the raw data QC (sample_qc_flag 4), left out by default")
    parser.add_argument("--tables-only", action="store_true",
                        help="replace the table inside each zip already made (images kept), much faster than new zips; "
                             "only the zips whose table changed are written, unless --all-tables")
    parser.add_argument("--all-tables", action="store_true",
                        help="with --tables-only: write the new table into every zip, even when it is the same")
    args = parser.parse_args()
    try:  # an older SeaSTAR makes one EcoTaxa acquisition per trigger, and no acq_ column of the .hdr
        from seastartool.jobs.ifcb_to_ecotaxa.job import HDR_SETTINGS  # noqa: F401
    except ImportError:
        sys.exit("The SeaSTAR installed is too old (one EcoTaxa acquisition per trigger). Update it, in the folder of the app, with:\n"
                 "  pip install --force-reinstall --no-deps -r requirements.txt")

    root = os.path.abspath(args.project)
    info = project.project_info(root)
    for k in ("operator", "qcdby", "project_name", "ship", "cruise"):
        if getattr(args, k) is None:
            setattr(args, k, info[k])
        else:
            info[k] = getattr(args, k).strip()
    if project.info_problems(info):
        sys.exit("Project information (step 1 of the app, or the options): " + " ".join(project.info_problems(info)))
    log_dir = os.path.join(root, "log")
    skipped = []
    if args.bins:
        chosen, unknown = project.select_bins(root, args.bins)
        if unknown:
            sys.exit("Not a complete bin or day of 01_raw/: " + "; ".join(unknown))
        # bad bins first: they have no features on purpose, so they are not reported as "no features yet"
        chosen, bad = project.skip_bad(root, chosen, args.include_bad)
        without = set(project.bins_without_features(root))
        todo = [b for b in chosen if b not in without]
        skipped = [b for b in chosen if b in without]
    else:
        todo, _, _ = plan(root, args.tables_only)
        todo, bad = project.skip_bad(root, todo, args.include_bad)
    os.makedirs(os.path.join(root, ZIP_DIR), exist_ok=True)
    raw = project.raw_bin_paths(root, todo)
    stats = project.load_stats(root)  # image counts, to check the feature files
    columns = metadata.read_choices(os.path.join(root, project.METADATA)).get("columns", {})
    bindcols = metadata.bindcol_args(columns) if project.metadata_csv(root) else []
    bindcols += project.qc_bindcols(root)  # the result of the raw data QC, as sample_qc_ columns
    status = {"pid": os.getpid(), "started": datetime.now().isoformat(timespec="seconds"), "workers": args.workers,
              "blobs": args.blobs and not args.tables_only, "tables_only": args.tables_only, "total": len(todo), "done": 0, "errors": [], "finished": None,
              "unchanged": 0, "options": options_text(args)}
    status_path = os.path.join(log_dir, "ecotaxa_status.json")
    log = open(os.path.join(log_dir, f"ecotaxa_{project.stamp()}.log"), "a", encoding="utf-8")

    def save():
        project.write_status(status_path, status)

    def say(text):  # the log file and the screen
        log.write(text)
        print(text, end="", flush=True)

    warnings = project.warnings(root, "ecotaxa")  # before save(): it reads the status of the last run
    if skipped:
        warnings.append(f"Left out, no features yet (run extract_features.py --bins first): {', '.join(skipped)}")
    save()
    for w in warnings:
        say(f"WARNING: {w}\n")
    if bad:
        say(f"{project.plural_bins(len(bad))} flag 4 (bad value) not processed (--include-bad to process them): {', '.join(bad)}\n")
    say(f"SeaSTAR EcoTaxa {'tables inside the zips (images kept)' if args.tables_only else 'zips'}, {len(todo)} bins, "
        f"{args.workers} at a time, blobs: {args.blobs and not args.tables_only}, "
              f"metadata columns: {len(bindcols)}\n")
    t0 = time.time()
    with ThreadPoolExecutor(max_workers=args.workers) as pool:  # threads: the work is in the SeaSTAR processes
        futures = {pool.submit(make_one, root, b, raw[b], args, bindcols, stats): b for b in todo}
        for fut in as_completed(futures):
            b = futures[fut]
            try:
                result = fut.result()
                status["unchanged"] += result == UNCHANGED
                say(f"[{status['done'] + 1}/{len(todo)}] {b} ok, {result}\n")
            except Exception as e:
                status["errors"].append(f"{b}: {e}")
                say(f"[{status['done'] + 1}/{len(todo)}] {b} ERROR {e}\n")
            status["done"] += 1
            log.flush()
            save()
    status["finished"] = datetime.now().isoformat(timespec="seconds")
    save()
    say(f"Finished in {time.time() - t0:.0f} s, {len(status['errors'])} errors"
        + (f", {status['unchanged']} zips kept (table unchanged)" if args.tables_only else "") + "\n")
    for e in status["errors"]:
        say(f"  failed: {e}\n")
    log.close()


if __name__ == "__main__":
    main()
