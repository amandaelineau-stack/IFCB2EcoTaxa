"""Copy the annotations (validated and dubious) of EcoTaxa projects into other EcoTaxa projects, object by object.

    python scripts/propagate_annotations.py --source 20688 --target 24544                     # preview only
    python scripts/propagate_annotations.py --source 20688 20687 20685 20020 --target 24544 24545 24546 24547 24548 --apply

Several sources and targets: a project split in parts (old parts into new parts, as PAP2025). Objects are matched by
object_id over all of them: each annotated object of a source goes to the target that holds the same object_id. Its
category, status, annotator and date are imported into that target in update mode "Cla" (so the annotator and the
date are kept, not replaced by yours), one import per target. An object already validated or dubious in the target
with another category is kept as it is, unless --overwrite. An object whose image has another size in the target is
never copied (not the same object). The sources are only read.

Every run has a folder in Documents/IFCB2EcoTaxa/annotation_propagation/<date>_<sources>_to_<targets>/: status.json
(the progress of each project, read by the app), plan.csv (every object and what happens to it), source.json (the
annotations to copy) and, once copied, ecotaxa_annotations_<target>.tsv (the table sent to each target).
--from-preview FOLDER copies what a preview of that folder planned, without reading the projects again (the app).
Uses your EcoTaxa login (the token of the EcoTaxa statistics page of the app).
"""
import argparse
import csv
import json
import os
import sys
import tempfile
import time
import zipfile
from collections import Counter
from contextlib import contextmanager
from datetime import datetime

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "ifcb2ecotaxa"))  # shared code
import ecotaxa_api
import project

RECORD_DIR = os.path.join(os.path.expanduser("~"), "Documents", "IFCB2EcoTaxa", "annotation_propagation")
RUNNING = os.path.join(RECORD_DIR, "running.json")  # while a preview or a copy runs: the hourglass of the menu


@contextmanager
def busy(what, folder=None):
    """Marks a preview or a copy as running (app or command line), for the menu of the app on this computer."""
    os.makedirs(RECORD_DIR, exist_ok=True)
    with open(RUNNING, "w", encoding="utf-8") as f:
        json.dump({"pid": os.getpid(), "what": what, "folder": folder,
                   "started": datetime.now().isoformat(timespec="seconds")}, f)
    try:
        yield
    finally:
        if (running() or {}).get("pid") == os.getpid():
            os.remove(RUNNING)


