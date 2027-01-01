"""EcoTaxa import files (no UI code here).

From the command line, after `seastar ifcb_to_ecotaxa`, to add the blobs to the zips it made:
    python ifcb2ecotaxa/ecotaxa.py --blobs <project folder> <zip> [<zip> ...]
"""
import argparse
import csv
import glob
import io
import os
import sys
import zipfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import project


def add_blobs(zip_path, root):
    """Add the WHOI blob of each image to an EcoTaxa zip made by SeaSTAR, as a second image of the object.

    EcoTaxa takes several images per object as several rows with the same object_id: the image (img_rank 0) and
    here its blob (img_rank 1), with the same measurements. The zip is rewritten in place.
    Returns the number of blobs added."""
    tmp = zip_path + ".tmp"
    added = 0
    blob_zips = {}
    with zipfile.ZipFile(zip_path) as src, zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as dst:
        for item in src.infolist():
            data = src.read(item)
            if not item.filename.endswith(".tsv"):
                dst.writestr(item, data)
                continue
            folder = os.path.dirname(item.filename)
            rows = list(csv.reader(io.StringIO(data.decode("utf-8")), delimiter="\t"))
            header, types, body = rows[0], rows[1], rows[2:]
            name_col, rank_col, id_col = (header.index(c) for c in ("img_file_name", "img_rank", "object_id"))
            if any(r[rank_col] == "1" for r in body):  # blobs already added: run twice, nothing to do
                dst.writestr(item, data)
                continue
            out = [header, types]
            for r in body:
                out.append(r)
                if r[rank_col] not in ("0", "0.0"):
                    continue
                bin_name = r[id_col].rsplit("_", 1)[0]
                if bin_name not in blob_zips:
                    path = project.blob_zip(root, bin_name)
                    blob_zips[bin_name] = zipfile.ZipFile(path) if os.path.isfile(path) else None
                blobs, blob_name = blob_zips[bin_name], r[id_col] + ".png"
                if blobs is None or blob_name not in blobs.namelist():
                    continue
                file_name = r[id_col] + "_blob.png"
                dst.writestr(f"{folder}/{file_name}" if folder else file_name, blobs.read(blob_name))
                blob_row = list(r)
                blob_row[name_col], blob_row[rank_col] = file_name, "1"
                out.append(blob_row)
                added += 1
            text = io.StringIO()
            csv.writer(text, delimiter="\t", lineterminator="\n").writerows(out)
            dst.writestr(item, text.getvalue())
    for z in blob_zips.values():
        if z:
            z.close()
    os.replace(tmp, zip_path)
    return added


# The columns SeaSTAR (ifcb_to_ecotaxa/job.py) puts in the header just before img_file_name / img_rank, in its order
SEASTAR_BEFORE_IMG = ("sample_ship", "sample_cruise", "sample_project", "sample_stationid", "sample_ctdcast",
                      "sample_barcode", "sample_comment", "sample_samplinggear", "sample_initial_col_vol_m3",
                      "sample_concentrated_sample_volume", "sample_dilution_factor", "sample_operator",
                      "sample_dilution_method", "sample_fixative", "sample_sieve_min_um", "sample_sieve_max_um",
                      "process_min_thresh", "process_max_thresh", "process_pixel_um", "sample_depth_min",
                      "sample_depth_max", "sample_meta_qc_by")


def _read_tsv(path):
    with open(path, encoding="utf-8", newline="") as f:
        return list(csv.reader(f, delimiter="\t"))


def _write_tsv(path, rows):
    with open(path, "w", encoding="utf-8", newline="") as f:
        csv.writer(f, delimiter="\t", lineterminator="\n").writerows(rows)


