import os as _os, sys as _sys
_REPO = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
_sys.path[:0] = [_os.path.join(_REPO, "ifcb2ecotaxa"), _os.path.join(_REPO, "scripts")]  # run from anywhere
import hashlib
import json
import os
import subprocess
import sys
import tempfile

import openpyxl

import make_ifdo
import project

A, B = "D20250810T164958_IFCB225", "D20250810T171346_IFCB225"


def test_make_ifdo():
    with tempfile.TemporaryDirectory() as tmp:
        root = os.path.join(tmp, "ifcb_sn225_t1_test")
        day = os.path.join(root, project.RAW, "D20250810")
        os.makedirs(day)
        os.makedirs(os.path.join(root, project.METADATA))
        for b in (A, B):
            for ext in (".adc", ".hdr", ".roi"):
                with open(os.path.join(day, b + ext), "wb") as f:
                    f.write((b + ext).encode())
        with open(os.path.join(root, project.METADATA, "metadata_for_ecotaxa_20261214-120000.csv"), "w", encoding="utf-8") as f:
            f.write(f"bin,object_lat,object_lon,object_depth_min\n{A},48.97,-16.5,30\n")
        run = [sys.executable, make_ifdo.__file__, root]
        subprocess.run(run, check=True, capture_output=True)

        ref = json.load(open(make_ifdo.ref_path(root, A)))
        assert ref["files"][2] == {"relative_path": f"../../01_raw/D20250810/{A}.roi",
                                   "sha256": hashlib.sha256((A + ".roi").encode()).hexdigest()}
        wb = openpyxl.load_workbook(make_ifdo.xlsx_path(root))
        rows = [r[1:8] for r in wb["Event items"].iter_rows(min_row=4, values_only=True)]
        assert rows[0][:5] == ("D20250810T164958", f"refs/{A}.json", 48.97, -16.5, -30), rows
        assert rows[0][5] == ref["set_uuid"] and rows[1][2] is None  # B: no position in step 3
        header = {r[0]: r[1] for r in wb["Event header"].iter_rows(min_row=2, values_only=True)}
        assert header["image-set-name"] == "ifcb_sn225_t1_test" and header["image-set-min-latitude-degrees"] == 48.97
        set_uuid = header["image-set-uuid"]

        assert make_ifdo.plan(root) == ([], [A, B])  # up to date: not hashed again
        os.utime(os.path.join(day, B + ".hdr"), (2e9, 2e9))  # a raw file changed after its json
        assert make_ifdo.plan(root)[0] == [B]
        subprocess.run(run, check=True, capture_output=True)
        assert json.load(open(make_ifdo.ref_path(root, A)))["set_uuid"] == ref["set_uuid"]
        header = {r[0]: r[1] for r in openpyxl.load_workbook(make_ifdo.xlsx_path(root))["Event header"]
                  .iter_rows(min_row=2, values_only=True)}
        assert header["image-set-uuid"] == set_uuid  # UUIDs kept when made again
        assert make_ifdo.xlsx_path(root).startswith(os.path.join(root, "07_ifdo"))


def test_older_project_keeps_07_bodc():
    """A project made before 2026-12-17 keeps its 07_bodc/ and bodc_header.json: read, never moved."""
    with tempfile.TemporaryDirectory() as tmp:
        root = os.path.join(tmp, "ifcb_sn225_t1_old")
        old = os.path.join(root, project.OLD_BODC)
        os.makedirs(old)
        with open(os.path.join(old, make_ifdo.OLD_HEADER_JSON), "w", encoding="utf-8") as f:
            json.dump({"image-set-uuid": "kept"}, f)
        open(make_ifdo.xlsx_path(root, "bodc_"), "wb").close()
        assert project.ifdo_dir(root) == "07_bodc" and make_ifdo.read_header(root)["image-set-uuid"] == "kept"
        project.create_missing_dirs(root)
        assert not os.path.isdir(os.path.join(root, project.BODC))  # no empty 07_ifdo/ next to 07_bodc/
        assert "07_bodc" in project.standard_dirs(root)
        make_ifdo.write_xlsx(root, make_ifdo.read_header(root), [])
        # the spreadsheet under its new name replaces bodc_ifdo_metadata_*.xlsx, in the same folder
        assert sorted(os.listdir(old)) == sorted([os.path.basename(make_ifdo.xlsx_path(root)), make_ifdo.OLD_HEADER_JSON])


if __name__ == "__main__":
    test_make_ifdo()
    test_older_project_keeps_07_bodc()
    print("ok")
