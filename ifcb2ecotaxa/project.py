"""IFCB project folders: naming, creation and scanning (no UI code here)."""
import collections
import csv
import io
import json
import os
import re

# Folders of a project, numbered so that they show in the order of the processing (Amanda, 2026-12-07). A folder
# holds what a step reads or writes, its report and its figures; log/ only the progress and logs of the runs.
RAW = "01_raw"                          # the bins of the IFCB, one folder per day
RAW_CHECK = "02_raw_qc"              # step 2: bins_values.csv, bins_flags.csv, bins_qc_report_<date>.txt, figures/
METADATA = "03_metadata"                # the cruise spreadsheet, metadata_for_ecotaxa_<stamp>.csv, metadata_ecotaxa.json (step 3)
METADATA_CSV = re.compile(r"metadata_for_ecotaxa_\d{8}-\d{6}\.csv")  # <stamp> = UTC time of the Save of step 3
METADATA_CHECK = "04_sampling_metadata_qc"    # step 3: sampling_metadata_qc_report_<date>.txt, figures/
FEATURES_DIR = "05_blobs_features"            # step 4: features/, blobs/, feature_extractor_versions.csv, figures/
ECOTAXA = "06_ecotaxa_tsv_images"                  # step 5: zips/, tables/
ZIP_DIR = os.path.join(ECOTAXA, "zips")
TABLE_DIR = os.path.join(ECOTAXA, "tables")
BODC = "07_ifdo"  # step 6: iFDO compliant export
OLD_BODC = "07_bodc"  # its name before 2026-12-17: still read in older projects, never moved
LOG = "log"
ANNOTATIONS_BUP = "annotations_bup"  # annotation backups (page Annotation backup); not a step, so not in STANDARD_DIRS
STANDARD_DIRS = [RAW, RAW_CHECK, METADATA, METADATA_CHECK, FEATURES_DIR, ZIP_DIR, BODC, LOG]  # 06_ecotaxa_tsv_images/zips makes 06_ecotaxa_tsv_images
REPORT_DIRS = {"bins_qc_report": RAW_CHECK, "sampling_metadata_qc_report": METADATA_CHECK}


def figure_dir(root, name):
    """Folder of a figure, from its name: the instrument figures with step 2, the sampling ones with step 3."""
    sub = METADATA_CHECK if name.startswith("sampling_metadata_") else FEATURES_DIR if name.startswith("blobs_") else RAW_CHECK
    return os.path.join(root, sub, "figures")

DAY_RE = re.compile(r"D\d{8}")
BIN_RE = re.compile(r"D\d{8}T\d{6}_IFCB\d+")


# Version of this pipeline (IFCB2EcoTaxa), <date>_v<major>.<minor>: change it at each release. Shown on the
# Status page and written to process_ifcb_ecotaxa_pipeline_release of the EcoTaxa tables.
PIPELINE_VERSION = "20261217_v1.0"


def seastar_version(readable=False):
    """Installed SeaSTAR, e.g. "0.19.dev12 (feature/one-acquisition-per-bin, commit 60cab1d)"; None if not installed.
    The branch and commit pip recorded are added: the app installs SeaSTAR from a git branch, not from PyPI.
    readable (shown in the app): "0.19 + 12 commits (fork, commit 60cab1d)"; the tables keep the full text."""
    from importlib import metadata
    try:
        dist = metadata.distribution("seastartool")
    except metadata.PackageNotFoundError:
        return None
    vcs = json.loads(dist.read_text("direct_url.json") or "{}").get("vcs_info", {})
    version = dist.version.split("+")[0]
    source = vcs.get("requested_revision") or "git"
    if readable:
        version = re.sub(r"^(\d+\.\d+)\.dev(\d+)$", r"\1 + \2 commits", version)
        url = json.loads(dist.read_text("direct_url.json") or "{}").get("url", "")
        source = "fork" if "NOC-OI" not in url and url else source
    if vcs.get("commit_id"):
        return f"{version} ({source}, commit {vcs['commit_id'][:7]})"
    return version


def versions():
    """The tools that make the EcoTaxa tables, for the Status page and project_status.py"""
    return {"IFCB2EcoTaxa": PIPELINE_VERSION, "SeaSTAR": seastar_version(readable=True) or "not installed",
            "WHOI ifcb-features": whoi_version() or "not installed"}


def whoi_version():
    """Installed WHOI ifcb-features, e.g. "v1.3.1 (commit 1d0687e)"; None if not installed.
    The git tag pip recorded is used first: tag v1.3.1 still declares version 1.3.0 in its pyproject.toml."""
    from importlib import metadata
    try:
        dist = metadata.distribution("ifcb-features")
    except metadata.PackageNotFoundError:
        return None
    vcs = json.loads(dist.read_text("direct_url.json") or "{}").get("vcs_info", {})
    if vcs.get("requested_revision"):
        return f"{vcs['requested_revision']} (commit {vcs.get('commit_id', '')[:7]})"
    return dist.version



def whoi_required():
    """Tag of WHOI ifcb-features asked by requirements.txt, e.g. "v1.3.1": start_ifcb_app.bat reinstalls it when the
    installed one differs (Emilie Houliez, 2026-12-07)."""
    with open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "requirements.txt"), encoding="utf-8") as f:
        m = re.search(r"ifcb-features\.git@(\S+)", f.read())
    return m.group(1) if m else None


def latest_whoi_release():
    """(tag, date) of the latest WHOI ifcb-features release on GitHub, e.g. ("v1.3.1", "2026-08-12");
    None when GitHub cannot be reached (offline, proxy, rate limit)."""
    from urllib.request import urlopen
    try:
        with urlopen("https://api.github.com/repos/WHOIGit/ifcb-features/releases/latest", timeout=5) as r:
            release = json.load(r)
        return release["tag_name"], release["published_at"][:10]
    except Exception:
        return None


VERSIONS_CSV = "feature_extractor_versions.csv"


