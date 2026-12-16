"""Back up the annotations of EcoTaxa projects: one table per project (object_id + the annotation columns of EcoTaxa's
"just annotations" export + the taxonomic hierarchy, for the validated and dubious objects), dated, in a folder of
your choice. Now, or every week / every month by a Windows scheduled task (it runs even with the app closed).

    python scripts/backup_annotations.py --projects 24544 24545 --dest "D:\\EcoTaxa backups"          # now
    python scripts/backup_annotations.py --create PAP2025 --projects 24544 24545 --dest "D:\\EcoTaxa backups" --weekly MON --at 18:00
    python scripts/backup_annotations.py --create PAP2025 --projects 24544 --dest "D:\\b" --monthly 15 --at 18:00
    python scripts/backup_annotations.py --list
    python scripts/backup_annotations.py --schedule PAP2025      # run a saved backup (what the Windows task does)
    python scripts/backup_annotations.py --delete PAP2025

Files: <dest>/<project ID>_<title>_annotations_<YYYYMMDD-HHMMSS UTC>.tsv, older ones kept. object_id = bin name + ROI
number (D20250529T092035_IFCB225_00182), the original object id of the import tables (orig_id in EcoTaxa), so a backup can be imported again (update mode, classification)
into any project holding the same bins. Saved backups and their last result: Documents/IFCB2EcoTaxa/annotation_backup/.
If the computer is off (or asleep) at the time, Windows runs the backup as soon as it is on again.
"""
import argparse
import csv
import json
import os
import re
import subprocess
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "ifcb2ecotaxa"))  # shared code
import ecotaxa_api
import project

CONFIG_DIR = os.path.join(os.path.expanduser("~"), "Documents", "IFCB2EcoTaxa", "annotation_backup")
TASK_PREFIX = "IFCB2EcoTaxa annotation backup - "
DAYS = ["MON", "TUE", "WED", "THU", "FRI", "SAT", "SUN"]
COLUMNS = ["object_id", *ecotaxa_api.ANNOTATION_COLUMNS, "object_annotation_hierarchy"]
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def safe(text):
    return re.sub(r"[^\w.-]+", "_", text).strip("_")


def proposed_name(titles, projects):
    """annotation_bup_<project name>_<project ID>_<YYYYMMDD-HHMMSS UTC>; parts of a split project ("<title> 2/5")
    give their common title and their IDs joined by '+'."""
    title = os.path.commonprefix([re.sub(r"\s*\d+\s*/\s*\d+\s*$", "", t) for t in titles])
    return f"annotation_bup_{safe(title)}_{'+'.join(map(str, projects))}_{project.stamp()}"


def table(token, projid, progress=None):
    """The rows (header, types, one per validated or dubious object) of the annotations of one project."""
    objects = {}
    for flt in ("V", "D"):
        objects |= ecotaxa_api.objects(token, projid, flt, progress=progress)
    users = ecotaxa_api.users_of(token, [s["who"] for s in objects.values()])
    lineage = {i: t["lineage"] for i, t in ecotaxa_api.taxa(token, [s["category_id"] for s in objects.values()
                                                                    if s["category_id"]]).items()}
    rows = [COLUMNS, ["[t]"] * len(COLUMNS)]
    for oid in sorted(objects):
        s = objects[oid]
        rows.append(ecotaxa_api.annotation_row(oid, s, users) + [lineage.get(s["category_id"], "")])
    return rows


def backup(token, projects, dest, progress=None):
    """Writes one dated table per project in dest; returns [(project ID, file, number of annotations)]."""
    os.makedirs(dest, exist_ok=True)
    out, stamp = [], project.stamp()
    for p in projects:
        title = ecotaxa_api.project(token, p)["title"]
        rows = table(token, p, progress and (lambda d, t, p=p: progress(p, d, t)))
        path = os.path.join(dest, f"{p}_{safe(title)}_annotations_{stamp}.tsv")
        with open(path + ".part", "w", encoding="utf-8", newline="") as f:
            csv.writer(f, delimiter="\t", lineterminator="\n").writerows(rows)
        os.replace(path + ".part", path)  # never half a table under its real name
        out.append((p, path, len(rows) - 2))
    return out


# ---------------------------------------------------------------- saved backups (one json each) and their Windows task
def config_path(name):
    return os.path.join(CONFIG_DIR, f"{safe(name)}.json")


def configs():
    if not os.path.isdir(CONFIG_DIR):
        return []
    out = []
    for f in sorted(os.listdir(CONFIG_DIR)):
        if f.endswith(".json"):
            try:
                with open(os.path.join(CONFIG_DIR, f), encoding="utf-8") as fh:
                    out.append(json.load(fh))
            except (OSError, ValueError):
                pass
    return out


