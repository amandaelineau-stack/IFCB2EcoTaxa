import os as _os, sys as _sys
_REPO = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
_sys.path[:0] = [_os.path.join(_REPO, "ifcb2ecotaxa"), _os.path.join(_REPO, "scripts")]  # run from anywhere
import csv
import io
import os
import tempfile
import zipfile

import ecotaxa
import project

B = "D20260802T010203_IFCB225"


def test_add_blobs():
    with tempfile.TemporaryDirectory() as root:
        blobs = project.blob_zip(root, B)
        os.makedirs(os.path.dirname(blobs))
        with zipfile.ZipFile(blobs, "w") as z:  # blobs of ROIs 2 and 3, not of ROI 4
            z.writestr(f"{B}_00002.png", b"blob2")
            z.writestr(f"{B}_00003.png", b"blob3")
        tsv = "object_id\timg_file_name\timg_rank\tobject_area\n[t]\t[t]\t[f]\t[f]\n" + "".join(
            f"{B}_{n:05d}\t{B}_{n:05d}.png\t0\t{n * 10}\n" for n in (2, 3, 4))
        out = os.path.join(root, "upload.zip")
        with zipfile.ZipFile(out, "w") as z:
            z.writestr("upload_part1/ecotaxa_x.tsv", tsv)
            for n in (2, 3, 4):
                z.writestr(f"upload_part1/{B}_{n:05d}.png", b"image")

        assert ecotaxa.add_blobs(out, root) == 2
        with zipfile.ZipFile(out) as z:
            assert z.read(f"upload_part1/{B}_00002_blob.png") == b"blob2"
            rows = list(csv.reader(io.StringIO(z.read("upload_part1/ecotaxa_x.tsv").decode()), delimiter="\t"))
        assert rows[1] == ["[t]", "[t]", "[f]", "[f]"]
        assert rows[2:] == [[f"{B}_00002", f"{B}_00002.png", "0", "20"], [f"{B}_00002", f"{B}_00002_blob.png", "1", "20"],
                            [f"{B}_00003", f"{B}_00003.png", "0", "30"], [f"{B}_00003", f"{B}_00003_blob.png", "1", "30"],
                            [f"{B}_00004", f"{B}_00004.png", "0", "40"]], rows
        assert ecotaxa.add_blobs(out, root) == 0  # a second run adds nothing
        with zipfile.ZipFile(out) as z:
            assert len(z.read("upload_part1/ecotaxa_x.tsv").decode().splitlines()) == 7



