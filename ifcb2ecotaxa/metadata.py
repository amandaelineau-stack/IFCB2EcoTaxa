"""Sample metadata of an IFCB project, with the same EcoTaxa column names for every cruise (no UI code here).

The fields come from metadata_columns.csv: each field fills one or more EcoTaxa columns (depth goes to
sample_depth_* and object_depth_*) with one type. A spreadsheet column is chosen for each field; a field's
value can also be a constant, used when the spreadsheet has no value for a bin (e.g. depth 5 m).
The result, 03_metadata/metadata_for_ecotaxa_<YYYYMMDD-HHMMSS>.csv (UTC), has one row per bin and already the EcoTaxa names and types:
SeaSTAR only has to bind each column to itself.
"""
import csv
import datetime
import filecmp
import io
import json
import math
import os
import re
import shutil

import project

FIELDS_CSV = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "metadata_columns.csv")
FIELD_KEYS = ["field", "ecotaxa_columns", "type", "unit", "default", "min", "max", "description", "sampling"]
COLUMN_RE = re.compile(r"(sample|object|acq|process)_[a-z0-9_]+")
OUTPUT_JSON = "metadata_ecotaxa.json"  # the choices; the table is project.metadata_csv(): metadata_for_ecotaxa_<UTC stamp>.csv
ARCHIVE_DIR = "archives"  # in 03_metadata/: the older spreadsheet versions and the metadata of each save
# <name>_original_<stamp> (archives/); <name>_final_<stamp> and <name>_<stamp>: made on 2026-12-14 only;
# <name>_original without stamp: before 2026-12-14
VERSION = re.compile(r"_(original(_\d{8}-\d{6})?|final_\d{8}-\d{6}|\d{8}-\d{6})$")
# From the bin name, as SeaSTAR writes object_date/object_time: the time the IFCB analysed the sample
BIN_COLUMNS = {"sample_date": "t", "sample_time": "t"}
# Per bin, with the SeaDataNet L20 flags of the QC: 1 every field filled, 3 a value out of range, 9 a value missing (or the bin not in
# the spreadsheet); and which fields are missing. A bin without metadata still gets its EcoTaxa table, flagged.
FLAG_COLUMNS = {"sample_metadata_flag": "f", "sample_metadata_flag_causes": "t", "sample_metadata_missing": "t"}
# Checks of one bin that make its metadata doubtful (flag 3) without a missing value: named in sample_metadata_flag_causes
DOUBTFUL_CHECKS = ("Position jump", "Repeated coordinate", "Niskin after analysis")
# One sampling mode per project (Amanda, 2026-12-07; a cruise with both is two projects): continuous (underway
# intake, in situ: the most frequent) or discrete (Niskin bottles, nets). The column "sampling" of metadata_columns.csv
# tells which fields are of discrete samples only: niskin, net, or discrete (both). In continuous mode they are not
# asked for and every bin gets NOT_APPLICABLE (text), their value if empty (concentration factor 1) or nothing; in
# discrete mode a row with a net value is a net sample and its Niskin fields do not apply, and the other way round.
# Either way a field that does not apply is not counted as missing. sample_sampling_type: continuous, niskin or net.
SAMPLING_COLUMNS = {"sample_sampling_type": "t"}
MODES = {"continuous": "Continuous sampling (underway, in situ)", "discrete": "Discrete sampling (Niskin, net)"}
SAMPLING_TAGS = ("", "niskin", "net", "discrete")
NOT_APPLICABLE = "not applicable"
# Initial and final volumes of a concentrated sample: they apply only when the concentration factor is above 1 (Amanda,
# 2026-12-16); continuous mode or factor 1: not applicable, left empty (number columns: EcoTaxa takes no text there).
VOLUMES = (("initial_volume", "sample_initial_volume_ml"), ("final_volume", "sample_final_volume_ml"))


def fields_for(mode, fields=None):
    """The fields asked for in this mode: all of them in discrete mode, the ones of every sample in continuous mode."""
    fields = load_fields() if fields is None else fields
    return [f for f in fields if mode == "discrete" or not f.get("sampling")]


def saved_mode(saved):
    """The mode of the choices saved (metadata_ecotaxa.json); for choices saved before the modes: discrete if a Niskin
    or net field had a column, else continuous."""
    if saved.get("mode") in MODES:
        return saved["mode"]
    tags = {f["field"]: f.get("sampling") for f in load_fields()}
    return "discrete" if any(m.get("source") and tags.get(k) for k, m in saved.get("mapping", {}).items()) else "continuous"


