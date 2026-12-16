"""Copy the annotations (validated and dubious) of one EcoTaxa project into another, object by object.

    python propagate_annotations.py --source 20685 --target 24544            # preview only: what would be copied
    python propagate_annotations.py --source 20685 --target 24544 --apply    # copy them

Objects are matched by object_id. For each validated or dubious object of the source, its category, status, annotator
and date go to the same object of the target, through an EcoTaxa import in update mode "Cla" (so the annotator and
the date are kept, not replaced by yours). An object already validated or dubious in the target with another category
is kept as it is, unless --overwrite. An object whose image has another size in the target is never copied (not the
same object). Every run writes, in Documents/IFCB2EcoTaxa/annotation_propagation/<date>_<source>_to_<target>/, the
plan (plan.csv: every object and what happens to it) and, with --apply, the table sent (ecotaxa_annotations.tsv).
Uses your EcoTaxa login (the token of the EcoTaxa statistics page of the app).
"""
import argparse
import csv
import json
import os
import sys
import tempfile
import zipfile
from collections import Counter
from contextlib import contextmanager
from datetime import datetime

import ecotaxa_api
import project

RECORD_DIR = os.path.join(os.path.expanduser("~"), "Documents", "IFCB2EcoTaxa", "annotation_propagation")
RUNNING = os.path.join(RECORD_DIR, "running.json")  # while a preview or a copy runs: the hourglass of the menu


@contextmanager
def busy(what):
    """Marks a preview or a copy as running (app or command line), for the menu of the app on this computer."""
    os.makedirs(RECORD_DIR, exist_ok=True)
    with open(RUNNING, "w", encoding="utf-8") as f:
        json.dump({"pid": os.getpid(), "what": what, "started": datetime.now().isoformat(timespec="seconds")}, f)
    try:
        yield
    finally:
        if (running() or {}).get("pid") == os.getpid():
            os.remove(RUNNING)


def running():
    """{pid, what, started} of the preview or copy marked as running, or None (the app checks the pid is alive)."""
    try:
        with open(RUNNING, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def read(token, source_id, target_id, overwrite=False, progress=None):
    """(source annotated objects, target objects, plan). progress(text, done, total) while reading."""
    with busy(f"reading projects {source_id} and {target_id}"):
        return _read(token, source_id, target_id, overwrite, progress)


def _read(token, source_id, target_id, overwrite, progress):
    source = {}
    for status in ("V", "D"):
        source |= ecotaxa_api.objects(token, source_id, status, progress=progress and (
            lambda d, t, s=status: progress(f"{ecotaxa_api.CLASSIF_STATUS[s]} objects of project {source_id}", d, t)))
    target = ecotaxa_api.objects(token, target_id, progress=progress and (
        lambda d, t: progress(f"objects of project {target_id}", d, t)))
    return source, target, ecotaxa_api.propagation_plan(source, target, overwrite)


def counts(plan):
    return Counter(r["action"] for r in plan)


def record_dir(source_id, target_id):
    folder = os.path.join(RECORD_DIR, f"{project.stamp()}_{source_id}_to_{target_id}")
    os.makedirs(folder, exist_ok=True)
    return folder


def write_plan(folder, plan):
    path = os.path.join(folder, "plan.csv")
    with open(path, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(plan[0]) if plan else ["object_id", "action"])
        w.writeheader()
        w.writerows(plan)
    return path


def send(token, target_id, plan, source, folder):
    """Import the annotations to copy into the target (update mode "Cla"); returns (number sent, final job)."""
    with busy(f"copying annotations into project {target_id}"):
        return _send(token, target_id, plan, source, folder)


def _send(token, target_id, plan, source, folder):
    import upload_ecotaxa
    users = ecotaxa_api.users_of(token, [source[r["object_id"]]["who"] for r in plan if r["action"] in ecotaxa_api.COPIED])
    rows = ecotaxa_api.annotation_rows(plan, source, users)
    tsv = os.path.join(folder, "ecotaxa_annotations.tsv")
    with open(tsv, "w", encoding="utf-8", newline="") as f:
        csv.writer(f, delimiter="\t", lineterminator="\n").writerows(rows)
    with tempfile.TemporaryDirectory() as tmp:
        zip_path = os.path.join(tmp, f"annotations_{os.path.basename(folder)}.zip")
        with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as z:
            z.write(tsv, "ecotaxa_annotations.tsv")
        path = ecotaxa_api.upload_file(token, zip_path)
    job = upload_ecotaxa.wait_job(token, ecotaxa_api.start_import(token, target_id, path, update="Cla"))
    return len(rows) - 2, job


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--source", type=int, required=True, help="EcoTaxa project ID to copy the annotations from")
    parser.add_argument("--target", type=int, required=True, help="EcoTaxa project ID to copy them into")
    parser.add_argument("--overwrite", action="store_true",
                        help="also replace the annotations already in the target (validated or dubious)")
    parser.add_argument("--apply", action="store_true", help="copy them; without it, only the preview and plan.csv")
    args = parser.parse_args()
    if args.source == args.target:
        sys.exit("The source and the target are the same project.")
    token = ecotaxa_api.read_token()
    if not token:
        sys.exit("Log in to EcoTaxa first (EcoTaxa statistics page of the app).")
    printers = {}  # one per phase: the time left of each
    source, target, plan = read(token, args.source, args.target, args.overwrite, progress=lambda text, d, t:
                                printers.setdefault(text, project.printer(f"Reading the {text}", "objects"))(d, t))
    folder = record_dir(args.source, args.target)
    print(f"{len(source):,} validated or dubious objects in {args.source}, {len(target):,} objects in {args.target}:")
    for action, n in counts(plan).most_common():
        print(f"  {n:>9,}  {action}")
    print(f"Plan (every object and what happens to it): {write_plan(folder, plan)}")
    if not args.apply:
        print("Preview only: run again with --apply to copy them.")
        return
    n, job = send(token, args.target, plan, source, folder)
    state = {"F": "finished", "E": "ERROR", "A": "waiting for an answer on the EcoTaxa site"}[job["state"]]
    print(f"{n:,} annotations sent to project {args.target}: import {state}"
          + (f": {'; '.join(job.get('errors') or [])}" if job["state"] != "F" else ""))


if __name__ == "__main__":
    main()