def save_config(c):
    os.makedirs(CONFIG_DIR, exist_ok=True)
    project.write_status(config_path(c["name"]), c)


def when_text(c):
    if c["frequency"] == "weekly":
        return f"every {c['day'].title()} at {c['at']}"
    if c["frequency"] == "monthly":
        return f"every month, day {c['day']}, at {c['at']}"
    return "once"


def _powershell(command):
    return subprocess.run(["powershell", "-NoProfile", "-Command", command], capture_output=True, text=True,
                          creationflags=NO_WINDOW)


TASK_XML = """<?xml version="1.0" encoding="UTF-16"?>
<Task version="1.2" xmlns="http://schemas.microsoft.com/windows/2004/02/mit/task">
  <RegistrationInfo><Description>IFCB2EcoTaxa: backup of the EcoTaxa annotations ({name})</Description></RegistrationInfo>
  <Triggers><CalendarTrigger><StartBoundary>{start}</StartBoundary><Enabled>true</Enabled>{schedule}</CalendarTrigger></Triggers>
  <Principals><Principal id="Author"><LogonType>InteractiveToken</LogonType><RunLevel>LeastPrivilege</RunLevel></Principal></Principals>
  <Settings>
    <StartWhenAvailable>true</StartWhenAvailable>
    <DisallowStartIfOnBatteries>false</DisallowStartIfOnBatteries>
    <StopIfGoingOnBatteries>false</StopIfGoingOnBatteries>
    <RunOnlyIfNetworkAvailable>false</RunOnlyIfNetworkAvailable>
    <ExecutionTimeLimit>PT4H</ExecutionTimeLimit>
    <MultipleInstancesPolicy>IgnoreNew</MultipleInstancesPolicy>
    <Enabled>true</Enabled>
  </Settings>
  <Actions Context="Author"><Exec><Command>{command}</Command><Arguments>{arguments}</Arguments></Exec></Actions>
</Task>
"""
DAY_NAMES = dict(zip(DAYS, ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]))


def create_task(c):
    """The Windows scheduled task of a weekly or monthly backup, run as soon as possible after a missed time (computer
    off or asleep: StartWhenAvailable), also on battery. Made from a task definition: schtasks and PowerShell cannot
    set these on a monthly task."""
    from xml.sax.saxutils import escape
    import tempfile
    python = Path(sys.executable)
    pythonw = python.with_name("pythonw.exe")  # no console window popping up at each backup
    if c["frequency"] == "weekly":
        schedule = (f"<ScheduleByWeek><DaysOfWeek><{DAY_NAMES[c['day']]} /></DaysOfWeek>"
                    "<WeeksInterval>1</WeeksInterval></ScheduleByWeek>")
    else:
        schedule = (f"<ScheduleByMonth><DaysOfMonth><Day>{int(c['day'])}</Day></DaysOfMonth><Months>"
                    + "".join(f"<{m} />" for m in ("January", "February", "March", "April", "May", "June", "July",
                                                   "August", "September", "October", "November", "December"))
                    + "</Months></ScheduleByMonth>")
    xml = TASK_XML.format(name=escape(c["name"]), start=f"{datetime.now():%Y-%m-%d}T{c['at']}:00", schedule=schedule,
                          command=escape(str(pythonw if pythonw.exists() else python)),
                          arguments=escape(f'"{Path(__file__).resolve()}" --schedule "{c["name"]}"'))
    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, "task.xml")
        with open(path, "w", encoding="utf-16") as f:
            f.write(xml)
        r = subprocess.run(["schtasks", "/Create", "/F", "/TN", TASK_PREFIX + c["name"], "/XML", path],
                           capture_output=True, text=True, creationflags=NO_WINDOW)
    if r.returncode:
        raise RuntimeError(f"Windows refused the scheduled task: {(r.stderr or r.stdout).strip()}")


def next_run(name):
    """Next time Windows runs it (local time), '' if there is no task."""
    r = _powershell(f"$i = Get-ScheduledTaskInfo -TaskName '{TASK_PREFIX}{name}' -ErrorAction SilentlyContinue; "
                    "if ($i -and $i.NextRunTime) {$i.NextRunTime.ToString('yyyy-MM-dd HH:mm')}")
    return r.stdout.strip()


def delete(name):
    subprocess.run(["schtasks", "/Delete", "/F", "/TN", TASK_PREFIX + name], capture_output=True,
                   creationflags=NO_WINDOW)
    try:
        os.remove(config_path(name))
    except OSError:
        pass


def create(name, projects, dest, frequency, day=None, at=None):
    """Saves a backup (frequency now, weekly with day MON..SUN, monthly with day 1..28; at HH:MM) and, unless now,
    its Windows task. Returns the config."""
    if not re.fullmatch(r"[\w .+-]{1,150}", name):
        raise ValueError("Name: letters, digits, spaces, '-', '_', '.' or '+', 150 at most.")
    c = {"name": name, "projects": list(projects), "dest": str(dest), "frequency": frequency, "day": day, "at": at,
         "created": datetime.now().isoformat(timespec="seconds"), "last_run": None, "last_result": None,
         "files": [], "pid": None}
    if frequency != "now":
        create_task(c)
    save_config(c)
    return c