def read_spreadsheet(path, sheet=None):
    """(rows as dicts, column names) of a CSV (any delimiter) or an Excel sheet (the first one if sheet is None)."""
    import pandas as pd
    if str(path).lower().endswith(".csv"):
        df = pd.read_csv(path, dtype=str, keep_default_na=False, encoding="utf-8-sig", sep=None, engine="python")
    else:
        df = pd.read_excel(path, sheet_name=sheet or 0, dtype=object)
    df.columns = [str(c).strip() for c in df.columns]
    return df.to_dict("records"), list(df.columns)


def load_fields(path=FIELDS_CSV):
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def add_field(field, ecotaxa_column, type_, unit="", default="", description="", min_="", max_="", path=FIELDS_CSV,
              sampling=""):
    """Add a field to the list kept for every future project. Returns the new list."""
    fields = load_fields(path)
    field, ecotaxa_column = field.strip().lower(), ecotaxa_column.strip().lower()
    if not re.fullmatch(r"[a-z0-9_]+", field):
        raise ValueError("The field name may only have lower-case letters, digits and _")
    if not COLUMN_RE.fullmatch(ecotaxa_column):
        raise ValueError("The EcoTaxa column must start with sample_, object_, acq_ or process_, "
                         "followed by lower-case letters, digits and _ (e.g. sample_oxygen_umol_kg)")
    if type_ not in ("f", "t"):
        raise ValueError("The type must be f (number) or t (text)")
    if any(f["field"] == field for f in fields):
        raise ValueError(f"The field {field} already exists")
    used = {c for f in fields for c in f["ecotaxa_columns"].split(";")} | set(BIN_COLUMNS)
    if ecotaxa_column in used:
        raise ValueError(f"The EcoTaxa column {ecotaxa_column} is already used")
    for bound in (min_, max_):
        if bound.strip():
            float(bound)  # ValueError if the bound is not a number
    if sampling not in SAMPLING_TAGS:
        raise ValueError("The sampling must be empty (every sample), niskin, net or discrete")
    fields.append(dict(zip(FIELD_KEYS, [field, ecotaxa_column, type_, unit.strip(), default.strip(),
                                        min_.strip(), max_.strip(), description.strip(), sampling])))
    return save_fields(fields, path)


# The app needs these columns (map, position jumps, BODC, depth): they cannot be removed from the list.
REQUIRED_COLUMNS = {"object_lat", "object_lon", "object_depth_min"}
# A number column has its unit at the end of its name (sample_depth_min_m, sample_chla_mg_m3; Amanda, 2026-12-07),
# except the fixed EcoTaxa columns (object_lat/lon, object_depth_min/max, sample_lat/lon: degrees and metres) and
# numbers without a unit (counts, ratios such as sample_concentration_factor, flags).
# The concentration factor of a sample is its initial volume / its final volume (the spreadsheet gives all three)
CONCENTRATION_TOLERANCE = 0.01


def save_fields(fields, path=FIELDS_CSV):
    """Check the whole list (edited in step 3, or after add_field / remove_field) and write it. Raises ValueError with
    every problem found; nothing is written then. Returns the list as written."""
    clean, problems, seen_fields, seen_columns = [], [], set(), set(BIN_COLUMNS) | set(FLAG_COLUMNS) | set(SAMPLING_COLUMNS)
    for i, f in enumerate(fields, 1):
        f = {k: as_text(f.get(k)) for k in FIELD_KEYS}  # a row added in the app has None or NaN
        if not any(f.values()):
            continue  # an empty row added and left empty
        f["field"] = f["field"].lower()
        f["ecotaxa_columns"] = ";".join(c.strip().lower() for c in re.split(r"[;,]", f["ecotaxa_columns"]) if c.strip())
        name = f["field"] or f"row {i}"
        if not re.fullmatch(r"[a-z0-9_]+", f["field"]):
            problems.append(f"{name}: the field name may only have lower-case letters, digits and _")
        elif f["field"] in seen_fields:
            problems.append(f"{name}: the field is twice in the list")
        seen_fields.add(f["field"])
        if not f["ecotaxa_columns"]:
            problems.append(f"{name}: no EcoTaxa column")
        for c in f["ecotaxa_columns"].split(";") if f["ecotaxa_columns"] else []:
            if not COLUMN_RE.fullmatch(c):
                problems.append(f"{name}: {c} must start with sample_, object_, acq_ or process_, followed by "
                                "lower-case letters, digits and _")
            elif c in seen_columns:
                problems.append(f"{name}: the EcoTaxa column {c} is already used")
            seen_columns.add(c)
        if f["type"] not in ("f", "t"):
            problems.append(f"{name}: the type must be f (number) or t (text)")
        for bound in ("min", "max"):
            try:
                float(f[bound] or 0)
            except ValueError:
                problems.append(f"{name}: the {bound} must be a number")
        f["sampling"] = f["sampling"].lower()
        if f["sampling"] not in SAMPLING_TAGS:
            problems.append(f"{name}: the sampling must be empty (every sample), niskin, net or discrete")
        clean.append(f)
    missing = REQUIRED_COLUMNS - seen_columns
    if missing:
        problems.append("These columns are needed by the app and cannot be removed: " + ", ".join(sorted(missing)))
    if problems:
        raise ValueError("; ".join(problems))
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, FIELD_KEYS)
        w.writeheader()
        w.writerows(clean)
    return clean