def test_add_columns():
    QC = {"object_qc_images": "f", "object_qc_images_flag": "f", "object_qc_saturated_signal": "t",
          "object_qc_saturated_signal_flag": "f", "object_qc_flag": "f", "object_qc_flag_causes": "t", "object_qc_procedure": "t"}
    with tempfile.TemporaryDirectory() as root:
        out = os.path.join(root, "upload.zip")
        with zipfile.ZipFile(out, "w") as z:
            z.writestr("p/ecotaxa_x.tsv", "object_id\tobject_area\n[t]\t[f]\na_1\t20\na_2\t30\n")
            z.writestr("p/a_1.png", b"image")
        assert ecotaxa.add_columns(out, QC) == 7
        assert ecotaxa.add_columns(out, QC) == 0  # a second run adds nothing
        with zipfile.ZipFile(out) as z:
            rows = list(csv.reader(io.StringIO(z.read("p/ecotaxa_x.tsv").decode()), delimiter="\t"))
            assert z.read("p/a_1.png") == b"image"
        assert rows[0] == ["object_id", "object_area", *QC], rows[0]
        assert rows[1][2:4] == ["[f]", "[f]"] and rows[1][4] == "[t]" and rows[2] == ["a_1", "20"] + [""] * 7, rows
        table = os.path.join(root, "ecotaxa_x.tsv")  # a table alone (make_ecotaxa.py --tables-only)
        with open(table, "w", encoding="utf-8", newline="") as f:
            f.write("object_id\tsample_ctd_id\n[t]\t[t]\na_1\tCTD 3 é\n")
        assert ecotaxa.add_columns(table, QC) == 7
        with open(table, encoding="utf-8", newline="") as f:
            text = f.read()
        assert "\r" not in text and text.splitlines()[2].startswith("a_1\tCTD 3 é\t"), text
        other = os.path.join(root, "ecotaxa_y.tsv")  # a column removed (acq_operator in make_ecotaxa)
        with open(other, "w", encoding="utf-8", newline="") as f:
            f.write("object_id\tprocess_date\tacq_operator\tacq_instrument\tacq_sn\n[t]\t[t]\t[t]\t[t]\t[t]\na_1\td\tSophie\tIFCB\tIFCB225\n")
        ecotaxa.add_columns(other, {"process_operator": "t"}, {"process_operator": "Amanda"}, drop=("acq_operator",),
                            rename=ecotaxa.acq_to_sample, order=ecotaxa.PROCESS_ORDER, convert=ecotaxa.CONVERT)
        with open(other, encoding="utf-8", newline="") as f:
            assert f.read().splitlines() == ["object_id\tprocess_acq_instrument\tprocess_acq_instrument_sn\tprocess_date\tprocess_operator",
                                             "[t]\t[t]\t[t]\t[t]\t[t]", "a_1\tIFCB\t225\td\tAmanda"]
        assert ecotaxa.acq_to_sample("acq_id") == "acq_id" and ecotaxa.acq_to_sample("acq_qc_x") == "sample_qc_x"
        # a value on every row (the versions of the pipeline and SeaSTAR), placed just after another column
        assert ecotaxa.add_columns(table, {"process_seastar_release": "t", "process_ifcb_ecotaxa_pipeline_release": "t"},
                                   {"process_seastar_release": "0.19", "process_ifcb_ecotaxa_pipeline_release": "v1"},
                                   after={"process_seastar_release": "object_id",
                                          "process_ifcb_ecotaxa_pipeline_release": "process_seastar_release"}) == 2
        with open(table, encoding="utf-8", newline="") as f:
            rows = list(csv.reader(f, delimiter="\t"))
        assert rows[0][:3] == ["object_id", "process_seastar_release", "process_ifcb_ecotaxa_pipeline_release"], rows[0]
        assert rows[1][:3] == ["[t]"] * 3 and rows[2][:4] == ["a_1", "0.19", "v1", "CTD 3 é"], rows[2]


def test_split_title():
    import ecotaxa_api
    for title, expected in (("IFCB PAP2025 1/4", ("IFCB PAP2025", 1)), ("IFCB PAP2025 (2 of 4)", ("IFCB PAP2025", 2)),
                            ("IFCB JC278 part 3", ("IFCB JC278", 3)), ("IFCB AR7E 1 sur 3", ("IFCB AR7E", 1)),
                            ("IFCB_AR7E_p2", ("IFCB_AR7E", 2)), ("IFCB CE26008 AR7E", ("IFCB CE26008 AR7E", None)),
                            ("IFCB 2025", ("IFCB 2025", None)), ("1/4", ("1/4", None))):
        assert ecotaxa_api.split_title(title) == expected, (title, ecotaxa_api.split_title(title))


def test_drop_without_blob():
    with tempfile.TemporaryDirectory() as root:
        z = os.path.join(root, "a.zip")
        with zipfile.ZipFile(z, "w") as f:
            f.writestr("ecotaxa_a.tsv", "object_id\timg_file_name\tobject_numblobs\n[t]\t[t]\t[f]\n"
                                        "a_1\ta_1.png\t1\na_2\ta_2.png\t0\na_3\ta_3.png\t0.0\n")
            for n in ("a_1.png", "a_2.png", "a_3.png"):
                f.writestr(n, b"png")
        assert ecotaxa.drop_without_blob(z) == 2
        with zipfile.ZipFile(z) as f:
            assert sorted(f.namelist()) == ["a_1.png", "ecotaxa_a.tsv"]
            assert f.read("ecotaxa_a.tsv").decode().splitlines()[2:] == ["a_1\ta_1.png\t1"]
        # every object without blob (A16N D20230325T061303): NoObject, zip left as it was
        with zipfile.ZipFile(z, "w") as f:
            f.writestr("ecotaxa_a.tsv", "object_id\timg_file_name\tobject_numblobs\n[t]\t[t]\t[f]\na_2\ta_2.png\t0\n")
        try:
            ecotaxa.drop_without_blob(z)
            assert False, "NoObject expected"
        except ecotaxa.NoObject:
            pass
        with zipfile.ZipFile(z) as f:
            assert len(f.read("ecotaxa_a.tsv").decode().splitlines()) == 3



