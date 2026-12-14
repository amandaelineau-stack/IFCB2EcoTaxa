"""EcoTaxa import files (no UI code here).

From the command line, after `seastar ifcb_to_ecotaxa`, to add the blobs to the zips it made:
    python ecotaxa.py --blobs <project folder> <zip> [<zip> ...]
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


NO_BLOB_COLUMN = "sample_rois_without_blob"


def drop_without_blob(zip_path):
    """Remove the objects where WHOI found no blob (object_numblobs 0: every feature 0, the ratios empty; often a
    faint particle or noise) from an EcoTaxa zip (table and image) or one .tsv table, rewritten in place (Amanda,
    2026-12-14). Returns how many were removed; their number goes to NO_BLOB_COLUMN."""
    removed, gone = 0, set()

    def keep(data):
        nonlocal removed
        rows = list(csv.reader(io.StringIO(data.decode("utf-8")), delimiter="\t"))
        if "object_numblobs" not in rows[0]:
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
        text = io.StringIO()
        csv.writer(text, delimiter="\t", lineterminator="\n").writerows(out)
        return text.getvalue()

    tmp = zip_path + ".tmp"
    if zip_path.endswith(".tsv"):
        with open(zip_path, "rb") as f:
            text = keep(f.read())
        with open(tmp, "w", encoding="utf-8", newline="") as f:
            f.write(text)
    else:
        with zipfile.ZipFile(zip_path) as src:
            tables = {item.filename: keep(src.read(item)) for item in src.infolist() if item.filename.endswith(".tsv")}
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