def remove_field(field, path=FIELDS_CSV):
    """Remove a field from the list shared by every project. Returns the new list."""
    fields = load_fields(path)
    if not any(f["field"] == field for f in fields):
        raise ValueError(f"No field {field} in the list")
    return save_fields([f for f in fields if f["field"] != field], path)


def as_text(v):
    """A spreadsheet cell as text: Excel dates and times in ISO form, 21.0 as 21, empty for NaN/None."""
    if v is None or (isinstance(v, float) and math.isnan(v)):
        return ""
    if isinstance(v, datetime.datetime):
        return v.strftime("%Y-%m-%d") if v.time() == datetime.time(0) else v.strftime("%Y-%m-%d %H:%M:%S")
    if isinstance(v, datetime.time):
        return v.strftime("%H:%M:%S")
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    return str(v).strip()


def guess_bin_column(columns, rows):
    """The column whose values are most often IFCB bin names."""
    def hits(c):
        return sum(bool(project.BIN_RE.search(as_text(r.get(c)))) for r in rows)
    best = max(columns, key=hits, default=None)
    return best if best is not None and hits(best) else None


def guess_source(field, columns):
    """A spreadsheet column whose name looks like the field, e.g. 'Latitude' for lat, 'Depth min (m)' for depth_min."""
    norm = {c: re.sub(r"[^a-z0-9]+", "_", c.lower()).strip("_") for c in columns}
    f = field["field"]
    # a column named exactly like one of the field's EcoTaxa columns (a metadata_for_ecotaxa file read again): the
    # sample_ one first, its object_ copy otherwise
    for col in sorted(field["ecotaxa_columns"].split(";"), key=lambda c: c.startswith("object_")):
        for c, n in norm.items():
            if n == col:
                return c
    for c, n in norm.items():
        if n == f or n in [col.split("_", 1)[1] for col in field["ecotaxa_columns"].split(";")]:
            return c
    for c, n in norm.items():
        if n.startswith(f) or f in n.split("_"):
            return c
    # The field's first word alone or with a short unit: 'Depth (m)' for depth_min, 'Niskin' for niskin_id;
    # never a column named after another field ('niskin_id' is not a niskin_date), and only for a field whose other
    # words are short ('Niskin' is not a niskin_salinity)
    if any(len(t) > 3 for t in f.split("_")[1:]):
        return None
    taken = {g["field"] for g in load_fields()} - {f}
    same_word = [c for c, n in norm.items() if n.split("_")[0] == f.split("_")[0] and n not in taken
                 and all(len(t) <= 3 for t in n.split("_")[1:])]
    return min(same_word, key=lambda c: len(norm[c]), default=None)


def new_columns(columns, rows, bin_column, used):
    """Spreadsheet columns with at least one value that no field uses (`used`: the columns chosen as sources): shown
    first in step 3 with propose_field, e.g. sal_corrected while salinity takes the column 'salinity'."""
    return [c for c in columns if c != bin_column and c not in used and str(c).strip()
            and not str(c).startswith("Unnamed") and any(as_text(r.get(c)) for r in rows)]


# Words that say how a value was processed, not what it is: sal_corrected is a salinity, temp_ctd a temperature
GENERIC_WORDS = {"corrected", "corr", "cor", "raw", "qc", "final", "adj", "adjusted", "calibrated", "cal",
                 "mean", "avg", "value", "val", "sample", "insitu", "sensor", "new", "old"}


def words(name):
    """The meaningful words of a column name: 'Sal_corrected [PSS]' -> ['sal']."""
    name = re.sub(r"[\[(][^\])]*[\])]", "", str(name)).lower()
    return [w for w in re.split(r"[^a-z0-9]+", name) if w and w not in GENERIC_WORDS and not w.isdigit()]