def running():
    """{pid, what, folder, started} of the preview or copy marked as running, or None (the app checks the pid)."""
    try:
        with open(RUNNING, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


# ---------------------------------------------------------------- the progress of each project (status.json)
class Status:
    """status.json of a run folder: phase (reading, preview ready, copying, finished, error) and one row per project
    {projid, role, title, objects, read, to_copy, sent, state}. Written at each change, read by the app."""

    def __init__(self, folder, sources, targets, overwrite, token=None):
        self.path = os.path.join(folder, "status.json")
        if os.path.exists(self.path):  # a copy after its preview: same rows
            with open(self.path, encoding="utf-8") as f:
                self.data = json.load(f)
            self.data.update(pid=os.getpid(), error=None)
        else:
            rows = []
            for role, ids in (("source", sources), ("target", targets)):
                for i in ids:
                    info = ecotaxa_api.project(token, i) if token else {}
                    rows.append({"projid": i, "role": role, "title": info.get("title", ""),
                                 "objects": int(info.get("objcount") or 0), "read": 0, "to_copy": 0, "sent": 0,
                                 "state": "waiting"})
            self.data = {"pid": os.getpid(), "started": datetime.now().isoformat(timespec="seconds"), "phase": "reading",
                         "overwrite": overwrite, "projects": rows, "counts": {}, "finished": None, "error": None}
        self.save()

    def row(self, projid, role):
        return next(r for r in self.data["projects"] if r["projid"] == projid and r["role"] == role)

    def save(self, **changes):
        self.data.update(changes)
        project.write_status(self.path, self.data)


def read_status(folder):
    try:
        with open(os.path.join(folder, "status.json"), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


# ---------------------------------------------------------------- preview
def read(token, sources, targets, overwrite=False, status=None, progress=None):
    """(source annotated objects, target objects, plan) over several projects; each target object gets "projid".
    status: a Status to update; progress(text, done, total) for the command line."""
    sources = [sources] if isinstance(sources, int) else list(sources)
    targets = [targets] if isinstance(targets, int) else list(targets)
    with busy(f"reading projects {', '.join(map(str, sources + targets))}", status and os.path.dirname(status.path)):
        source, target = {}, {}
        for role, ids in (("source", sources), ("target", targets)):
            for i in ids:
                row = status.row(i, role) if status else {}
                base = 0
                for flt in ("V", "D") if role == "source" else (None,):
                    what = f"{ecotaxa_api.CLASSIF_STATUS[flt]} objects" if flt else "objects"

                    def step(d, t, base=base, what=what, i=i, row=row):
                        if status:
                            row.update(read=base + d, state=f"reading the {what}")
                            status.save()
                        if progress:
                            progress(f"{what} of project {i}", d, t)
                    got = ecotaxa_api.objects(token, i, flt, progress=step)
                    base += len(got)
                    if role == "source":
                        source |= got
                    else:
                        target |= {k: v | {"projid": i} for k, v in got.items()}
                if status:
                    row.update(read=base, state="read")
                    status.save()
        plan = ecotaxa_api.propagation_plan(source, target, overwrite)
        if status:
            per_target = Counter(r["target_project"] for r in plan if r["action"] in ecotaxa_api.COPIED)
            for r in status.data["projects"]:
                if r["role"] == "target":
                    r.update(to_copy=per_target.get(r["projid"], 0), state="preview ready")
            status.save(phase="preview ready", counts=counts(plan), finished=datetime.now().isoformat(timespec="seconds"))
        return source, target, plan


def counts(plan):
    return Counter(r["action"] for r in plan)


def record_dir(sources, targets):
    sources = [sources] if isinstance(sources, int) else list(sources)
    targets = [targets] if isinstance(targets, int) else list(targets)
    folder = os.path.join(RECORD_DIR, f"{project.stamp()}_{'+'.join(map(str, sources))}_to_{'+'.join(map(str, targets))}")
    os.makedirs(folder, exist_ok=True)
    return folder


def write_plan(folder, plan, source=None):
    """plan.csv, and source.json (the annotations to copy) for a copy started later from this preview."""
    path = os.path.join(folder, "plan.csv")
    with open(path, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(plan[0]) if plan else ["object_id", "action"])
        w.writeheader()
        w.writerows(plan)
    if source is not None:
        with open(os.path.join(folder, "source.json"), "w", encoding="utf-8") as f:
            json.dump({r["object_id"]: source[r["object_id"]] for r in plan if r["action"] in ecotaxa_api.COPIED}, f)
    return path


def read_plan(folder):
    """(plan, annotations to copy) saved by the preview of a run folder."""
    with open(os.path.join(folder, "plan.csv"), encoding="utf-8", newline="") as f:
        plan = list(csv.DictReader(f))
    for r in plan:
        r["target_project"] = int(r["target_project"]) if r.get("target_project") else None
    with open(os.path.join(folder, "source.json"), encoding="utf-8") as f:
        return plan, json.load(f)


# ---------------------------------------------------------------- copy
def send(token, plan, source, folder, status=None, every=5):
    """One import per target (update mode "Cla") of the annotations to copy into it. Returns {target: (number sent,
    final job or None, error or None)}."""
    out = {}
    with busy("copying annotations", folder):
        users = ecotaxa_api.users_of(token, [source[r["object_id"]]["who"] for r in plan if r["action"] in ecotaxa_api.COPIED])
        if status:
            status.save(phase="copying", finished=None)
        for t in sorted({r["target_project"] for r in plan if r["action"] in ecotaxa_api.COPIED}):
            row = status.row(t, "target") if status else {}
            rows = ecotaxa_api.annotation_rows([r for r in plan if r["target_project"] == t], source, users)
            try:
                tsv = os.path.join(folder, f"ecotaxa_annotations_{t}.tsv")
                with open(tsv, "w", encoding="utf-8", newline="") as f:
                    csv.writer(f, delimiter="\t", lineterminator="\n").writerows(rows)
                if status:
                    row.update(state="sending the table")
                    status.save()
                with tempfile.TemporaryDirectory() as tmp:
                    zip_path = os.path.join(tmp, f"annotations_{os.path.basename(folder)}_{t}.zip")
                    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as z:
                        z.write(tsv, "ecotaxa_annotations.tsv")
                    path = ecotaxa_api.upload_file(token, zip_path)
                job_id = ecotaxa_api.start_import(token, t, path, update="Cla")
                while True:
                    job = ecotaxa_api.job(token, job_id)
                    if status:
                        row.update(state=f"EcoTaxa import: {job.get('progress_pct') or 0} %", job=job_id)
                        status.save()
                    if job["state"] in ("F", "E", "A"):
                        break
                    time.sleep(every)
                ok = job["state"] == "F"
                error = None if ok else ("EcoTaxa asks a question, answer it on the EcoTaxa site" if job["state"] == "A"
                                         else "; ".join(job.get("errors") or []) or "import failed")
                out[t] = (len(rows) - 2, job, error)
                if status:
                    row.update(sent=len(rows) - 2 if ok else 0, state="copied" if ok else f"ERROR: {error}")
                    status.save()
            except ecotaxa_api.NotLoggedIn:
                raise
            except Exception as e:
                out[t] = (0, None, str(e))
                if status:
                    row.update(state=f"ERROR: {e}")
                    status.save()
        if status:
            failed = [t for t, (_, _, e) in out.items() if e]
            status.save(phase="error" if failed else "finished", finished=datetime.now().isoformat(timespec="seconds"),
                        error=f"failed for project(s) {', '.join(map(str, failed))}" if failed else None)
    return out


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--source", type=int, nargs="+", help="EcoTaxa project ID(s) to copy the annotations from")
    parser.add_argument("--target", type=int, nargs="+", help="EcoTaxa project ID(s) to copy them into")
    parser.add_argument("--overwrite", action="store_true",
                        help="also replace the annotations already in the target (validated or dubious)")
    parser.add_argument("--apply", action="store_true", help="copy them; without it, only the preview and plan.csv")
    parser.add_argument("--folder", help="run folder to use (the app makes it); default: a new one")
    parser.add_argument("--from-preview", metavar="FOLDER", help="copy what the preview of this run folder planned")
    args = parser.parse_args()
    token = ecotaxa_api.read_token()
    if not token:
        sys.exit("Log in to EcoTaxa first (EcoTaxa statistics page of the app).")
    if args.from_preview:
        folder = args.from_preview
        status = Status(folder, [], [], (read_status(folder) or {}).get("overwrite", False))
        plan, source = read_plan(folder)
    else:
        if not (args.source and args.target):
            sys.exit("Give --source and --target (or --from-preview FOLDER).")
        if set(args.source) & set(args.target):
            sys.exit("A project cannot be both a source and a target.")
        folder = args.folder or record_dir(args.source, args.target)
        os.makedirs(folder, exist_ok=True)
        status = Status(folder, args.source, args.target, args.overwrite, token)
        printers = {}  # one per phase: the time left of each
        try:
            source, target, plan = read(token, args.source, args.target, args.overwrite, status, progress=lambda text, d, t:
                                        printers.setdefault(text, project.printer(f"Reading the {text}", "objects"))(d, t))
        except Exception as e:
            status.save(phase="error", error=str(e), finished=datetime.now().isoformat(timespec="seconds"))
            raise
        print(f"{len(source):,} validated or dubious objects in {', '.join(map(str, args.source))}, "
              f"{len(target):,} objects in {', '.join(map(str, args.target))}:")
        for action, n in counts(plan).most_common():
            print(f"  {n:>9,}  {action}")
        for r in status.data["projects"]:
            if r["role"] == "target":
                print(f"  to copy into {r['projid']}: {r['to_copy']:,}")
        print(f"Plan (every object and what happens to it): {write_plan(folder, plan, source)}")
        if not args.apply:
            print("Preview only: run again with --apply to copy them.")
            return
    try:
        result = send(token, plan, source, folder, status)
    except Exception as e:
        status.save(phase="error", error=str(e), finished=datetime.now().isoformat(timespec="seconds"))
        raise
    for t, (n, job, error) in result.items():
        print(f"{n:,} annotations sent to project {t}: " + (f"ERROR: {error}" if error else "import finished"))


if __name__ == "__main__":
    main()