def add_image_columns(table_path, bound=()):
    """img_file_name / img_rank put back in a table SeaSTAR made with --tableonly, where SeaSTAR puts them in a zip
    (Amanda, 2026-12-14: the tables without images have the structure of the tables of the zips). `bound`: the
    columns of --bindcol, which come after img_ even when they have a name of SEASTAR_BEFORE_IMG (sample_depth_min)."""
    header, types, *body = _read_tsv(table_path)
    at = max(header.index(c) for c in SEASTAR_BEFORE_IMG if c in header and c not in bound) + 1
    id_col = header.index("object_id")
    _write_tsv(table_path, [header[:at] + ["img_file_name", "img_rank"] + header[at:],
                            types[:at] + ["[t]", "[f]"] + types[at:]]
               + [r[:at] + [r[id_col] + ".png", "0"] + r[at:] for r in body])


UNCOMPARED = ("process_date", "process_time")  # the time of each run: not a change of the table


def same_table(a, b):
    """Two EcoTaxa tables (lists of rows) with the same columns, types and values row by row, apart from UNCOMPARED.
    By column name: SeaSTAR does not always put the columns in the same order."""
    if sorted(a[0]) != sorted(b[0]) or len(a) != len(b):
        return False
    keys = [c for c in a[0] if c not in UNCOMPARED]
    ia, ib = [a[0].index(c) for c in keys], [b[0].index(c) for c in keys]
    return all([ra[i] for i in ia] == [rb[i] for i in ib] for ra, rb in zip(a[1:], b[1:]))


def table_into_zip(table_path, zip_path, new_zip, only_if_changed=False):
    """A zip of the bin made earlier gets the new table (Amanda, 2026-12-14: no wrong table left in a zip): the blob
    rows the zip had are added to the table (img_rank 1, as add_blobs), and `new_zip` = that table + the images it
    names (images of objects no longer in the table are left out). With `only_if_changed`, nothing is written when
    the table of the zip is the same (same_table). Returns (written, number of images the zip lacks)."""
    header, types, *body = _read_tsv(table_path)
    name_col, rank_col, id_col = (header.index(c) for c in ("img_file_name", "img_rank", "object_id"))
    with zipfile.ZipFile(zip_path) as src:
        tsv = next(n for n in src.namelist() if n.endswith(".tsv"))
        folder = os.path.dirname(tsv)
        files = {n[len(folder) + 1 if folder else 0:]: n for n in src.namelist() if n != tsv}
        rows = [header, types]
        for r in body:
            rows.append(r)
            blob = r[id_col] + "_blob.png"
            if r[rank_col] in ("0", "0.0") and blob in files:
                b = list(r)
                b[name_col], b[rank_col] = blob, "1"
                rows.append(b)
        if only_if_changed and same_table(list(csv.reader(io.StringIO(src.read(tsv).decode("utf-8")), delimiter="\t")), rows):
            return False, 0
        _write_tsv(table_path, rows)
        names = [r[name_col] for r in rows[2:]]
        with zipfile.ZipFile(new_zip, "w", zipfile.ZIP_DEFLATED) as dst:
            with open(table_path, "rb") as f:
                dst.writestr(tsv, f.read())
            for n in names:
                if n in files:
                    dst.writestr(src.getinfo(files[n]), src.read(files[n]))
    return True, sum(n not in files for n in names)


NO_BLOB_COLUMN = "sample_rois_without_blob"


class NoObject(ValueError):
    """A table with no object left: EcoTaxa refuses it ("No object to import")."""