def closest_field(column, fields):
    """The field of the list whose name looks most like the column, or None. Each word of the column counts for the
    letters it shares with a word of the field when one is the start of the other (at least 3 letters, or the same
    short word such as id or max): sal_corrected -> salinity, depth_max_corrected -> depth_max, ctd_id -> ctd_id."""
    best, score = None, 0
    for f in fields:
        names = [f["field"]] + [c.split("_", 1)[1] for c in f["ecotaxa_columns"].split(";")]
        fwords = {w for n in names for w in n.split("_") if w}
        s = 0
        for w in words(column):
            s += max([min(len(w), len(fw)) for fw in fwords
                      if (w == fw and len(w) >= 2) or (min(len(w), len(fw)) >= 3 and (fw.startswith(w) or w.startswith(fw)))],
                     default=0)
        if s:  # a word such as final only separates two fields that tie: final_vol_mL -> final_volume, not initial_volume
            s += 0.5 * len(set(re.split(r"[^a-z0-9]+", str(column).lower())) & GENERIC_WORDS & fwords)
        if s > score:
            best, score = f, s
    return best


def propose_field(column, rows, fields=None):
    """What a spreadsheet column not used yet could be: first the closest field of the list (existing True, e.g.
    sal_corrected -> salinity, sample_salinity_pss), else a new field (existing False, e.g. 'Oxygen [umol/kg]' ->
    oxygen, sample_oxygen, f, umol/kg; the type is f when every value is a number)."""
    fields = load_fields() if fields is None else fields
    match = closest_field(column, fields)
    if match:
        return {"field": match["field"], "ecotaxa_column": match["ecotaxa_columns"], "type": match["type"],
                "unit": match["unit"], "existing": True}
    unit = re.search(r"[\[(]([^\])]+)[\])]", column)
    field = "_".join(words(column)) or re.sub(r"[^a-z0-9]+", "_", str(column).lower()).strip("_") or "new_field"
    values = [as_text(r.get(column)) for r in rows]

    def number(v):
        try:
            float(v)
            return True
        except ValueError:
            return False
    taken = {c for f in fields for c in f["ecotaxa_columns"].split(";")} | set(BIN_COLUMNS) | set(FLAG_COLUMNS) | set(SAMPLING_COLUMNS)
    while "sample_" + field in taken or field in {f["field"] for f in fields}:  # sample_time is the analysis time
        field += "_sheet"
    return {"field": field, "ecotaxa_column": "sample_" + field, "type": "f" if all(number(v) for v in values if v) else "t",
            "unit": unit.group(1).strip() if unit else "", "existing": False}


def discrete_columns(columns, rows, mode):
    """In continuous mode, the spreadsheet columns that belong to a field of discrete samples (Niskin, net…): not used
    and not proposed as new fields. Returns (columns kept, columns left out)."""
    if mode != "continuous":
        return list(columns), []
    every = load_fields()
    out = [c for c in columns if (p := propose_field(c, rows, every))["existing"]
           and any(f["field"] == p["field"] and f.get("sampling") for f in every)]
    return [c for c in columns if c not in out], out


def competing_columns(unused, rows, fields, sources):
    """{field: [the column used, then the unused columns that look like the same field]}, e.g. lat: ['latitude',
    'lat_corrected']: one spreadsheet with two latitudes, only one goes to EcoTaxa. sources: {field: column used}."""
    out = {}
    for c in unused:
        p = propose_field(c, rows, fields)
        if p["existing"] and sources.get(p["field"]):
            out.setdefault(p["field"], [sources[p["field"]]]).append(c)
    return out


