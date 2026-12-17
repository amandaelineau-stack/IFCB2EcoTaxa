"""Import the EcoTaxa zips of step 5 into an EcoTaxa project, one zip (bin) after the other, run in the background
by the app.

    python scripts/upload_ecotaxa.py <project folder> --ecotaxa-id N [--update] [--bins BIN_OR_DAY ...]
    python scripts/upload_ecotaxa.py <project folder> --parts [--update] [--bins BIN_OR_DAY ...]
--parts: each bin goes to its part of a split project, as listed in log/ecotaxa_parts.json (written by step 5 when it
creates the parts; a bin not listed, added later, goes to the part of its time, or the last one).

Log in first (EcoTaxa statistics page of the app): the token of that page is used, so each person imports with
their own EcoTaxa account, which must be allowed to annotate or manage the EcoTaxa project.
Only the bins that are not yet a sample of the EcoTaxa project, or of another part of it (a project split in parts,
"… 1/4", "… 2/4", is checked as a whole), are imported into it. With --update, the bins already there are imported
again in update mode, into the part that holds them: EcoTaxa replaces the values of their objects (TSV columns),
but NOT their images, and keeps their classification. To replace images, delete those samples in EcoTaxa first, then import them
again without --update.
Progress is written to log/ecotaxa_upload_status.json (read by the app) and log/ecotaxa_upload_<date>.log.
"""
import argparse
import os
import sys
import time
from datetime import datetime

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "ifcb2ecotaxa"))  # shared code
import ecotaxa_api
import project


def plan(zips, in_ecotaxa, update=False):
    """(zips to import as new, [(zip, EcoTaxa project holding it)] to import in update mode, zips left out) from
    {bin: zip path} and {sample name: EcoTaxa project} of the bins already in EcoTaxa (any case)."""
    there = {s.lower(): p for s, p in in_ecotaxa.items()}
    new = [z for b, z in sorted(zips.items()) if b.lower() not in there]
    old = [(z, there[b.lower()]) for b, z in sorted(zips.items()) if b.lower() in there]
    return new, (old if update else []), ([] if update else [z for z, _ in old])


PARTS_JSON = os.path.join("log", "ecotaxa_parts.json")