def drop_without_blob(zip_path):
    """Remove the objects where WHOI found no blob (object_numblobs 0: every feature 0, the ratios empty; often a
    faint particle or noise) from an EcoTaxa zip (table and image) or one .tsv table, rewritten in place (Amanda,
    2026-12-14). Returns how many were removed; their number goes to NO_BLOB_COLUMN. NoObject, and nothing rewritten,
    when no object is left (A16N D20230325T061303: one ROI, without blob)."""
    removed, gone, left = 0, set(), 0

    def keep(data):
        nonlocal removed, left
        rows = list(csv.reader(io.StringIO(data.decode("utf-8")), delimiter="\t"))
        if not rows or "object_numblobs" not in rows[0]:
            left += max(len(rows) - 2, 0)
            return data.decode("utf-8")
        i, f = rows[0].index("object_numblobs"), rows[0].index("img_file_name") if "img_file_name" in rows[0] else None
        out = rows[:2]
        for r in rows[2:]:
            try:
                empty = float(r[i]) == 0
            except ValueError:
                empty = False
            if empty:
                removed += 1
                if f is not None:
                    gone.add(r[f])
            else:
                out.append(r)
        left += len(out) - 2
        text = io.StringIO()
        csv.writer(text, delimiter="\t", lineterminator="\n").writerows(out)
        return text.getvalue()

    tmp = zip_path + ".tmp"
    if zip_path.endswith(".tsv"):
        with open(zip_path, "rb") as f:
            text = keep(f.read())
        if not left:
            raise NoObject(f"no object left ({removed} without blob)")
        with open(tmp, "w", encoding="utf-8", newline="") as f:
            f.write(text)
    else:
        with zipfile.ZipFile(zip_path) as src:
            tables = {item.filename: keep(src.read(item)) for item in src.infolist() if item.filename.endswith(".tsv")}
            if not left:
                raise NoObject(f"no object left ({removed} without blob)")
            with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as dst:
                for item in src.infolist():
                    if item.filename in tables:
                        dst.writestr(item, tables[item.filename])
                    elif os.path.basename(item.filename) not in gone:
                        dst.writestr(item, src.read(item))
    os.replace(tmp, zip_path)
    return removed


KEEP_ACQ = ("acq_id",)  # the id of the EcoTaxa acquisition (= the bin)
# The instrument and its serial number: data of the instrument, not of the sample (Amanda, 2026-12-14). EcoTaxa's
# exports (Darwin Core) take the instrument of the project, not acq_instrument.
ACQ_RENAMED = {"acq_instrument": "process_acq_instrument", "acq_sn": "process_acq_instrument_sn"}
# process_acq_instrument_sn: the number only (225, not IFCB225; Amanda, 2026-12-14)
CONVERT = {"process_acq_instrument_sn": lambda v: v.removeprefix("IFCB")}
# Order of the process_ columns (Amanda, 2026-12-14): instrument, serial number, features, versions, date, time, who
PROCESS_ORDER = ["process_id", "process_acq_instrument", "process_acq_instrument_sn", "process_pixel_um", "process_feature_extractor",
                 "process_feature_extractor_release", "process_seastar_release", "process_ifcb_ecotaxa_pipeline_release",
                 "process_qc_procedure", "process_date", "process_time", "process_operator"]


def acq_to_sample(name):
    """acq_x → sample_x (one acquisition = the sample), except acq_id; acq_instrument, acq_sn → ACQ_RENAMED."""
    if name in ACQ_RENAMED:
        return ACQ_RENAMED[name]
    return "sample_" + name[4:] if name.startswith("acq_") and name not in KEEP_ACQ else name


TEXT_MAX = 250  # characters of a free text column in EcoTaxa (VARCHAR(250))