def build(rows, bin_column, mapping, bins, mode="continuous"):
    """One output row per bin of `bins`.
    rows: spreadsheet rows (dicts); mapping: {field name: {"source": column or "", "default": text}}; mode: see MODES.
    Returns (columns {name: type}, output rows, problems)."""
    every = load_fields()
    if mode == "continuous":  # the fields of discrete samples are written anyway, so every cruise has the same columns
        mapping = {**mapping, **{f["field"]: {"source": "", "default": f["default"] or ("" if f["type"] == "f" else NOT_APPLICABLE)}
                                 for f in every if f.get("sampling")}}
    fields = [f for f in every if mapping.get(f["field"], {}).get("source") or mapping.get(f["field"], {}).get("default")
              or (mode == "continuous" and f.get("sampling"))]
    columns = {"bin": "t", **BIN_COLUMNS, **SAMPLING_COLUMNS}
    for f in fields:
        for c in f["ecotaxa_columns"].split(";"):
            columns[c] = f["type"]
    problems = []

    def problem(check, bin_, detail, row=None):
        problems.append({"check": check, "bin": bin_, "spreadsheet row": row or "", "detail": detail})

    by_bin = {}
    for i, r in enumerate(rows, start=2):  # row 1 is the header in the spreadsheet
        m = project.BIN_RE.search(as_text(r.get(bin_column)))
        if not m:
            if any(as_text(v) for v in r.values()):
                problem("No bin name", "", f"{as_text(r.get(bin_column))!r} in column {bin_column}", i)
            continue
        if m.group() in by_bin:
            problem("Same bin in several rows", m.group(), f"also in row {by_bin[m.group()][0]}: the first row is used", i)
            continue
        if as_text(r.get("sample_metadata_missing")).startswith("not in the spreadsheet"):
            continue  # a table of the app read again: this row was made for a bin the spreadsheet did not have
        by_bin[m.group()] = (i, r)

    # A bin name that is not in 01_raw/ is most often a typo of a bin that has no row: pair them by time
    missing = set(bins) - set(by_bin)
    for b in sorted(set(by_bin) - set(bins)):
        near = nearest_bin(b, missing)
        if near:
            missing.discard(near[0])
            problem("Bin name typo?", b, f"not in 01_raw/; probably {near[0]} ({near[1]} apart), which has no row. "
                    "Correct the spreadsheet", by_bin[b][0])
        else:
            problem("Bin not in 01_raw/", b, "no bin of 01_raw/ close in time: left out", by_bin[b][0])
    for b in sorted(missing):
        problem("Bin without metadata", b, "not in the spreadsheet: only the values 'If empty' are used")

    out = []
    for b in sorted(bins):
        dt = bin_time(b)
        row = {"bin": b, "sample_date": dt.strftime("%Y-%m-%d"), "sample_time": dt.strftime("%H:%M:%S")}
        line, r = by_bin.get(b, (None, {}))
        missing, doubtful, causes = ([] if line else ["not in the spreadsheet"]), False, []
        # Discrete mode: a row with a net value is a net sample, else a Niskin sample; the fields of the other kind
        # do not apply. Continuous mode: no field of discrete samples applies.
        if mode == "continuous":
            kind, other = "continuous", ("niskin", "net", "discrete")
        else:
            net = any(as_text(r.get(mapping[f["field"]]["source"])) for f in fields
                      if f.get("sampling") == "net" and mapping[f["field"]].get("source"))
            kind, other = ("net", ("niskin",)) if net else ("niskin", ("net",))
        row["sample_sampling_type"] = kind if line or mode == "continuous" else ""  # a bin not in the sheet: unknown
        for f in fields:
            m = mapping[f["field"]]
            if f.get("sampling") in other:
                v = m.get("default", "").strip() if mode == "continuous" else ""
                for c in f["ecotaxa_columns"].split(";"):
                    row[c] = v if v or f["type"] == "f" else NOT_APPLICABLE
                continue
            v = as_text(r.get(m["source"])) if m.get("source") else ""
            if v == "":
                v = m.get("default", "").strip()
            if v and f["type"] == "f":
                try:
                    x = float(v)
                    if not math.isfinite(x):
                        raise ValueError
                except ValueError:
                    problem("Not a number", b, f"{f['field']} = {v!r}: left empty", line)
                    v = ""
                else:
                    if (f.get("min") and x < float(f["min"])) or (f.get("max") and x > float(f["max"])):
                        problem("Out of range", b, f"{f['field']} = {v} {f['unit']}, expected {f['min']} to {f['max']}", line)
                        doubtful = True
                        causes.append(f"Out of range: {f['field']}")
            if v == "":
                missing.append(f["field"])
            for c in f["ecotaxa_columns"].split(";"):
                row[c] = v
        if mode == "discrete" and line:  # Amanda: volumes only for a concentrated sample (factor > 1)
            try:
                factor = float(row.get("sample_concentration_factor", ""))
            except ValueError:
                factor = None
            if factor == 1:  # not concentrated: the volumes do not apply (left empty: number columns)
                for field, c in VOLUMES:
                    row[c] = ""
                missing = [m for m in missing if m not in dict(VOLUMES)]
            elif factor and factor > 1:
                absent = [field for field, c in VOLUMES if row.get(c, "") == ""]
                if absent:
                    problem("Volumes of a concentrated sample", b, f"concentration_factor = {factor:g} but no "
                            f"{' and no '.join(absent)}: give both volumes", line)
                    missing += [a for a in absent if a not in missing]
                    for field, c in VOLUMES:
                        row.setdefault(c, "")
                        columns.setdefault(c, "f")
        row["sample_metadata_flag"] = 9 if missing else 3 if doubtful else 1
        row["sample_metadata_missing"] = "; ".join(missing) or "ok"
        try:  # a typo in one of the three values of a concentrated sample
            factor, initial, final = (float(row[c]) for c in ("sample_concentration_factor", "sample_initial_volume_ml",
                                                               "sample_final_volume_ml"))
        except (KeyError, TypeError, ValueError):
            pass  # not all three given: nothing to compare
        else:
            if final > 0 and abs(factor - initial / final) > CONCENTRATION_TOLERANCE * max(abs(factor), initial / final):
                problem("Concentration factor", b, f"concentration_factor = {row['sample_concentration_factor']}, but "
                        f"initial / final volume = {row['sample_initial_volume_ml']} / {row['sample_final_volume_ml']} "
                        f"= {initial / final:.4g}", line)
                doubtful = True
                causes.append("Concentration factor")
                row["sample_metadata_flag"] = 9 if row["sample_metadata_missing"] != "ok" else 3
        niskin = parse_datetime(row.get("sample_niskin_date", ""), row.get("sample_niskin_time", ""))
        if niskin and niskin > dt:
            problem("Niskin after analysis", b, f"Niskin {niskin:%Y-%m-%d %H:%M} is after the IFCB analysis {dt:%Y-%m-%d %H:%M}", line)
        row["sample_metadata_flag_causes"] = "; ".join((["Missing value"] if missing else []) + causes) or "ok"
        out.append(row)
    check_track(out, problem, mode)
    rows = {r["bin"]: r for r in out}
    for p in problems:  # checks found after the row was made: the value is doubtful, flag 3 (9 stays 9)
        r = rows.get(p["bin"])
        if r and p["check"] in DOUBTFUL_CHECKS and p["check"] not in r["sample_metadata_flag_causes"]:
            r["sample_metadata_flag"] = max(int(r["sample_metadata_flag"]), 3)
            r["sample_metadata_flag_causes"] = "; ".join(c for c in (r["sample_metadata_flag_causes"], p["check"]) if c != "ok")
    return {**columns, **FLAG_COLUMNS}, out, problems