def record_extractor_version(features_dir, bin_name, version):
    """One row per extracted bin. SeaSTAR joins it on `bin`: feature_extractor -> process_feature_extractor,
    and with --bindcol "feature_extractor_release:t:process_feature_extractor_release". A re-extracted bin
    gets a new row; SeaSTAR keeps the last matching row."""
    path = os.path.join(features_dir, VERSIONS_CSV)
    new = not os.path.isfile(path)
    with open(path, "a", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        if new:
            w.writerow(["bin", "feature_extractor", "feature_extractor_release"])
        w.writerow([bin_name, extractor_name(version), version])


def extractor_name(version):
    """Same value as the AR7E tables: "v1.3.1 (commit …)" -> "whoi_v4_release131"."""
    m = re.match(r"v?(\d+)\.(\d+)\.(\d+)", version or "")
    return "whoi_v4_release" + "".join(m.groups()) if m else "whoi_v4"


def _slug(text):
    return re.sub(r"[^a-z0-9]+", "", text.strip().lower())


def project_name(serial, cruise_id, cruise_name, mode=None):
    """ifcb_sn<serial>_<cruiseid>_<cruisename>_<mode>, e.g. ifcb_sn225_ce26008_ar7e_discrete: the sampling mode in the
    name, as a cruise with both modes is two projects (Amanda, 2026-12-09). Without mode: the older names."""
    parts = [_slug(serial), _slug(cruise_id), _slug(cruise_name)]
    if not all(parts):
        raise ValueError("Serial number, cruise ID and cruise name are all required")
    if mode is not None and mode not in SAMPLING_MODES:
        raise ValueError(f"Sampling mode: {mode!r}, not one of {SAMPLING_MODES}")
    return "ifcb_sn{}_{}_{}".format(*parts) + (f"_{mode}" if mode else "")


def create_project(parent_dir, name, mode="continuous"):
    """Create the project, its standard sub-folders and project.json (sampling mode). Never touches existing content."""
    if not os.path.isdir(parent_dir):
        raise FileNotFoundError("Parent folder does not exist: " + parent_dir)
    root = os.path.join(parent_dir, name)
    if os.path.exists(root):
        raise FileExistsError("A project with this name already exists: " + root)
    if mode not in SAMPLING_MODES:
        raise ValueError(f"Sampling mode: {mode!r}, not one of {SAMPLING_MODES}")
    for d in STANDARD_DIRS + [ANNOTATIONS_BUP]:
        os.makedirs(os.path.join(root, d))
    set_sampling_mode(root, mode)
    return root


def ifdo_dir(root):
    """Folder of step 6: 07_ifdo/, or 07_bodc/ in a project made before 2026-12-17 (nothing is moved)."""
    old = os.path.join(root, OLD_BODC)
    return OLD_BODC if os.path.isdir(old) and not os.path.isdir(os.path.join(root, BODC)) else BODC


def standard_dirs(root):
    """STANDARD_DIRS with the step 6 folder this project uses."""
    return [ifdo_dir(root) if d == BODC else d for d in STANDARD_DIRS]


def create_missing_dirs(root):
    created = [d for d in standard_dirs(root) if not os.path.isdir(os.path.join(root, d))]
    for d in created:
        os.makedirs(os.path.join(root, d))
    return created


def _day_of(path):
    m = DAY_RE.search(os.path.basename(path))
    return m.group() if m else None


def _files(folder):
    """All file names under folder (recursive), or [] if it does not exist."""
    out = []
    for r, _, files in os.walk(folder):
        out += [os.path.join(r, f) for f in files]
    return out


def raw_bins(root):
    """{bin name: set of extensions found in 01_raw/}"""
    bins = {}
    for f in _files(os.path.join(root, RAW)):
        m = BIN_RE.search(os.path.basename(f))
        ext = os.path.splitext(f)[1].lower()
        if m and ext in (".hdr", ".adc", ".roi"):
            bins.setdefault(m.group(), set()).add(ext)
    return bins


def feature_file(features_dir, bin_name):
    """Where WHOI's batch layout puts the feature file of a bin."""
    return os.path.join(features_dir, "features", bin_name[:9], bin_name + "_features_v4.csv")


def complete_bins(root):
    """Bins with all three files (hdr, adc, roi), sorted."""
    return sorted(b for b, exts in raw_bins(root).items() if len(exts) == 3)


def bins_without_features(root):
    """Complete bins (hdr+adc+roi) that have no feature file yet, sorted.
    One listing of the features folder: a file check per bin took minutes on a network drive."""
    suffix = "_features_v4.csv"
    done = {os.path.basename(f)[:-len(suffix)] for f in _files(os.path.join(root, FEATURES_DIR, "features"))
            if f.endswith(suffix)}
    return [b for b in complete_bins(root) if b not in done]


FLOW_ML_PER_MIN = 0.25  # IFCB sample flow rate, as in WHOI's ml_analyzed
STATS_CSV = "bins_values.csv"
# Per bin, from the .hdr and .adc. stream_*: ROI y (pixels) of the images, median and 10-90 % range; cut_left: images
# starting at x = 0; right_edge / cut_right: the largest x + width of the bin and how many images reach it.
# syringe_ml: the volume the run was set to analyse (mL): SyringeSampleVolume of the .hdr, altSyringeSampleVolume when
# sampleType is Alternative (alternative = 1). roi_count: roiCount of the .hdr; images_per_trigger = roiCount /
# triggerCount, the two counts of the EcoTaxa tables (sample_roi_count, sample_trigger_count), or images of the .adc if the
# .hdr has no roiCount.
STATS_FIELDS = ["rois", "ml_analyzed", "rois_per_ml", "triggers", "images_per_trigger", "run_time", "humidity",
                "humidity_alarm", "stream_y_median", "stream_y_spread", "cut_left", "right_edge", "cut_right",
                "syringe_ml", "alternative", "roi_count"]
# Added later: for bins counted before, read from the .hdr alone, not the .adc again. "alternative" (2026-12-07): rows
# counted before it took SyringeSampleVolume even for an Alternative sample; "roi_count" (2026-12-07): images per
# trigger was counted from the .adc. Both are read again.
HDR_ONLY = {"syringe_ml", "alternative", "roi_count"}


def bin_stats(root, bins, progress=None):
    """{bin: STATS_FIELDS values} from the .adc and .hdr files. Kept in 02_raw_qc/bins_values.csv: each bin is read once
    (again only if it was counted before a field was added), the raw files of a bin do not change.
    progress(done, total) is called after each bin read; saved every 20 bins, so a stopped run loses little."""
    stats = load_stats(root)
    new = [b for b in bins if not stats_complete(stats.get(b))]
    raw = raw_bin_paths(root, new)
    for i, b in enumerate(new, 1):
        old = stats.get(b) or {}
        if old and all(k in old for k in STATS_FIELDS if k not in HDR_ONLY):
            stats[b] = {**old, **hdr_fields(hdr_numbers(raw[b]), old["rois"])}
        else:
            stats[b] = read_bin_stats(raw[b], b)
        if i % 20 == 0:
            save_stats(root, stats)
        if progress:
            progress(i, len(new))
    if new:
        save_stats(root, stats)
    return {b: stats[b] for b in bins}


# Waits on the command line (Amanda, 2026-12-07: a terminal that stays silent looks like a bug): a line at least every
# EVERY seconds, with x / n and the time left when the steps are counted (printer), or the time so far (waiting).
EVERY = 10
_last_line = [0.0]  # time of the last progress line, shared by printer and waiting


def say(text):
    import time
    print(text, flush=True)
    _last_line[0] = time.time()


def printer(label, unit="bins"):
    """A progress(done, total) for the command line: a line at the first item, then at least every EVERY seconds,
    with the time left."""
    import time
    first = []  # time of the first item: the estimate starts there, not at a slower phase before

    def show(done, total):
        now = time.time()
        if not first:
            first.append(now - 0.0)
        if done == 1 or done == total or now - _last_line[0] >= EVERY:
            say(f"{label}: {done} / {total} {unit}, " + (time_left(done - 1, total - 1, now - first[0]) if total > 1 else "done"))
    return show


class waiting:
    """with project.waiting("Reading … on Y:\\"): prints the message, then "still working (N s), this is normal"
    every EVERY seconds when nothing else was printed: for a step whose length is not known in advance."""

    def __init__(self, message):
        self.message = message

    def __enter__(self):
        import threading
        import time
        say(self.message)
        self.t0, self.stop = time.time(), threading.Event()

        def tick():
            while not self.stop.wait(1):
                if time.time() - _last_line[0] >= EVERY:
                    say(f"  … still working ({time.time() - self.t0:.0f} s), this is normal")
        threading.Thread(target=tick, daemon=True).start()
        return self

    def __exit__(self, *exc):
        self.stop.set()


def time_left(done, total, elapsed):
    """'about 12 min left', from the time the first `done` items took."""
    if not done:
        return "estimating the time left…"
    if done >= total:
        return f"done in {elapsed / 60:.0f} min" if elapsed >= 60 else f"done in {round(elapsed)} s"
    s = elapsed / done * (total - done)
    if s < 10:
        return "a few seconds left"
    if s >= 5400:
        return f"about {s / 3600:.1f} h left"
    return f"about {max(1, round(s / 60))} min left" if s >= 60 else f"about {round(s)} s left"


def stats_complete(s):
    return bool(s) and all(k in s for k in STATS_FIELDS)


def hdr_numbers(path):
    """number(key, default=NaN): a value of the .hdr of a bin (path = the bin's files without extension)."""
    from ifcbkit.header import parse_hdr
    with open(path + ".hdr", encoding="utf-8", errors="replace") as f:
        hdr = parse_hdr(f.read().splitlines())

    def number(key, default=float("nan")):
        try:
            return float(hdr.get(key, default))
        except (TypeError, ValueError):
            return default
    number.hdr = hdr  # the text values (sampleType)
    return number


def hdr_fields(number, rois):
    """The STATS_FIELDS of a bin read from its .hdr alone (number = its hdr_numbers; rois = images of its .adc, used if
    the .hdr has no roiCount). The expected run time depends on the volume of the settings used, altSyringeSampleVolume
    for an Alternative sample (Emilie Houliez, 2026-12-07)."""
    alternative = str(number.hdr.get("sampleType", "")).strip().lower().startswith("alt")
    roi_count, triggers = number("roiCount"), number("triggerCount")
    images = roi_count if roi_count == roi_count else rois  # NaN: no roiCount
    return {"syringe_ml": number("altSyringeSampleVolume" if alternative else "SyringeSampleVolume"),
            "alternative": float(alternative), "roi_count": roi_count,
            "images_per_trigger": round(images / triggers, 3) if triggers > 0 else float("nan")}


def read_bin_stats(path, bin_name):
    """STATS_FIELDS of one bin; path = the bin's files without extension."""
    import statistics
    from ifcbkit.adc import parse_adc_file
    number = hdr_numbers(path)
    run_time = number("runTime", 0)
    ml = FLOW_ML_PER_MIN * (run_time - number("inhibitTime", 0)) / 60
    rois = [r for r in parse_adc_file(bin_name, path + ".adc", extended=True).values() if r["width"] > 0]
    n = len(rois)
    triggers = number("triggerCount")
    ys = sorted(r["y"] for r in rois)
    right = max((r["x"] + r["width"] for r in rois), default=0)
    q = lambda p: ys[min(len(ys) - 1, int(p * len(ys)))] if ys else float("nan")
    return {"rois": n, "ml_analyzed": round(ml, 4), "rois_per_ml": round(n / ml, 2) if ml > 0 else float("nan"),
            "triggers": triggers,
            "run_time": round(run_time, 1), "humidity": round(number("humidity"), 2),
            "humidity_alarm": number("HumidityAlarmThreshold(%)", 90.0),
            "stream_y_median": statistics.median(ys) if ys else float("nan"), "stream_y_spread": q(0.9) - q(0.1),
            "cut_left": sum(1 for r in rois if r["x"] <= 0), "right_edge": right,
            "cut_right": sum(1 for r in rois if r["x"] + r["width"] >= right),
            **hdr_fields(number, n)}


def write_status(path, status, tries=10):
    """Writes the progress file of a background run (log/*_status.json) through a .tmp file, so the app never
    reads a half-written file. On a network drive, Windows refuses to replace a file while the app is reading
    it: try again for a few seconds, then skip this update (the next one will do) rather than stop the run."""
    import time
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(status, f)
    for i in range(tries):
        try:
            os.replace(tmp, path)
            return True
        except PermissionError:
            time.sleep(0.5 * (i + 1))
    return False


def load_stats(root):
    path = os.path.join(root, RAW_CHECK, STATS_CSV)
    stats = {}
    if os.path.isfile(path):
        with open(path, newline="", encoding="utf-8") as f:
            for r in csv.DictReader(f):
                stats[r["bin"]] = {k: float(v) for k, v in r.items() if k != "bin" and v not in ("", None)}
    return stats


def save_stats(root, stats):
    """Write every bin of `stats` (merge with load_stats() first to keep the others)."""
    path = os.path.join(root, RAW_CHECK, STATS_CSV)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["bin"] + STATS_FIELDS)
        w.writerows([b] + [s.get(k, "") for k in STATS_FIELDS] for b, s in sorted(stats.items()))