def test_compare_metadata():
    rows, diffs = ecotaxa.compare_metadata({"sample_lat": "f", "sample_time": "t"},
                                           {"a": {"sample_lat": "f", "sample_time": "t"},
                                            "b": {"sample_lat": "t", "sample_long": "f"}})
    assert diffs == {"a": 0, "b": 3}, diffs
    assert [r["Column"] for r in rows] == ["sample_lat", "sample_long", "sample_time"]
    assert rows[0] == {"Column": "sample_lat", "Here": "[f]", "a": "[f]", "b": "[t]"}
    h = {"columns": ["object_id", "object_lat", "sample_id", "sample_qc_flag", "sample_salinity_pss"],
         "types": ["[t]", "[f]", "[t]", "[f]", "[f]"]}
    assert ecotaxa.metadata_types(h) == {"object_lat": "f", "sample_salinity_pss": "f"}

def test_tables_only_and_zip():
    tmp = tempfile.mkdtemp()
    table = os.path.join(tmp, "t.tsv")
    with open(table, "w", encoding="utf-8", newline="") as f:  # as SeaSTAR --tableonly; sample_depth_min bound
        f.write("object_id\tsample_meta_qc_by\tsample_depth_min\tobject_area\n[t]\t[t]\t[f]\t[f]\n"
                "B_1\tA B\t5\t10\nB_2\tA B\t5\t20\n")
    ecotaxa.add_image_columns(table, bound={"sample_depth_min"})
    rows = list(csv.reader(open(table, encoding="utf-8"), delimiter="\t"))
    assert rows[0] == ["object_id", "sample_meta_qc_by", "img_file_name", "img_rank", "sample_depth_min", "object_area"]
    assert rows[1][2:4] == ["[t]", "[f]"] and rows[2][2:4] == ["B_1.png", "0"]
    old = os.path.join(tmp, "old.zip")  # a zip made earlier: B_1 with its blob, B_3 dropped since
    with zipfile.ZipFile(old, "w") as z:
        z.writestr("p_B_part1/ecotaxa_B.tsv", "old table")
        for n in ("B_1.png", "B_1_blob.png", "B_2.png", "B_3.png"):
            z.writestr("p_B_part1/" + n, n)
    new = os.path.join(tmp, "new.zip")
    assert ecotaxa.table_into_zip(table, old, new, only_if_changed=True) == (True, 0)  # "old table": it changed
    with zipfile.ZipFile(new) as z:
        assert sorted(z.namelist()) == ["p_B_part1/B_1.png", "p_B_part1/B_1_blob.png", "p_B_part1/B_2.png",
                                        "p_B_part1/ecotaxa_B.tsv"]
        assert z.read("p_B_part1/ecotaxa_B.tsv").decode() == open(table, encoding="utf-8").read()  # same table
    rows = list(csv.reader(open(table, encoding="utf-8"), delimiter="\t"))
    assert [r[2:4] for r in rows[2:]] == [["B_1.png", "0"], ["B_1_blob.png", "1"], ["B_2.png", "0"]]
    # the same table again (without its blob rows, as SeaSTAR makes it): nothing to write
    with open(table, "w", encoding="utf-8", newline="") as f:
        csv.writer(f, delimiter="\t", lineterminator="\n").writerows([r for r in rows if r[3] != "1"])
    assert ecotaxa.table_into_zip(table, new, os.path.join(tmp, "again.zip"), only_if_changed=True) == (False, 0)
    a = [["object_id", "process_date", "x"], ["[t]", "[t]", "[f]"], ["B_1", "20261214", "1"]]
    b = [["x", "object_id", "process_date"], ["[f]", "[t]", "[t]"], ["1", "B_1", "20261215"]]
    assert ecotaxa.same_table(a, b)  # other column order, other run date: the same
    assert not ecotaxa.same_table(a, [b[0], b[1], ["2", "B_1", "20261215"]])  # a value changed


def test_text_max():
    import tempfile
    path = os.path.join(tempfile.mkdtemp(), "ecotaxa_x.tsv")
    with open(path, "w", encoding="utf-8") as f:
        f.write("object_id\tprocess_note\n[t]\t[t]\na\t" + "x" * 251 + "\n")
    try:
        ecotaxa.add_columns(path, {"process_new": "t"})
        assert False, "a text of 251 characters must be refused"
    except ValueError as e:
        assert "process_note" in str(e)


if __name__ == "__main__":
    test_text_max()
    test_tables_only_and_zip()
    test_compare_metadata()
    test_add_blobs()
    test_add_columns()
    test_split_title()
    test_drop_without_blob()
    print("ok")