def not_applicable_columns(row, mode, fields=None):
    """The number columns of this output row left empty because they do not apply (shown grey in the preview, as the
    text 'not applicable'): fields of discrete samples in continuous mode, the Niskin fields of a net sample and the
    other way round, the volumes of a sample not concentrated (factor 1)."""
    fields = load_fields() if fields is None else fields
    kind = row.get("sample_sampling_type")
    other = ("niskin", "net", "discrete") if mode == "continuous" else ("niskin",) if kind == "net" else \
        ("net",) if kind == "niskin" else ()
    out = {c for f in fields if f["type"] == "f" and f.get("sampling") in other for c in f["ecotaxa_columns"].split(";")}
    try:
        factor = float(row.get("sample_concentration_factor", ""))
    except ValueError:
        factor = None
    if mode == "continuous" or factor == 1:
        out |= {c for _, c in VOLUMES}
    return {c for c in out if row.get(c, "") == ""}


MAX_SHIP_KNOTS = 20  # faster than any research ship: one of the two positions is wrong
UNDERWAY_KNOTS = 5  # slower: on station, where the navigation often repeats a latitude or a longitude


def check_track(out, problem, mode="continuous"):
    """Position jumps between consecutive samples that no ship could make: a typo in lat or lon.
    Continuous mode, ship underway (> UNDERWAY_KNOTS from the bin before to the bin after): a latitude or longitude
    exactly equal to the one of the bin before while the other one changed: one coordinate was copied (PAP2025 at
    midnight). On station the navigation repeats values often (~120 bins of PAP2025): not checked there.
    Uses the Niskin time when there is one: Niskin samples are analysed later, often in batches, so the analysis
    times of two stations can be minutes apart."""
    fixes = []
    for r in out:
        try:
            t = parse_datetime(r.get("sample_niskin_date", ""), r.get("sample_niskin_time", "")) or bin_time(r["bin"])
            fixes.append((t, float(r["object_lat"]), float(r["object_lon"]), r["bin"]))
        except (KeyError, ValueError):
            pass
    fixes.sort()
    for i, ((t1, la1, lo1, b1), (t2, la2, lo2, b2)) in enumerate(zip(fixes, fixes[1:])):
        nm = distance_nm(la1, lo1, la2, lo2)
        hours = max((t2 - t1).total_seconds() / 3600, 1 / 60)
        if nm > 1 and nm / hours > MAX_SHIP_KNOTS:
            problem("Position jump", b2, f"{nm:.0f} nautical miles from {b1} in {hours:.1f} h ({nm / hours:.0f} knots)")
        t0, la0, lo0, _ = fixes[max(i - 1, 0)]
        t3, la3, lo3, _ = fixes[min(i + 2, len(fixes) - 1)]
        knots = distance_nm(la0, lo0, la3, lo3) / max((t3 - t0).total_seconds() / 3600, 1 / 60)
        if mode == "continuous" and (la1 == la2) != (lo1 == lo2) and knots > UNDERWAY_KNOTS:
            same, other = ("latitude", "longitude") if la1 == la2 else ("longitude", "latitude")
            problem("Repeated coordinate", b2, f"same {same} as {b1} ({la2 if la1 == la2 else lo2}), "
                    f"but the {other} changed")