# Which figure shows each check of the bins: qc.py colours a bin only in the figures of its reasons.
# Only the well-established checks, as asked by Emilie Houliez (NOC IFCB QC, 2026-11-23): a check must not use the
# cruise as its reference (a whole cruise with a problem would look good). Removed: few images and small volume
# (against the cruise median; a low count is often real), high humidity (the IFCB stops above its alarm), stream
# shifted or wide and many cut images (against the cruise median: to be developed by the NOC IFCB QC work; since
# 2026-12-07 not shown at all, their calculation is not accurate yet). Humidity stays as a value without a flag.
BIN_CHECKS = {"Incomplete run": "rois_per_ml", "Few ROIs per trigger": "roi_count",
              "Gap in the sampling": "rois_per_ml"}
RUN_TIME_PER_ML = 1200 / 5  # s: a 5 mL sample takes about 1200 s
TRIGGER_LOSS = 0.15  # roiCount / triggerCount under 0.85: bad


SETTINGS_JSON = "project.json"  # at the root: basic information of the project, chosen in step 1 (sampling mode, PROJECT_INFO)
SAMPLING_MODES = ("continuous", "discrete")  # their labels: metadata.MODES


def settings(root):
    try:
        with open(os.path.join(root, SETTINGS_JSON), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def sampling_mode(root):
    """'continuous' or 'discrete', a basic information of the project chosen in step 1 (project.json, and the end of
    the project name). Older projects without them: the mode saved with the metadata of step 3, else continuous."""
    mode = settings(root).get("sampling_mode") or (scan_name(root) or {}).get("mode")
    if mode in SAMPLING_MODES:
        return mode
    import metadata  # here: metadata imports project
    return metadata.saved_mode(metadata.read_choices(os.path.join(root, METADATA)))


def set_setting(root, key, value):
    values = settings(root) | {key: value}
    with open(os.path.join(root, SETTINGS_JSON), "w", encoding="utf-8") as f:
        json.dump(values, f, indent=1)


def set_sampling_mode(root, mode):
    if mode not in SAMPLING_MODES:
        raise ValueError(f"Sampling mode: {mode!r}, not one of {SAMPLING_MODES}")
    set_setting(root, "sampling_mode", mode)


# Information of the project for the EcoTaxa tables, typed once in step 1 (Amanda, 2026-12-14; until then in step 5):
# (key in project.json, label, EcoTaxa column). The keys of the names are those of log/ecotaxa_settings.json, read for
# older projects.
PROJECT_INFO = [("operator", "IFCB operated by (full name)", "sample_operator"),
                ("qcdby", "Metadata checked by (full name)", "sample_meta_qc_by"),
                ("process_operator", "Data processed by (full name)", "process_operator"),
                ("project_name", "Research project", "sample_project"),
                ("ship", "Ship", "sample_ship"),
                ("cruise", "Cruise", "sample_cruise")]
FULL_NAMES = ("operator", "qcdby", "process_operator")  # SeaSTAR asks for at least 5 characters


def project_info(root):
    """{key: value} of PROJECT_INFO, each from project.json, else what step 5 saved before 2026-12-14
    (log/ecotaxa_settings.json), else from the project name (project ce26008_AR7E, cruise ce26008)."""
    name = scan_name(root) or {}
    old = {"project_name": f"{name.get('cruise_id', '')}_{name.get('cruise_name', '').upper()}".strip("_"),
           "cruise": name.get("cruise_id", "")}
    try:
        with open(os.path.join(root, "log", "ecotaxa_settings.json"), encoding="utf-8") as f:
            old |= {k: v for k, v in json.load(f).items() if v}
    except (OSError, ValueError):
        pass
    saved = settings(root)
    return {k: str(saved[k] if k in saved else old.get(k) or "").strip() for k, _, _ in PROJECT_INFO}


def info_problems(info):
    """What is missing or too short in the project information, [] if nothing."""
    labels = {k: label for k, label, _ in PROJECT_INFO}
    out = [f"{labels['operator']} is empty (sample_operator, needed by SeaSTAR)."] if not info["operator"] else []
    out += [f"{labels[k]}: a full name, at least 5 characters." for k in FULL_NAMES if 0 < len(info[k]) < 5]
    return out


def process_operator(root):
    """Who processes the data with this pipeline (process_operator of the EcoTaxa tables), typed in step 1."""
    return project_info(root)["process_operator"]


def is_discrete(root):
    """True for a project of discrete samples (Niskin, net): no gap check."""
    return sampling_mode(root) == "discrete"


def check_bins(stats, bin_time, discrete=False):
    """Bins that look failed (incomplete run, images lost) and gaps in the sampling, except for discrete samples
    (Niskin bottles analysed in batches: a gap is not applicable, feedback of 2026-12-09).
    stats: {bin: bin_stats values}; bin_time: bin name -> datetime. Returns problems like metadata.build."""
    import statistics
    problems = []

    def add(check, b, detail):
        problems.append({"check": check, "bin": b, "spreadsheet row": "", "detail": detail})

    for b, s in sorted(stats.items()):
        def v(k):
            return s.get(k, float("nan"))
        expected = RUN_TIME_PER_ML * v("syringe_ml")  # NaN without SyringeSampleVolume: not checked (flag 9)
        if v("run_time") < 0.5 * expected:
            add("Incomplete run", b, f"{v('run_time'):.0f} s, less than half the {expected:.0f} s expected for a "
                f"{v('syringe_ml'):g} mL sample")
        if v("images_per_trigger") < 1 - TRIGGER_LOSS:
            add("Few ROIs per trigger", b, f"roiCount / triggerCount = {v('images_per_trigger'):.2f}, under "
                f"{1 - TRIGGER_LOSS:.2f}: more than {100 * TRIGGER_LOSS:.0f} % fewer images than triggers")
    if len(stats) < 3 or discrete:
        return problems
    times = sorted((bin_time(b), b) for b in stats)
    steps = [(t2 - t1).total_seconds() for (t1, _), (t2, _) in zip(times, times[1:])]
    gap = max(3600, 3 * statistics.median(steps))  # shortcut: one threshold for the cruise, not per station
    for ((t1, b1), (t2, b2)), s in zip(zip(times, times[1:]), steps):
        if s > gap:
            add("Gap in the sampling", b2, f"{s / 3600:.1f} h without a bin since {b1}")
            problems[-1]["hours"] = round(s / 3600, 1)  # for sample_qc_gap_before_h
    return problems


# The result of the raw data QC for EcoTaxa (option B chosen by Amanda, 2026-11-19): one row per bin with the
# values measured and the reasons, in metadata/, joined to the EcoTaxa tables as sample columns. A later QC procedure
# (Emilie's) can write the same file: the EcoTaxa step only reads it.
QC_CSV = "bins_flags.csv"
# (stat, EcoTaxa column, check that flags it or None for a value without flag, flag when it does). SeaDataNet L20 flags (managed by BODC):
# 1 good, 3 probably bad (doubtful), 4 bad (failed), 9 missing value.
QC_COLUMNS = [("rois", "sample_qc_images", None, None),  # value only, no flag (see BIN_CHECKS)
              ("ml_analyzed", "sample_volume_analyzed_ml", None, None),
              ("syringe_ml", "sample_qc_syringe_volume_ml", None, None),
              ("run_time", "sample_qc_run_time_s", "Incomplete run", 4),
              ("images_per_trigger", "sample_qc_images_per_trigger", "Few ROIs per trigger", 4),
              ("humidity", "sample_qc_humidity_pct", None, None),
              ]  # no stream position and width nor cut images: not accurate yet (Emilie Houliez, 2026-12-07)
# Only the checks with a flag go to EcoTaxa (Amanda, 2026-11-24), and the volume analysed (a measure, needed for
# concentrations); the other values are shown in step 2 only. Since 2026-12-14 (Amanda, after the EcoTaxa team: an
# acquisition is a subsample, and an IFCB sample is never split) every value of the bin is a sample_ column, the acq_
# columns of SeaSTAR too (ecotaxa.acq_to_sample). acq_qc_ from 2026-12-07 to 12-14, sample_acq_qc_ from 11-25 to 12-07.
# sample_qc_images_per_trigger: its flag only, the value is sample_roi_count / sample_trigger_count of the same table (Amanda).
QC_FLAG_ONLY = {"sample_qc_images_per_trigger"}
QC_EXPORT = (["sample_volume_analyzed_ml"] + [c for _, c, check, _ in QC_COLUMNS if check and c not in QC_FLAG_ONLY]
             + [c + "_flag" for _, c, check, _ in QC_COLUMNS if check]
             + ["sample_qc_flag", "sample_qc_flag_causes", "sample_qc_gap_before_h"])
QC_NEEDS = {"run_time": "syringe_ml"}  # the check of a value also needs this one, or its flag is 9
QC_GOOD, QC_MISSING = 1, 9
# Written as the conditions a good bin meets, with what the flags mean: the names of the failures ("Incomplete
# run") here read as a problem of a bin flagged 1 (Amanda, 2026-11-25). The failures are in sample_qc_flag_causes.
# The same text for every bin: process_qc_procedure, added by make_ecotaxa (was acq_qc_procedure until 2026-12-14).
QC_PROCEDURE = ("Run time >= 0.5 x expected (1200 s per 5 mL of SyringeSampleVolume, or altSyringeSampleVolume when "
                "sampleType is Alternative); roiCount/triggerCount >= 0.85. Flags (SeaDataNet L20): 1 good value, 4 bad "
                "value, 9 missing value.")
assert len(QC_PROCEDURE) <= 250  # EcoTaxa stores a free text column in 250 characters at most: a longer one fails the import
# The checks still to define with the NOC IFCB QC procedure (cut images, core sample stream, ROIs per trigger,
# saturated signal) are for version 2: no empty column reserved for them in the tables (Amanda, 2026-12-14).
SAMPLE_COLUMNS_MAX = 60  # EcoTaxa accepts at most 60 sample_ columns


def qc_rows(stats, problems, discrete=False):
    """One dict per bin: each value, its flag (<column>_flag), the worst flag of the bin (sample_qc_flag), the reasons
    (sample_qc_flag_causes, "ok" if none; a gap before a bin is not a problem of the bin) and the procedure."""
    reasons = {}
    gaps = {p["bin"]: p["hours"] for p in problems if p["check"] == "Gap in the sampling"}
    for p in problems:
        if p["bin"] and p["check"] != "Gap in the sampling":
            reasons.setdefault(p["bin"], []).append(p["check"])
    rows = []
    for b, s in sorted(stats.items()):
        row, flags = {"bin": b}, []
        for key, column, check, bad in QC_COLUMNS:
            v = s.get(key)
            missing = v is None or v != v  # None or NaN
            row[column] = "" if missing else int(v) if float(v).is_integer() else v  # 847, not 847.0
            if check:
                need = s.get(QC_NEEDS.get(key, key))
                missing = missing or need is None or need != need
                row[column + "_flag"] = QC_MISSING if missing else bad if check in reasons.get(b, []) else QC_GOOD
                flags.append(row[column + "_flag"])
        # hours without a bin before this one (gap check), 0 if none; empty if not checked (< 3 bins) or not
        # applicable (discrete samples); no flag
        row["sample_qc_gap_before_h"] = gaps.get(b, 0) if len(stats) >= 3 and not discrete else ""
        known = [f for f in flags if f != QC_MISSING]
        row["sample_qc_flag"] = max(known) if known else QC_MISSING
        row["sample_qc_flag_causes"] = "; ".join(reasons.get(b, [])) or "ok"
        rows.append(row)
    return rows


def qc_flag(row):
    """The worst flag of a row of bins_flags.csv, also in older files: acq_qc_flag (2026-12-07 to 12-14),
    sample_acq_qc_flag (2026-11-25 to 12-07), sample_qc_flag (until 2026-11-25, and again since 2026-12-14)."""
    return row.get("sample_qc_flag") or row.get("acq_qc_flag") or row.get("sample_acq_qc_flag")


def qc_causes(row):
    """The causes of the worst flag of a row of bins_flags.csv, also in older files (same names as qc_flag)."""
    return row.get("sample_qc_flag_causes") or row.get("acq_qc_flag_causes") or row.get("sample_acq_qc_flag_causes") or ""


def plural_bins(n):
    return f"{n} bin{'s' if n != 1 else ''}"


def report_clean(line):
    """True when the first line of a QC report ('1351 bins, 0 points to check') has no point; also older reports."""
    return line.endswith((", 0 points to check", ", 0 point(s) to check"))


# SeaDataNet L20 names of the flags the pipeline writes
FLAG_NAMES = {"1": "good value", "3": "probably bad value", "4": "bad value", "9": "missing value"}


def flag_summary(rows):
    """One text per flag from [(flag, causes)] of the flagged bins, e.g. '11 bins flag 4 (bad value): few ROIs per
    trigger 7, incomplete run 4'. Bins are counted once; a bin with several causes counts in each of them."""
    out = []
    for flag in sorted({f for f, _ in rows}):
        n = sum(1 for f, _ in rows if f == flag)
        causes = collections.Counter(c.strip() for f, cs in rows if f == flag for c in (cs or "").split(";")
                                     if c.strip() and c.strip() != "ok")
        out.append(f"{plural_bins(n)} flag {flag} ({FLAG_NAMES.get(flag, 'unknown flag')})"
                   + (": " + ", ".join(f"{c[0].lower()}{c[1:]} {k}" for c, k in causes.most_common()) if causes else ""))
    return out


def raw_flags(rows):
    """flag_summary of rows of bins_flags.csv or of qc_rows: the bins whose run is not flagged 1 (good)."""
    rows = [(str(qc_flag(r) or ""), qc_causes(r)) for r in rows]
    return flag_summary([(f, c) for f, c in rows if f not in ("", "1")])


def metadata_flags(rows):
    """flag_summary of rows of the metadata of step 3: the bins whose sample_metadata_flag is not 1 (good)."""
    rows = [(str(r.get("sample_metadata_flag", "1")), r.get("sample_metadata_flag_causes", "")) for r in rows]
    return flag_summary([(f, c) for f, c in rows if f not in ("", "1")])


def qc_flags(root):
    """{bin: worst flag as text} of 02_raw_qc/bins_flags.csv; {} before the raw data QC."""
    path = os.path.join(root, RAW_CHECK, QC_CSV)
    if not os.path.isfile(path):
        return {}
    with open(path, newline="", encoding="utf-8") as f:
        return {r["bin"]: qc_flag(r) for r in csv.DictReader(f)}


def bad_bins(root):
    """Bins flagged bad (sample_qc_flag 4) in 02_raw_qc/bins_flags.csv, sorted: not processed in steps 4 and 5 unless
    asked (--include-bad, or the box of the app). [] before the raw data QC."""
    return sorted(b for b, flag in qc_flags(root).items() if flag == str(4))


def skip_bad(root, bins, include_bad):
    """(bins to process, bad bins left out)."""
    bad = set() if include_bad else set(bad_bins(root))
    return [b for b in bins if b not in bad], [b for b in bins if b in bad]


def write_qc(root, stats, problems):
    """02_raw_qc/bins_flags.csv (the QC_EXPORT columns of qc_rows): put in the EcoTaxa tables, bound per bin. Returns its path.
    Written only when its content changes: a newer file makes the zips look older than the raw data QC."""
    rows = [{k: r[k] for k in ["bin"] + QC_EXPORT} for r in qc_rows(stats, problems, is_discrete(root))]
    path = os.path.join(root, RAW_CHECK, QC_CSV)
    text = io.StringIO(newline="")
    w = csv.DictWriter(text, list(rows[0]) if rows else ["bin"])
    w.writeheader()
    w.writerows(rows)
    try:
        with open(path, newline="", encoding="utf-8") as f:
            if f.read() == text.getvalue():
                return path
    except OSError:
        pass
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as f:
        f.write(text.getvalue())
    return path


def count_sample_columns(root):
    """Most sample_ columns the EcoTaxa tables of the project can get: the metadata, the QC results, the ones
    SeaSTAR writes from its options (id, operator, checked by, project, ship, cruise) and its acq_ columns of the .hdr,
    made sample_ by make_ecotaxa (ecotaxa.acq_to_sample)."""
    names = {"sample_rois_without_blob"}  # added by make_ecotaxa
    try:
        from seastartool.jobs.ifcb_to_ecotaxa.job import HDR_SETTINGS
        names |= {"sample_" + v for v in HDR_SETTINGS.values()}
    except ImportError:  # an older SeaSTAR: make_ecotaxa refuses it anyway
        pass
    try:
        with open(os.path.join(root, METADATA, "metadata_ecotaxa.json"), encoding="utf-8") as f:
            names |= {c for c in json.load(f).get("columns", {}) if c.startswith("sample_")}
    except (OSError, ValueError):
        pass
    path = os.path.join(root, RAW_CHECK, QC_CSV)
    if os.path.isfile(path):
        with open(path, newline="", encoding="utf-8") as f:
            names |= {c for c in next(csv.reader(f), []) if c.startswith("sample_")}
    return len(names | {"sample_id", "sample_operator", "sample_meta_qc_by", "sample_project", "sample_ship", "sample_cruise"})


def qc_bindcols(root):
    """--bindcol options of the columns of 02_raw_qc/bins_flags.csv (text for the reasons and the procedure), or []."""
    path = os.path.join(root, RAW_CHECK, QC_CSV)
    if not os.path.isfile(path):
        return []
    with open(path, newline="", encoding="utf-8") as f:
        header = next(csv.reader(f), [])
    return [f"{c}:{'t' if c == 'sample_qc_flag_causes' else 'f'}:{c}" for c in header if c in QC_EXPORT]  # an older file's sample_qc_procedure: not bound


def roi_positions(root, bin_name):
    """[{roi, x, y, width, height}] of the images of a bin, from its .adc (ROI x, y: top left corner, pixels)."""
    from ifcbkit.adc import parse_adc_file
    path = raw_bin_paths(root, [bin_name])[bin_name]
    return [{"roi": t, "x": r["x"], "y": r["y"], "width": r["width"], "height": r["height"]}
            for t, r in sorted(parse_adc_file(bin_name, path + ".adc", extended=True).items()) if r["width"] > 0]


def blob_zip(root, bin_name):
    return os.path.join(root, FEATURES_DIR, "blobs", bin_name[:9], bin_name + "_blobs_v4.zip")


def bins_with_blobs(root):
    """Bins that have a WHOI blobs zip, sorted (one listing of the blobs folder)."""
    suffix = "_blobs_v4.zip"
    return sorted(os.path.basename(f)[:-len(suffix)] for f in _files(os.path.join(root, FEATURES_DIR, "blobs"))
                  if f.endswith(suffix))


def images_and_blobs(root, bin_name, n=12, seed=0):
    """[(roi number, image, blob or None)] for n images of a bin picked at random (seed), read one by one from the
    .roi file rather than the whole bin; the blobs come from the WHOI blobs zip."""
    import random
    import zipfile
    from PIL import Image
    from ifcbkit.adc import parse_adc_file
    from ifcbkit.roi import extract_roi_image
    path = raw_bin_paths(root, [bin_name])[bin_name]
    adc = parse_adc_file(bin_name, path + ".adc", extended=True)
    picked = sorted(random.Random(seed).sample(sorted(adc), min(n, len(adc))))
    blobs = zipfile.ZipFile(blob_zip(root, bin_name)) if os.path.isfile(blob_zip(root, bin_name)) else None
    out = []
    with open(path + ".roi", "rb") as roi:
        for t in picked:
            a = adc[t]
            image = extract_roi_image(roi, a["width"], a["height"], a["offset"]).copy()
            name = f"{bin_name}_{t:05d}.png"
            blob = Image.open(blobs.open(name)).copy() if blobs and name in blobs.namelist() else None
            out.append((t, image, blob))
    return out


def raw_bin_paths(root, bins):
    """{bin: path without extension} for the given bins, from one listing of 01_raw/."""
    wanted, out = set(bins), {}
    for f in _files(os.path.join(root, RAW)):
        name = os.path.splitext(os.path.basename(f))[0]
        if name in wanted:
            out[name] = os.path.splitext(f)[0]
    return out


def scan_name(root):
    """{serial, cruise_id, cruise_name, mode} from ifcb_sn<serial>_<cruise ID>_<name>[_<mode>], or None; mode is None
    in the older names."""
    m = re.match(r"ifcb_sn([^_]+)_([^_]+)_(.+?)(?:_(continuous|discrete))?$", os.path.basename(os.path.normpath(root)))
    return {"serial": m.group(1), "cruise_id": m.group(2), "cruise_name": m.group(3), "mode": m.group(4)} if m else None


def scan_project(root):
    """Summarise an existing project: which standard folders exist, and per day how many
    bins, bad bins (flag 4, no features or zip on purpose), feature files, EcoTaxa zips there are."""
    present = {d: os.path.isdir(os.path.join(root, d)) for d in standard_dirs(root)}
    days = {}
    bad = set(bad_bins(root))

    def day(d):
        return days.setdefault(d, {"bins": 0, "complete_bins": 0, "bad_bins": 0, "features": 0, "ecotaxa_zips": 0})

    for b, exts in raw_bins(root).items():
        d = day(b[:9])
        d["bins"] += 1
        d["complete_bins"] += len(exts) == 3
        d["bad_bins"] += b in bad

    for f in _files(os.path.join(root, FEATURES_DIR)):
        if f.endswith("_features_v4.csv") and _day_of(f):
            day(_day_of(f))["features"] += 1

    for f in _files(os.path.join(root, ZIP_DIR)):
        if f.lower().endswith(".zip") and _day_of(f):
            day(_day_of(f))["ecotaxa_zips"] += 1

    meta_dir = os.path.join(root, METADATA)
    metadata = sorted(os.path.relpath(f, meta_dir).replace("\\", "/") for f in _files(meta_dir) if f.lower().endswith(".csv"))
    info = scan_name(root)
    return {"root": root, "name_info": info, "present": present, "days": dict(sorted(days.items())), "metadata": metadata}


def day_incomplete(d):
    """True when a day of scan_project has incomplete bins, or good bins without a feature file or zip. The bad bins
    may have them or not (--include-bad)."""
    good = d["bins"] - d["bad_bins"]
    return d["complete_bins"] != d["bins"] or not good <= d["features"] <= d["bins"] \
        or not good <= d["ecotaxa_zips"] <= d["bins"]


# ---------------------------------------------------------------- warnings, for the command line
def last_run(root, job):
    """log/<job>_status.json (job: features or ecotaxa), or None if never run."""
    try:
        with open(os.path.join(root, LOG, f"{job}_status.json"), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def last_report(root, name):
    """(path, summary line) of the newest <name>_<date>.txt (sampling_metadata_qc_report or bins_qc_report), or None."""
    log_dir = os.path.join(root, REPORT_DIRS[name])
    files = sorted((f for f in os.listdir(log_dir) if f.startswith(name + "_") and f.endswith(".txt")),
                   key=lambda f: os.path.getmtime(os.path.join(log_dir, f))) if os.path.isdir(log_dir) else []
    # by time, not name: older names were local time YYYYMMDD_HHMMSS
    if not files:
        return None
    path = os.path.join(log_dir, files[-1])
    with open(path, encoding="utf-8") as f:
        lines = f.read().splitlines()
    return path, lines[2] if len(lines) > 2 else ""


def _some(bins, n=5):
    return ", ".join(bins[:n]) + (f" … (+{len(bins) - n})" if len(bins) > n else "")


def warnings(root, step):
    """What the app warns about before a step, as lines of text: step "features", "ecotaxa" or "all"."""
    out = []
    bins = raw_bins(root)
    incomplete = sorted(b for b, exts in bins.items() if len(exts) < 3)
    if not bins:
        return [f"No IFCB bin in {os.path.join(root, RAW)}: copy the day folders (DYYYYMMDD) of the IFCB into 01_raw/."]
    if incomplete:
        out.append(f"{plural_bins(len(incomplete))} miss a file (.hdr, .adc or .roi) and are left out: " + _some(
            [f"{b} (no {', '.join(e for e in ('.hdr', '.adc', '.roi') if e not in bins[b])})" for b in incomplete]))
    if step in ("features", "all"):
        installed, last = whoi_version(), last_run(root, "features")
        if not installed:
            out.append("WHOI ifcb-features is not installed: pip install -r requirements.txt")
        elif last and last.get("whoi_version") and last["whoi_version"] != installed:
            out.append(f"The installed WHOI ifcb-features ({installed}) is not the one of the last extraction "
                       f"({last['whoi_version']}): the project would mix two versions.")
        latest = latest_whoi_release()
        if installed and latest and not installed.startswith(latest[0]):
            out.append(f"WHOI published ifcb-features {latest[0]} on {latest[1]}; installed: {installed}.")
    for job, what in (("features", "feature extraction"), ("ecotaxa", "EcoTaxa run")):
        last = last_run(root, job)
        if step in (job, "all") and last:
            if not last.get("finished"):
                out.append(f"The last {what} did not finish ({last['done']} / {last['total']} bins), "
                           "or is still running.")
            elif last.get("errors"):
                out.append(f"The last {what} had {len(last['errors'])} failed bin{'s' if len(last['errors']) != 1 else ''}: " + _some(last["errors"], 3))
    bad = set(bad_bins(root))
    if bad:
        out.append(f"{plural_bins(len(bad))} flag 4 (bad value) in {RAW_CHECK}/{QC_CSV} are not processed in steps 4 to 6, unless "
                   "asked (--include-bad, or the box of the app): " + _some(sorted(bad)))
    if step in ("ecotaxa", "all"):
        without = [b for b in bins_without_features(root) if b not in bad]
        if without:
            out.append(f"{plural_bins(len(without))} without features are left out of the EcoTaxa tables: run "
                       "extract_features.py first. " + _some(without))
        meta_csv = metadata_csv(root)
        if not meta_csv:
            out.append("No metadata file yet (make_metadata.py): the zips would have no sample metadata.")
        else:
            with open(meta_csv, newline="", encoding="utf-8") as f:
                rows = list(csv.DictReader(f))
            if rows and "sample_metadata_flag" not in rows[0]:
                out.append("The metadata were saved before the metadata flags: save them again (step 3, "
                           "make_metadata.py) to get sample_metadata_flag and sample_metadata_missing.")
            elif rows and "sample_metadata_flag_causes" not in rows[0]:  # added 2026-12-16
                out.append("The metadata were saved before sample_metadata_flag_causes (why a bin is flagged 3 or 9): "
                           "save them again (step 3, make_metadata.py), then make the EcoTaxa tables again.")
            elif rows and "object_lat" in rows[0] and "sample_lat" not in rows[0]:  # sample_lat/lon added 2026-11-26
                out.append("The metadata were saved before sample_lat and sample_lon (required by EcoTaxa) were added: "
                           "save them again (step 3, make_metadata.py), then make the EcoTaxa tables again.")
            elif rows and "sample_depth_min" in rows[0]:  # sample_depth_min_m since 2026-12-07
                out.append("The metadata were saved before the units were added to the depth columns "
                           "(sample_depth_min_m, sample_depth_max_m): save them again (step 3, make_metadata.py), then "
                           "make the EcoTaxa tables again.")
            elif rows and "sample_sampling_type" not in rows[0]:  # added 2026-11-26
                out.append("The metadata were saved before sample_sampling_type (continuous / niskin / net, fields of "
                           "the other kind 'not applicable'): save them again (step 3, make_metadata.py), then make the "
                           "EcoTaxa tables again.")
            gaps = [r["bin"] for r in rows if r.get("sample_metadata_flag", "1") != "1"]
            added = sorted(set(complete_bins(root)) - {r["bin"] for r in rows})
            if gaps or added:
                out.append(f"{plural_bins(len(gaps) + len(added))} with missing or doubtful metadata get their EcoTaxa table "
                           "anyway, flagged (" + "; ".join(metadata_flags([r for r in rows if r["bin"] in set(gaps)])
                                                          + ([f"{plural_bins(len(added))} not in the metadata yet"] if added else []))
                           + "): "
                           + _some(gaps + added) + ". Correct the spreadsheet, save step 3 again, then make these "
                           "bins again.")
        if not os.path.isfile(os.path.join(root, RAW_CHECK, QC_CSV)):
            out.append("No result of the raw data QC yet (step 2, make_figures.py): the zips would have no "
                       "sample_qc_ columns.")
        elif len(qc_bindcols(root)) < len(QC_EXPORT):
            out.append("The result of the raw data QC was saved in an older format (before 2026-12-07): open step 2 "
                       "again (or run make_figures.py) to write the current sample_qc_ columns.")
        info = project_info(root)
        if not info["process_operator"]:
            out.append("Nobody is named as the person who processes the data (process_operator of the EcoTaxa "
                       "tables): type it in step 1, Project information (or create_project.py --process-operator).")
        out += [p + " Type it in step 1, Project information." for p in info_problems(info)]
        n = count_sample_columns(root)
        if n > SAMPLE_COLUMNS_MAX:
            out.append(f"The EcoTaxa tables would have up to {n} sample_ columns, EcoTaxa accepts {SAMPLE_COLUMNS_MAX}: "
                       "leave some metadata fields out (step 3).")
        for name, script in (("sampling_metadata_qc_report", "Save in step 3 of the app, or run make_metadata.py"),
                             ("bins_qc_report", "open step 2 · Raw data QC in the app, or run make_figures.py")):
            report = last_report(root, name)
            if report is None:
                out.append(f"No {name.replace('_', ' ').replace('qc', 'QC')} yet: {script}.")
            elif not report_clean(report[1]):
                out.append(f"Last {name.replace('_', ' ').replace('qc', 'QC')}: {report[1]}, see {report[0]}. Correct them first if you can.")
    return out


def _mtimes(folder, suffix):
    """{bin: modification time} of the files ending with `suffix` under folder. os.scandir: on Windows the times come
    with the folder listing, no extra request per file on the network drive."""
    out, todo = {}, [folder]
    while todo:
        try:
            entries = os.scandir(todo.pop())
        except OSError:
            continue
        with entries:
            for e in entries:
                if e.is_dir():
                    todo.append(e.path)
                elif e.name.endswith(suffix) and BIN_RE.search(e.name):
                    out[BIN_RE.search(e.name).group()] = e.stat().st_mtime
    return out


def _when(t):
    from datetime import datetime
    return datetime.fromtimestamp(t).strftime("%Y-%m-%d %H:%M") if t else ""


def timeline(root):
    """Where a project stands, with the date of each step, and the steps done out of order: an EcoTaxa zip older than
    its feature file, the metadata or the raw data QC; a spreadsheet changed after the metadata were saved; bins
    added after a step. For the Current status page and project_status.py. Reads the folder listings and two CSVs."""
    bins = complete_bins(root)
    meta_dir = os.path.join(root, METADATA)
    feats = _mtimes(os.path.join(root, FEATURES_DIR, "features"), "_features_v4.csv")
    zips = _mtimes(os.path.join(root, ZIP_DIR), ".zip")

    def table(path):
        if not path or not os.path.isfile(path):
            return None, {}
        with open(path, newline="", encoding="utf-8") as f:
            return os.path.getmtime(path), {r["bin"]: r for r in csv.DictReader(f)}

    qc_t, qc = table(os.path.join(root, RAW_CHECK, QC_CSV))
    meta_t, meta = table(metadata_csv(root))
    try:
        with open(os.path.join(meta_dir, "metadata_ecotaxa.json"), encoding="utf-8") as f:
            sheet = json.load(f).get("source_file", "")
    except (OSError, ValueError):
        sheet = ""
    sheet_t = os.path.getmtime(sheet) if sheet and os.path.isfile(sheet) else None

    order = []
    for t, done, what in ((qc_t, qc, "the raw data QC: open step 2 again"),
                          (meta_t, meta, "the metadata were saved: save step 3 again")):
        added = [b for b in bins if b not in done]
        if t and added:
            order.append(f"{plural_bins(len(added))} added after {what}: " + _some(added))
    if sheet_t and meta_t and sheet_t > meta_t:
        order.append(f"The spreadsheet {os.path.basename(sheet)} was changed ({_when(sheet_t)}) after the metadata "
                     f"were saved ({_when(meta_t)}): save step 3 again, then make the EcoTaxa tables again.")
    made = [b for b in bins if b in zips]
    for what, t_of in (("its feature file", feats.get), ("the metadata", lambda b: meta_t),
                       ("the raw data QC", lambda b: qc_t)):
        old = [b for b in made if t_of(b) and zips[b] < t_of(b)]
        if old:
            order.append(f"{len(old)} EcoTaxa zip{'s' if len(old) != 1 else ''} older than {what}: make them again (step 5, chosen bins): "
                         + _some(old))

    def span(times):
        times = [t for t in times if t]
        return f"{_when(min(times))} → {_when(max(times))}" if times else ""
    flagged = [b for b in bins if b not in meta or meta[b].get("sample_metadata_flag", "1") != "1"] if meta_t else []
    bad = {b for b in bins if qc_flag(qc.get(b, {})) == "4"}
    good = [b for b in bins if b not in bad]
    return {"project": os.path.basename(os.path.normpath(root)), "bins": len(bins),
            "days": f"{bins[0][1:9]} → {bins[-1][1:9]}" if bins else "",
            "raw_check": _when(qc_t), "bad_bins": sum(1 for b in bins if qc_flag(qc.get(b, {})) == "4"),
            "good_bins": len(good), "features": sum(1 for b in good if b in feats),
            "bad_features": sum(1 for b in bad if b in feats), "features_made": span(feats.get(b) for b in bins),
            "metadata": _when(meta_t), "metadata_flagged": len(flagged),
            "raw_flags": raw_flags(qc[b] for b in bins if b in qc),
            "metadata_flags": metadata_flags(meta.get(b) or {"sample_metadata_flag": "9", "sample_metadata_flag_causes":
                                                              "not in the spreadsheet"} for b in flagged),
            "zips": sum(1 for b in good if b in zips),
            "bad_zips": sum(1 for b in bad if b in zips), "zips_made": span(zips[b] for b in made),
            "order": order}


def stamp():
    """The date-time put in file names: YYYYMMDD-HHMMSS in UTC, everywhere (Amanda, 2026-12-14)."""
    from datetime import datetime, timezone
    return datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")


def metadata_csv(root):
    """The metadata file of step 3 used for the EcoTaxa tables: 03_metadata/metadata_for_ecotaxa_<YYYYMMDD-HHMMSS>.csv
    (UTC time of the Save; the latest, the older ones go to archives/), or metadata_ecotaxa.csv of a project saved before
    2026-12-14; None if step 3 was never saved."""
    folder = os.path.join(root, METADATA)
    try:
        names = sorted(f for f in os.listdir(folder) if METADATA_CSV.fullmatch(f))
    except OSError:
        return None
    if names:
        return os.path.join(folder, names[-1])
    old = os.path.join(folder, "metadata_ecotaxa.csv")
    return old if os.path.isfile(old) else None


def select_bins(root, names):
    """The complete bins of 01_raw/ named in `names` (bin names, or days DYYYYMMDD for all the bins of a day), sorted,
    and the names that match none, each with the closest bins."""
    import difflib
    bins = complete_bins(root)
    chosen, unknown = set(), []
    for n in (n.strip() for n in names):
        hit = [b for b in bins if b == n or (DAY_RE.fullmatch(n) and b.startswith(n + "T"))]
        if hit:
            chosen.update(hit)
        else:
            close = difflib.get_close_matches(n, bins, 3, 0.6)
            unknown.append(f"{n} (closest: {', '.join(close) or 'none'})")
    return sorted(chosen), unknown


def feature_file_problem(root, bin_name, stats=None):
    """Why the feature file of a bin cannot go to EcoTaxa, or None if it looks right: it must have a roi_number
    column and one row per image (the image count of 02_raw_qc/bins_values.csv, when known). SeaSTAR skips a feature file
    without rows and makes the zip anyway, with no features at all."""
    path = feature_file(os.path.join(root, FEATURES_DIR), bin_name)
    try:
        with open(path, newline="", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            rows = sum(1 for _ in reader)
            columns = reader.fieldnames or []
    except (OSError, UnicodeDecodeError, csv.Error) as e:
        return f"feature file unreadable ({e})"
    if "roi_number" not in columns:
        return "feature file without a roi_number column"
    if not rows:
        return "feature file without any row"
    images = (stats or {}).get(bin_name, {}).get("rois")
    if images and rows != int(images):
        return f"feature file has {rows} rows for {int(images)} images"
    return None