def start(name):
    """Runs a saved backup now in a separate process (it goes on if the page is closed); its result is in its config."""
    pythonw = Path(sys.executable).with_name("pythonw.exe")
    subprocess.Popen([str(pythonw if pythonw.exists() else sys.executable), str(Path(__file__).resolve()),
                      "--schedule", name], cwd=Path(__file__).parent, stdout=subprocess.DEVNULL,
                     stderr=subprocess.DEVNULL, creationflags=NO_WINDOW)


def running():
    """Names of the saved backups running now (on this computer)."""
    out = []
    for c in configs():
        if c.get("pid"):
            r = subprocess.run(["tasklist", "/FI", f"PID eq {c['pid']}", "/NH"], capture_output=True, text=True,
                               creationflags=NO_WINDOW)
            if str(c["pid"]) in r.stdout:
                out.append(c["name"])
    return out


def run_saved(name):
    """Runs a saved backup and records its result (what the Windows task calls). Returns 0 if it worked."""
    with open(config_path(name), encoding="utf-8") as f:
        c = json.load(f)
    c.update(pid=os.getpid(), running_since=datetime.now().isoformat(timespec="seconds"))
    save_config(c)
    code = 0
    try:
        token = ecotaxa_api.read_token()
        if not token:
            raise ecotaxa_api.NotLoggedIn("not logged in to EcoTaxa")
        done = backup(token, c["projects"], c["dest"])
        c["files"] = [f for _, f, _ in done]
        c["last_result"] = "ok: " + ", ".join(f"{p}: {n:,} annotations" for p, _, n in done)
    except ecotaxa_api.NotLoggedIn:
        c["last_result"] = ("ERROR: EcoTaxa refused the login (expired?): log in again on the EcoTaxa statistics page "
                            "of the app; the next backup will then work")
        code = 1
    except OSError as e:
        c["last_result"] = (f"ERROR: cannot write to {c['dest']} ({e}): is the drive connected (VPN for Y:)?")
        code = 1
    except Exception as e:
        c["last_result"] = f"ERROR: {e}"
        code = 1
    c.update(last_run=datetime.now().isoformat(timespec="seconds"), pid=None, running_since=None)
    save_config(c)
    return code


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--projects", type=int, nargs="+", help="EcoTaxa project ID(s)")
    parser.add_argument("--dest", help="folder of the backups")
    parser.add_argument("--create", metavar="NAME", help="save a backup under this name (with --weekly or --monthly)")
    parser.add_argument("--weekly", choices=DAYS, help="day of the week")
    parser.add_argument("--monthly", type=int, choices=range(1, 29), metavar="1-28", help="day of the month")
    parser.add_argument("--at", default="18:00", help="time, HH:MM (local time of this computer)")
    parser.add_argument("--schedule", metavar="NAME", help="run the saved backup of this name")
    parser.add_argument("--delete", metavar="NAME", help="delete the saved backup of this name and its Windows task")
    parser.add_argument("--list", action="store_true", help="list the saved backups")
    args = parser.parse_args()
    if args.schedule:
        sys.exit(run_saved(args.schedule))
    if args.delete:
        delete(args.delete)
        print(f"Deleted: {args.delete}")
        return
    if args.list:
        for c in configs():
            print(f"{c['name']}: projects {', '.join(map(str, c['projects']))} -> {c['dest']}, {when_text(c)}, "
                  f"next {next_run(c['name']) or '-'}, last {c['last_run'] or '-'}: {c['last_result'] or '-'}")
        return
    if not (args.projects and args.dest):
        sys.exit("Give --projects and --dest.")
    if args.create:
        if not (args.weekly or args.monthly):
            sys.exit("Give --weekly DAY or --monthly DAY with --create.")
        c = create(args.create, args.projects, args.dest, "weekly" if args.weekly else "monthly",
                   args.weekly or args.monthly, args.at)
        print(f"Saved: {c['name']}, {when_text(c)}; next run {next_run(c['name'])}")
        return
    token = ecotaxa_api.read_token()
    if not token:
        sys.exit("Log in to EcoTaxa first (EcoTaxa statistics page of the app).")
    printers = {}
    for p, path, n in backup(token, args.projects, args.dest, progress=lambda p, d, t: printers.setdefault(
            p, project.printer(f"Reading the annotations of project {p}", "objects"))(d, t)):
        print(f"{p}: {n:,} annotations -> {path}")


if __name__ == "__main__":
    main()