def distance_nm(lat1, lon1, lat2, lon2):
    p1, p2 = math.radians(lat1), math.radians(lat2)
    a = (math.sin((p2 - p1) / 2) ** 2
         + math.cos(p1) * math.cos(p2) * math.sin(math.radians(lon2 - lon1) / 2) ** 2)
    return 2 * 3440.065 * math.asin(math.sqrt(min(1, a)))


def bin_time(bin_name):
    return datetime.datetime.strptime(bin_name.split("_")[0], "D%Y%m%dT%H%M%S")


def nearest_bin(bin_name, candidates, max_hours=24):
    """(candidate, 'time apart') of the same instrument closest in time, within max_hours; else None."""
    t, serial = bin_time(bin_name), bin_name.split("_")[1]
    same = [c for c in candidates if c.split("_")[1] == serial]
    if not same:
        return None
    best = min(same, key=lambda c: abs((bin_time(c) - t).total_seconds()))
    s = abs((bin_time(best) - t).total_seconds())
    if s > max_hours * 3600:
        return None
    apart = f"{s:.0f} s" if s < 60 else f"{s / 60:.0f} min" if s < 3600 else f"{s / 3600:.1f} h"
    return best, apart


def parse_datetime(date, time):
    """'2025-06-10' or '20250610' with '07:05', '07:05:00' or '070500'; None if absent or not readable."""
    d = re.fullmatch(r"(\d{4})-?(\d{2})-?(\d{2})", date.strip())
    t = re.fullmatch(r"(\d{1,2}):?(\d{2})(?::?(\d{2}))?", time.strip())
    if not d or not t:
        return None
    try:
        return datetime.datetime(*map(int, d.groups()), int(t.group(1)), int(t.group(2)), int(t.group(3) or 0))
    except ValueError:
        return None


def write_report(log_dir, problems, n_bins, source_file, name="sampling_metadata_qc_report"):
    """log/<name>_<date>.txt: a summary by check, then every problem. Returns its path."""
    os.makedirs(log_dir, exist_ok=True)
    path = os.path.join(log_dir, f"{name}_{project.stamp()}.txt")
    counts = {}
    for p in problems:
        counts[p["check"]] = counts.get(p["check"], 0) + 1
    with open(path, "w", encoding="utf-8") as f:
        f.write(f"{name.replace('_', ' ').capitalize()}, {datetime.datetime.now(datetime.timezone.utc):%Y-%m-%d %H:%M} UTC\nFrom: {source_file}\n"
                f"{n_bins} bins, {len(problems)} point{'s' if len(problems) != 1 else ''} to check\n\n")
        for check, n in counts.items():
            f.write(f"{n:6d}  {check}\n")
        f.write("\n")
        for p in problems:
            f.write(f"{p['check']}\t{p['bin'] or '-'}\trow {p['spreadsheet row'] or '-'}\t{p['detail']}\n")
    return path


def read_report(path):
    """The problems of a report written by write_report (for the figures of make_figures.py)."""
    problems = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            parts = line.rstrip("\n").split("\t")
            if len(parts) == 4 and parts[2].startswith("row "):
                row = parts[2][4:]
                problems.append({"check": parts[0], "bin": "" if parts[1] == "-" else parts[1],
                                 "spreadsheet row": "" if row == "-" else row, "detail": parts[3]})
    return problems