def read_parts(root):
    """[{projid, title, bins}] of log/ecotaxa_parts.json, or [] (no split project created by step 5)."""
    import json
    try:
        with open(os.path.join(root, PARTS_JSON), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return []


def part_of(bin_name, parts):
    """The EcoTaxa project of a bin: its part, else the first part that ends after it (bins in time order), else the last."""
    for p in parts:
        if bin_name in p["bins"]:
            return p["projid"]
    return next((p["projid"] for p in parts if p["bins"] and max(p["bins"]) >= bin_name), parts[-1]["projid"])


REMAKE = ("make it again in step 5 (Bins: Chosen days or bins, {bin}; Bins already done: Replace them), or "
          "make_ecotaxa.py --bins {bin}, then upload again: only the bins not yet in EcoTaxa are sent")


def wait_job(token, job_id, every=5):
    """The final state of an import job: F finished, E error, A EcoTaxa asks a question (answer it on the site)."""
    while True:
        j = ecotaxa_api.job(token, job_id)
        if j["state"] in ("F", "E", "A"):
            return j
        time.sleep(every)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("project")
    target = parser.add_mutually_exclusive_group(required=True)
    target.add_argument("--ecotaxa-id", type=int, help="number of the EcoTaxa project")
    target.add_argument("--parts", action="store_true", help=f"the parts of a split project listed in {PARTS_JSON}")
    parser.add_argument("--update", action="store_true",
                        help="also import again the bins already in EcoTaxa, to overwrite their metadata (not their annotations nor their images)")
    parser.add_argument("--bins", nargs="+", metavar="BIN_OR_DAY", help="only these bins (names, or days DYYYYMMDD)")
    args = parser.parse_args()
    root = os.path.abspath(args.project)
    token = ecotaxa_api.read_token()
    if not token:
        sys.exit("Not logged in to EcoTaxa: log in on the EcoTaxa statistics page of the app first.")
    split = read_parts(root) if args.parts else []
    if args.parts and not split:
        sys.exit(f"No {PARTS_JSON}: create the EcoTaxa projects in step 5 of the app first.")
    first = split[0]["projid"] if split else args.ecotaxa_id
    title = ecotaxa_api.project(token, first)["title"]

    zip_dir = os.path.join(root, project.ZIP_DIR)
    zips = {}
    for f in sorted(os.listdir(zip_dir)) if os.path.isdir(zip_dir) else []:
        m = project.BIN_RE.search(f)
        if f.endswith(".zip") and m:
            zips[m.group()] = os.path.join(zip_dir, f)
    if args.bins:
        chosen, unknown = project.select_bins(root, args.bins)
        if unknown:
            sys.exit("Not a complete bin or day of 01_raw/: " + "; ".join(unknown))
        zips = {b: z for b, z in zips.items() if b in set(chosen)}
    group = ecotaxa_api.split_title(title)[0]
    parts = {p["projid"] for p in ecotaxa_api.projects(token) if p["group"] == group} | {p["projid"] for p in split} | {first}
    in_ecotaxa = {s["orig_id"]: projid for projid in sorted(parts) for s in ecotaxa_api.samples(token, projid)}
    new, updates, skipped = plan(zips, in_ecotaxa, args.update)
    bin_of = {z: b for b, z in zips.items()}
    todo = [(z, part_of(bin_of[z], split) if split else first, False) for z in new] + [(z, projid, True) for z, projid in updates]

    log_dir = os.path.join(root, "log")
    os.makedirs(log_dir, exist_ok=True)
    status = {"pid": os.getpid(), "started": datetime.now().isoformat(timespec="seconds"), "ecotaxa_id": ", ".join(str(p["projid"]) for p in split) if split else first,
              "title": title, "update": args.update, "skipped": len(skipped), "total": len(todo), "done": 0,
              "errors": [], "finished": None}
    status_path = os.path.join(log_dir, "ecotaxa_upload_status.json")
    log = open(os.path.join(log_dir, f"ecotaxa_upload_{project.stamp()}.log"), "a", encoding="utf-8")

    def say(text):
        log.write(text + "\n")
        log.flush()
        print(text, flush=True)

    project.write_status(status_path, status)
    say(f"EcoTaxa project {status['ecotaxa_id']} ({title}; parts checked: {', '.join(map(str, sorted(parts)))}): {len(new)} new bin{'s' if len(new) != 1 else ''}, {len(updates)} to update, "
        f"{len(skipped)} already in EcoTaxa and left out")
    ok = 0
    for z, projid, update in todo:
        name = os.path.basename(z)
        try:
            path = ecotaxa_api.upload_file(token, z)
            j = wait_job(token, ecotaxa_api.start_import(token, projid, path, update))
            if j["state"] != "F":
                why = "EcoTaxa asks a question, answer it on the EcoTaxa site" if j["state"] == "A" else "; ".join(j.get("errors") or []) or "failed"
                raise RuntimeError(f"job {j['id']}: {why}")
            say(f"{name}: {'updated' if update else 'imported'} in EcoTaxa project {projid} (job {j['id']})")
            ok += 1
        except ecotaxa_api.CorruptZip as e:
            status["errors"].append(f"{name}: {e}: {REMAKE.format(bin=bin_of.get(z, name))}")
            say(f"{name}: ERROR {e}: {REMAKE.format(bin=bin_of.get(z, name))}")
        except ecotaxa_api.NotLoggedIn as e:  # the token expired: every next bin would fail the same way
            status["errors"].append(f"{name}: {e}")
            say(f"{name}: ERROR {e}")
            break
        except Exception as e:
            status["errors"].append(f"{name}: {e}")
            say(f"{name}: ERROR {e}")
        status["done"] += 1
        project.write_status(status_path, status)
    status["finished"] = datetime.now().isoformat(timespec="seconds")
    project.write_status(status_path, status)
    say(f"Finished: {ok} / {project.plural_bins(len(todo))} without error")


if __name__ == "__main__":
    main()