def add_columns(zip_path, columns, values=None, after=None, drop=(), rename=None, order=(), convert=None):
    """Add the columns {name: "t" or "f"} that the tables of an EcoTaxa zip (or one .tsv table) do not have yet, at the
    end of each row: empty or with the value given in `values`
    {name: value} on every row (e.g. the versions of the pipeline and SeaSTAR). `after` {name: column} puts a new column
    just after another one, when the table has it (applied in order, so a column can follow one placed just before).
    `drop`: columns removed (e.g. acq_operator, the same as sample_operator); `rename`: a function of the name of each
    column kept (e.g. acq_to_sample); `order`: columns put together in this order, where the first of them is (e.g.
    PROCESS_ORDER); `convert` {name: function}: applied to each value of that column (e.g. CONVERT). Rewritten in
    place. Returns the number added."""
    values, after, order_ = values or {}, after or {}, list(order)

    def add(data):
        rows = list(csv.reader(io.StringIO(data.decode("utf-8")), delimiter="\t"))
        keep = [i for i, c in enumerate(rows[0]) if c not in drop]
        rows = [[r[i] for i in keep] for r in rows]
        if rename:
            rows[0] = [rename(c) for c in rows[0]]
            if len(set(rows[0])) < len(rows[0]):
                raise ValueError(f"Two columns with the same name after renaming: {sorted(c for c in rows[0] if rows[0].count(c) > 1)}")
        for c, f in (convert or {}).items():
            if c in rows[0]:
                i = rows[0].index(c)
                for r in rows[2:]:
                    r[i] = f(r[i])
        new = [c for c in columns if c not in rows[0]]
        rows[0] += new
        rows[1] += [f"[{columns[c]}]" for c in new]
        for r in rows[2:]:
            r += [values.get(c, "") for c in new]
        order = list(rows[0])
        for c, anchor in after.items():
            if c in new and anchor in order:
                order.remove(c)
                order.insert(order.index(anchor) + 1, c)
        group = [c for c in order if c in order_]
        if group:
            at = order.index(group[0])
            rest = [c for c in order if c not in order_]
            order = rest[:at] + [c for c in order_ if c in group] + rest[at:]
        for i, (c, t) in enumerate(zip(rows[0], rows[1])):  # EcoTaxa stores free text in 250 characters: the import fails
            longest = max((len(r[i]) for r in rows[2:]), default=0)
            if t == "[t]" and longest > TEXT_MAX:
                raise ValueError(f"{c}: a value of {longest} characters, EcoTaxa accepts {TEXT_MAX} at most: shorten it "
                                 "(in the spreadsheet, or leave that column out in step 3)")
        if order != rows[0]:
            index = [rows[0].index(c) for c in order]
            rows = [[r[i] for i in index] for r in rows]
        text = io.StringIO()
        csv.writer(text, delimiter="\t", lineterminator="\n").writerows(rows)
        return text.getvalue(), len(new)

    tmp = zip_path + ".tmp"
    if zip_path.endswith(".tsv"):
        with open(zip_path, "rb") as f:
            text, added = add(f.read())
        with open(tmp, "w", encoding="utf-8", newline="") as f:
            f.write(text)
        os.replace(tmp, zip_path)
        return added
    added = 0
    with zipfile.ZipFile(zip_path) as src, zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as dst:
        for item in src.infolist():
            data = src.read(item)
            if not item.filename.endswith(".tsv"):
                dst.writestr(item, data)
                continue
            text, n = add(data)
            added = max(added, n)
            dst.writestr(item, text)
    os.replace(tmp, zip_path)
    return added


# ---------------------------------------------------------------- comparing the metadata columns of EcoTaxa tables
# Step 3, before the Save (Amanda, 2026-12-14): the metadata columns being made against the tables already made, of
# this project or of others, so that every project gets the same names and types. Only rows 1 and 2 of ONE table
# per project are read (a zip: its .tsv only, not the images), fast enough on the network drive.
OBJECT_METADATA = {"object_lat", "object_lon", "object_depth_min", "object_depth_max"}  # object_date/time: SeaSTAR, step 5
# sample_ columns written by steps 2 and 5, not by step 3: not compared
STEP5_SAMPLE = {"sample_id", "sample_operator", "sample_meta_qc_by", "sample_project", "sample_ship", "sample_cruise",
                NO_BLOB_COLUMN, *project.QC_EXPORT}