def write(metadata_dir, columns, out, mapping, source_file, bin_column, mode="continuous"):
    """metadata_for_ecotaxa_<YYYYMMDD-HHMMSS>.csv (UTC time of the save; Amanda, 2026-12-14), and metadata_ecotaxa.json
    with the column types (for SeaSTAR's --bindcol) and the choices made, so that the page can show them again. The
    spreadsheet versions are kept first (keep_spreadsheet); the older metadata files go to archives/. Returns the path
    of the spreadsheet version used, the one to correct next."""
    now = datetime.datetime.now(datetime.timezone.utc)
    stamp = now.strftime("%Y%m%d-%H%M%S")  # as project.stamp(), same instant as "written"
    source_file = keep_spreadsheet(metadata_dir, source_file, stamp)
    text = io.StringIO(newline="")
    w = csv.DictWriter(text, list(columns))
    w.writeheader()
    w.writerows(out)
    current = project.metadata_csv(os.path.dirname(os.path.abspath(metadata_dir)))
    choices = read_choices(metadata_dir)
    try:  # a Save that changes nothing (same table, same choices) keeps the files as they are: no new version
        with open(current, newline="", encoding="utf-8") as f:
            if f.read() == text.getvalue() and choices.get("columns") == columns:  # same table: the mapping may differ
                return source_file  # (the table read again guesses its columns by name), what goes to EcoTaxa does not
    except (OSError, TypeError):
        pass
    archives = os.path.join(metadata_dir, ARCHIVE_DIR)
    try:  # the choices of the table being replaced go to archives/ with it, under the same date-time
        with open(os.path.join(metadata_dir, OUTPUT_JSON), encoding="utf-8") as f:
            written = json.load(f).get("written", "")
        old = datetime.datetime.fromisoformat(written).astimezone(datetime.timezone.utc).strftime("%Y%m%d-%H%M%S")
        kept = os.path.join(archives, f"metadata_for_ecotaxa_{old}.json")
        if not os.path.exists(kept):
            shutil.copy2(os.path.join(metadata_dir, OUTPUT_JSON), kept)
    except (OSError, ValueError):
        pass
    for f in os.listdir(metadata_dir):  # the older tables leave the root (Amanda, 2026-12-14: no copy of the current ones)
        if project.METADATA_CSV.fullmatch(f) or f == "metadata_ecotaxa.csv":
            path, kept = os.path.join(metadata_dir, f), os.path.join(archives, f)
            if os.path.exists(kept) and filecmp.cmp(path, kept, shallow=False):
                os.remove(path)
            else:
                _move(path, kept)
            if os.path.normcase(os.path.abspath(source_file)) == os.path.normcase(os.path.abspath(path)):
                source_file = kept  # the table corrected and read again: archived with its .json
    name = f"metadata_for_ecotaxa_{stamp}"
    with open(os.path.join(metadata_dir, name + ".csv"), "w", newline="", encoding="utf-8") as f:
        f.write(text.getvalue())
    with open(os.path.join(metadata_dir, OUTPUT_JSON), "w", encoding="utf-8") as f:
        json.dump({"columns": columns, "mapping": mapping, "source_file": source_file, "bin_column": bin_column, "mode": mode,
                   "written": now.isoformat(timespec="seconds")}, f, indent=1)
    return source_file


def _move(src, dst):
    """Rename, or copy when Windows refuses (file open in Excel): nothing is lost either way."""
    try:
        shutil.move(src, dst)
    except PermissionError:
        shutil.copy2(src, dst)


SHEET_EXT = (".csv", ".xlsx", ".xls")


def keep_spreadsheet(metadata_dir, source_file, stamp):
    """Versions of the spreadsheet (Amanda, 2026-12-14, option 2): the root of 03_metadata/ keeps only
    metadata_for_ecotaxa_<stamp>.csv + metadata_ecotaxa.json, the table used AND the one to correct (read again as the
    spreadsheet: its columns have the EcoTaxa names). The first spreadsheet read is MOVED (copied if it is outside
    03_metadata/) to `archives/<name>_original_<stamp>` (UTC), never changed: ONE per project. A spreadsheet of the root
    read later goes to `archives/<name>_<stamp>`. Returns where the spreadsheet is now."""
    stem, ext = os.path.splitext(os.path.basename(source_file))
    name = VERSION.sub("", stem)
    archives = os.path.join(metadata_dir, ARCHIVE_DIR)
    os.makedirs(archives, exist_ok=True)
    same = lambda x, y: os.path.normcase(os.path.abspath(x)) == os.path.normcase(os.path.abspath(y))
    is_original = lambda f: "_original" in os.path.splitext(f)[0] and VERSION.search(os.path.splitext(f)[0])
    for f in os.listdir(metadata_dir):  # originals left at the root before 2026-12-14 go to archives/
        if is_original(f) and not os.path.exists(os.path.join(archives, f)):
            _move(os.path.join(metadata_dir, f), os.path.join(archives, f))
            if same(source_file, os.path.join(metadata_dir, f)):
                source_file = os.path.join(archives, f)
    if name in ("metadata_for_ecotaxa", "metadata_ecotaxa"):  # the table of a Save corrected: write() archives it
        return source_file
    inside = same(os.path.dirname(os.path.abspath(source_file)), metadata_dir)
    if not any(is_original(f) for f in os.listdir(archives)):
        kept = os.path.join(archives, f"{name}_original_{stamp}{ext}")
        (_move if inside else shutil.copy2)(source_file, kept)  # a file elsewhere (Downloads…) is left where it is
        return kept
    if inside and not is_original(stem):
        kept = os.path.join(archives, f"{name}_{stamp}{ext}")
        _move(source_file, kept)
        return kept
    return source_file


def read_choices(metadata_dir):
    try:
        with open(os.path.join(metadata_dir, OUTPUT_JSON), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def bindcol_args(columns):
    """--bindcol of each column to itself, except the bin column used for the join."""
    return [f"{c}:{t}:{c}" for c, t in columns.items() if c != "bin"]