def _read_header(path, root):
    """{"file", "columns", "types"} of the first .tsv of a table or zip, or None."""
    try:
        if path.lower().endswith(".zip"):
            with zipfile.ZipFile(path) as z:
                tsv = next((n for n in z.namelist() if n.lower().endswith(".tsv")), None)
                if tsv is None:
                    return None
                with z.open(tsv) as fh:
                    rows = list(_two_rows(io.TextIOWrapper(fh, encoding="utf-8", errors="replace")))
        else:
            with open(path, encoding="utf-8", errors="replace") as fh:
                rows = list(_two_rows(fh))
    except (OSError, zipfile.BadZipFile):
        return None
    rows += [[]] * (2 - len(rows))
    return {"file": os.path.relpath(path, root).replace("\\", "/"), "columns": rows[0], "types": rows[1]}


def _two_rows(fh):
    for i, row in enumerate(csv.reader(fh, delimiter="\t")):
        yield row
        if i == 1:
            break


def first_table_header(root):
    """Rows 1 and 2 of ONE EcoTaxa table of a project: the tables of step 5, else its zips, else (older projects) the
    first table of a folder with 'ecotaxa' in its name (not the _old ones). None when the project has none."""
    for sub in (project.TABLE_DIR, project.ZIP_DIR):
        try:
            with os.scandir(os.path.join(root, sub)) as it:
                for e in it:
                    if e.name.lower().endswith((".tsv", ".zip")):
                        h = _read_header(e.path, root)
                        if h and h["columns"]:
                            return h
        except OSError:
            pass
    for folder, dirs, files in os.walk(root):
        rel = os.path.relpath(folder, root)
        depth = 0 if rel == "." else rel.count(os.sep) + 1
        dirs[:] = sorted(d for d in dirs if "_old" not in d.lower()
                         and ("ecotaxa" in rel.lower() or (depth < 2 and ("ecotaxa" in d.lower() or d == "archives"))))
        if "ecotaxa" in rel.lower():
            for f in sorted(files):
                if f.lower().endswith((".tsv", ".zip")):
                    h = _read_header(os.path.join(folder, f), root)
                    if h and h["columns"]:
                        return h
    return None


def metadata_types(header):
    """{column: "f" or "t"} of the metadata columns of a table header (those step 3 writes)."""
    try:
        from seastartool.jobs.ifcb_to_ecotaxa.job import HDR_SETTINGS
        skip = STEP5_SAMPLE | {"sample_" + v for v in HDR_SETTINGS.values()}
    except ImportError:
        skip = STEP5_SAMPLE
    out = {}
    for c, t in zip(header["columns"], header["types"] + [""] * len(header["columns"])):
        c = c.strip().lower()
        if (c.startswith("sample_") or c in OBJECT_METADATA) and c not in skip:
            out[c] = t.strip().strip("[]").lower()
    return out


def compare_metadata(here, others):
    """Rows {"Column", "Here", <project>…} for each column missing somewhere or of another type ("—" = absent), and
    {project: number of differences}. here: {column: type}; others: {project: {column: type}}."""
    rows, diffs = [], {name: 0 for name in others}
    for c in sorted(set(here).union(*others.values()) if others else here):
        types = {name: cols.get(c) for name, cols in others.items()}
        if all(t == here.get(c) for t in types.values()):
            continue
        rows.append({"Column": c, "Here": f"[{here[c]}]" if c in here else "—",
                     **{name: f"[{t}]" if t else "—" for name, t in types.items()}})
        for name, t in types.items():
            diffs[name] += t != here.get(c)
    return rows, diffs


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--blobs", action="store_true", required=True,
                        help="add the WHOI blob of each image as a second image of the object (img_rank 1)")
    parser.add_argument("project", help="IFCB project folder, where 05_blobs_features/blobs/ is")
    parser.add_argument("zips", nargs="+", help="EcoTaxa zips made by SeaSTAR (wildcards allowed)")
    args = parser.parse_args()
    zips = sorted({z for pattern in args.zips for z in (glob.glob(pattern) or [pattern])})
    for z in zips:
        if not os.path.isfile(z):
            print(f"[ERR] No file {z}")
            continue
        print(f"{z}: {add_blobs(z, args.project)} blobs added")


if __name__ == "__main__":
    main()
