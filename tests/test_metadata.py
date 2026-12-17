import os as _os, sys as _sys
_REPO = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
_sys.path[:0] = [_os.path.join(_REPO, "ifcb2ecotaxa"), _os.path.join(_REPO, "scripts")]  # run from anywhere
import datetime
import os
import shutil
import tempfile

import metadata

B1, B2, B3 = "D20250610T081500_IFCB225", "D20250610T093000_IFCB225", "D20250611T120000_IFCB225"


def test_build():
    rows = [  # as read from an Excel sheet: dates, times and 21.0 for an integer
        {"File": B1 + ".roi", "Latitude": 48.97, "Depth min (m)": 30.0, "Niskin date": datetime.datetime(2025, 6, 10),
         "Niskin time": datetime.time(7, 5), "Niskin": 21.0, "Salinity": "35.4"},
        {"File": B2, "Latitude": 48.98, "Depth min (m)": None, "Niskin date": None, "Niskin time": None, "Niskin": None,
         "Salinity": "n/a"},
        {"File": "D20990101T000000_IFCB225", "Latitude": 1.0},
    ]
    cols = list(rows[0])
    assert metadata.guess_bin_column(cols, rows) == "File"
    fields = {f["field"]: f for f in metadata.load_fields()}
    assert metadata.guess_source(fields["lat"], cols) == "Latitude"
    assert metadata.guess_source(fields["depth_min"], cols) == "Depth min (m)"
    assert metadata.guess_source(fields["salinity"], cols) == "Salinity"
    assert metadata.guess_source(fields["niskin_id"], cols) == "Niskin"
    assert metadata.guess_source(fields["depth_max"], ["Depth (m)", "Temp"]) == "Depth (m)"
    assert metadata.guess_source(fields["chla"], cols) is None
    assert metadata.guess_source(fields["niskin_date"], ["niskin_id", "date", "niskin_salinity_pss"]) is None

    mapping = {"lat": {"source": "Latitude", "default": ""}, "depth_min": {"source": "Depth min (m)", "default": "5"},
               "niskin_date": {"source": "Niskin date", "default": ""}, "niskin_time": {"source": "Niskin time", "default": ""},
               "niskin_id": {"source": "Niskin", "default": ""}, "salinity": {"source": "Salinity", "default": ""}}
    columns, out, problems = metadata.build(rows, "File", mapping, [B1, B2, B3], "discrete")
    assert columns["sample_depth_min_m"] == columns["object_depth_min"] == "f"
    assert columns["sample_date"] == columns["sample_time"] == columns["sample_niskin_time"] == "t"
    r1, r2, r3 = out
    assert (r1["sample_date"], r1["sample_time"]) == ("2025-06-10", "08:15:00")  # from the bin name
    assert (r1["sample_niskin_date"], r1["sample_niskin_time"]) == ("2025-06-10", "07:05:00")
    assert r1["sample_depth_min_m"] == r1["object_depth_min"] == "30"
    assert r1["sample_lat"] == r1["object_lat"] != ""  # EcoTaxa requires sample_lat/lon too
    assert r2["sample_depth_min_m"] == "5"  # empty cell: the constant
    assert r3["object_depth_min"] == "5" and r3["object_lat"] == ""  # bin not in the spreadsheet
    assert r1["sample_niskin_id"] == "21"
    assert r2["sample_salinity_pss"] == ""
    assert (r1["sample_metadata_flag"], r1["sample_metadata_missing"]) == (1, "ok")
    # discrete mode: no net value, so Niskin samples; B2 has no Niskin value: missing (one mode per project)
    assert (r1["sample_sampling_type"], r2["sample_sampling_type"], r3["sample_sampling_type"]) == ("niskin", "niskin", "")
    assert (r2["sample_metadata_flag"], r2["sample_metadata_missing"]) == (9, "niskin_date; niskin_time; salinity; niskin_id")
    assert columns["sample_sampling_type"] == "t"
    # a net sample: its Niskin fields do not apply
    net_rows = [{"File": B1, "Latitude": 48.97, "Net": "WP2", "Mesh": "200", "Niskin": None}]
    net_map = {"lat": {"source": "Latitude", "default": ""}, "net_name": {"source": "Net", "default": ""},
               "net_mesh": {"source": "Mesh", "default": ""}, "niskin_id": {"source": "Niskin", "default": ""}}
    _, (n1,), _ = metadata.build(net_rows, "File", net_map, [B1], "discrete")
    assert (n1["sample_sampling_type"], n1["sample_net_name"], n1["sample_net_mesh_um"]) == ("net", "WP2", "200")
    assert n1["sample_niskin_id"] == metadata.NOT_APPLICABLE and n1["sample_metadata_missing"] == "ok", n1
    # continuous mode (the default): every field of discrete samples written, not applicable, not missing, even if
    # the spreadsheet has such a column; concentration factor 1
    c_columns, (c1, c2, c3), _ = metadata.build(rows, "File", mapping, [B1, B2, B3])
    assert c1["sample_sampling_type"] == c3["sample_sampling_type"] == "continuous"
    assert c1["sample_niskin_id"] == c1["sample_station"] == c1["sample_net_name"] == metadata.NOT_APPLICABLE
    assert c1["sample_concentration_factor"] == "1" and c1["sample_net_mesh_um"] == "" and c1["sample_metadata_missing"] == "ok"
    assert c2["sample_metadata_missing"] == "salinity" and c_columns["sample_niskin_salinity_pss"] == "f"
    # the concentration factor must be initial / final volume
    conc = [{"File": B1, "Latitude": 48.97, "CF": "25", "Vi": "250", "Vf": "10"},
            {"File": B2, "Latitude": 48.97, "CF": "20", "Vi": "250", "Vf": "10"}]
    conc_map = {"lat": {"source": "Latitude", "default": ""}, "concentration_factor": {"source": "CF", "default": "1"},
                "initial_volume": {"source": "Vi", "default": ""}, "final_volume": {"source": "Vf", "default": ""}}
    _, (k1, k2), conc_problems = metadata.build(conc, "File", conc_map, [B1, B2], "discrete")
    assert [p["bin"] for p in conc_problems if p["check"] == "Concentration factor"] == [B2], conc_problems
    assert (k1["sample_metadata_flag"], k2["sample_metadata_flag"]) == (1, 3)  # 3: doubtful value
    # volumes: not applicable when the factor is 1, required when it is above 1
    vol = [{"File": B1, "Latitude": 48.97, "CF": "1", "Vi": "250", "Vf": "250"},
           {"File": B2, "Latitude": 48.97, "CF": "25", "Vi": "", "Vf": ""}]
    _, (v1, v2), vol_problems = metadata.build(vol, "File", conc_map, [B1, B2], "discrete")
    assert v1["sample_initial_volume_ml"] == v1["sample_final_volume_ml"] == "" and v1["sample_metadata_flag"] == 1
    assert v2["sample_metadata_flag"] == 9 and "initial_volume" in v2["sample_metadata_missing"], v2
    assert [p["bin"] for p in vol_problems if p["check"] == "Volumes of a concentrated sample"] == [B2], vol_problems
    _, (w1,), _ = metadata.build(vol[:1], "File", {"lat": conc_map["lat"], "concentration_factor": conc_map["concentration_factor"]},
                                 [B1], "discrete")  # factor 1 and no volume column: nothing missing
    assert w1["sample_metadata_missing"] == "ok", w1
    assert {"sample_initial_volume_ml", "sample_final_volume_ml"} <= metadata.not_applicable_columns(v1, "discrete")
    assert not metadata.not_applicable_columns(v2, "discrete") & {"sample_initial_volume_ml", "sample_final_volume_ml"}
    # every number column of the list has its unit in its name, except the fixed EcoTaxa columns and unitless numbers
    for f in metadata.load_fields():
        if f["type"] == "f" and f["unit"]:
            for c in f["ecotaxa_columns"].split(";"):
                assert c in ("object_lat", "sample_lat", "object_lon", "sample_lon", "object_depth_min", "object_depth_max") \
                    or c.endswith(("_m", "_pss", "_degrees", "_mg_m3", "_v", "_ml", "_umol_kg", "_ntu", "_pct", "_um")), c
    assert [f["field"] for f in metadata.fields_for("continuous") if f["field"].startswith(("niskin", "net", "ctd"))] == []
    assert metadata.saved_mode({"mapping": mapping}) == "discrete" and metadata.saved_mode({}) == "continuous"
    assert metadata.saved_mode({"mode": "continuous", "mapping": mapping}) == "continuous"
    assert metadata.guess_source(fields["niskin_salinity"], cols) is None  # not the Niskin column
    assert metadata.discrete_columns(["Niskin date", "Niskin", "Salinity"], rows, "continuous") == (["Salinity"], ["Niskin date", "Niskin"])
    assert metadata.discrete_columns(["Niskin"], rows, "discrete") == (["Niskin"], [])
    assert r3["sample_metadata_flag"] == 9 and r3["sample_metadata_missing"].startswith("not in the spreadsheet; lat")
    assert columns["sample_metadata_flag"] == "f"
    checks = {p["check"] for p in problems}
    assert any("n/a" in p["detail"] for p in problems)
    assert "Bin without metadata" in checks and "Bin not in 01_raw/" in checks
    assert "sample_niskin_date:t:sample_niskin_date" in metadata.bindcol_args(columns)


def test_add_field():
    tmp = tempfile.mkdtemp()
    path = os.path.join(tmp, "fields.csv")
    shutil.copy(metadata.FIELDS_CSV, path)
    n = len(metadata.load_fields(path))
    fields = metadata.add_field("Nitrate", "sample_nitrate_umol_kg", "f", "umol kg-1", path=path)
    assert len(fields) == n + 1 and metadata.load_fields(path)[-1]["field"] == "nitrate"
    for bad in (("nitrate", "sample_nitrate2", "f"), ("no3", "Nitrate", "f"), ("no3", "sample_no3", "x"),
                ("no3", "object_lat", "f")):
        try:
            metadata.add_field(*bad, path=path)
            assert False, bad
        except ValueError:
            pass
    fields = metadata.remove_field("nitrate", path=path)  # added by mistake
    assert len(fields) == n and not any(f["field"] == "nitrate" for f in metadata.load_fields(path))
    edited = metadata.load_fields(path)
    edited[0]["unit"] = "degrees N"  # corrected in the list
    assert metadata.save_fields(edited, path)[0]["unit"] == "degrees N"
    for bad in ([f for f in edited if f["field"] != "lat"],  # latitude is needed by the app
                edited + [dict(edited[-1])],  # a field twice
                [dict(f, min="low") if i == 0 else f for i, f in enumerate(edited)]):  # min not a number
        before = open(path, encoding="utf-8").read()
        try:
            metadata.save_fields(bad, path)
            assert False, "must refuse"
        except ValueError:
            assert open(path, encoding="utf-8").read() == before  # nothing written
    shutil.rmtree(tmp)


def test_checks():
    """Typo in a bin name, out of range, position jump, Niskin after analysis."""
    bins = [B1, B2, B3]
    rows = [{"bin": "D20250610T081200_IFCB225", "lat": "48.9", "lon": "-16.5", "sal": "35.4", "nd": "", "nt": ""},  # B1 typed 3 min early
            {"bin": B2, "lat": "48.9", "lon": "-16.5", "sal": "350", "nd": "20250610", "nt": "101500"},  # sal x10, Niskin after
            {"bin": B3, "lat": "84.9", "lon": "-16.5", "sal": "35.4", "nd": "2025-06-11", "nt": "06:00"}]  # lat typo: jump
    mapping = {"lat": {"source": "lat"}, "lon": {"source": "lon"}, "salinity": {"source": "sal"},
               "niskin_date": {"source": "nd"}, "niskin_time": {"source": "nt"}}
    columns, out, problems = metadata.build(rows, "bin", mapping, bins, "discrete")
    by_check = {p["check"]: p for p in problems}
    assert "probably " + B1 in by_check["Bin name typo?"]["detail"] and "3 min" in by_check["Bin name typo?"]["detail"]
    assert "Bin without metadata" not in by_check  # B1 is explained by the typo, not reported twice
    assert by_check["Out of range"]["bin"] == B2
    assert by_check["Niskin after analysis"]["bin"] == B2
    assert by_check["Position jump"]["bin"] == B3
    assert "Repeated coordinate" not in by_check  # discrete mode: samples at the same station
    rows = {r["bin"]: r for r in out}
    assert "Out of range: salinity" in rows[B2]["sample_metadata_flag_causes"], rows[B2]
    assert rows[B3]["sample_metadata_flag"] == 3 and rows[B3]["sample_metadata_flag_causes"] == "Position jump", rows[B3]
    assert "sample_metadata_flag_causes" in columns
    moving = [{"bin": b, "object_lat": la, "object_lon": lo} for b, la, lo in
              [(B1, "48.80", "-16.10"), (B2, "49.00", "-16.10"), (B3, "51.50", "-16.12")]]  # underway, lon copied
    found = []
    metadata.check_track(moving, lambda check, b, detail: found.append((check, b)))
    assert found == [("Repeated coordinate", B2)], found
    for lats, lons in ((["49.0"] * 3, ["-16.5"] * 3),  # mooring: the same position for every bin
                       (["49.0", "49.0", "49.001"], ["-16.5", "-16.501", "-16.501"])):  # mooring swinging: < 5 knots
        found = []
        metadata.check_track([{"bin": b, "object_lat": la, "object_lon": lo} for b, la, lo in zip((B1, B2, B3), lats, lons)],
                             lambda check, b, detail: found.append(check))
        assert found == [], found
    assert metadata.parse_datetime("20250610", "070500") == datetime.datetime(2025, 6, 10, 7, 5)
    assert metadata.parse_datetime("", "07:05") is None
    tmp = tempfile.mkdtemp()
    path = metadata.write_report(tmp, problems, len(out), "test.xlsx")
    text = open(path, encoding="utf-8").read()
    assert "Bin name typo?" in text and "4 points to check" in text, text
    shutil.rmtree(tmp)


def test_new_columns():
    rows = [{"bin": "D20250810T164958_IFCB225", "Latitude": "48.9", "Nitrate [umol/kg]": "250.5", "Ship note": "calm", "Empty": ""},
            {"bin": "D20250810T170000_IFCB225", "Latitude": "49.0", "Nitrate [umol/kg]": "", "Ship note": "", "Empty": ""}]
    columns = list(rows[0])
    new = metadata.new_columns(columns, rows, "bin", {"Latitude"})
    assert new == ["Nitrate [umol/kg]", "Ship note"], new  # Latitude used, Empty has no value
    assert metadata.propose_field("Nitrate [umol/kg]", rows) == {"field": "nitrate", "ecotaxa_column": "sample_nitrate",
                                                                "type": "f", "unit": "umol/kg", "existing": False}
    assert metadata.propose_field("Ship note", rows)["type"] == "t"
    for column, field in (("sal_corrected", "salinity"), ("Temp_CTD", "temperature"), ("lat_corrected", "lat"),
                          ("chla_corrected", "chla"), ("depth_max_corrected", "depth_max"), ("niskin_id", "niskin_id"),
                          ("ctd_id (corrected)", "ctd_id"), ("conc_factor", "concentration_factor"),
                          ("initial_vol_mL", "initial_volume"), ("final_vol_mL", "final_volume"), ("station", "station"),
                          ("oxygen_umol_kg", "oxygen"), ("turbidity_NTU", "turbidity"), ("salinity_pss", "salinity"),
                          ("transmittance_percent", "transmittance"), ("niskin_salinity_pss", "niskin_salinity"),
                          ("temp_final", "temperature")):  # the AR7E spreadsheet (Emilie Houliez)
        p = metadata.propose_field(column, [{column: "1"}])  # a field of the list before a new name
        assert p["existing"] and p["field"] == field, (column, p)
    assert metadata.propose_field("nitrate_corrected", [{"nitrate_corrected": "1"}])["ecotaxa_column"] == "sample_nitrate"
    two = [{"latitude": "48.9", "lat_corrected": "48.95", "nitrate": "250"}]  # two latitudes: warn, one goes to EcoTaxa
    assert metadata.competing_columns(["lat_corrected", "nitrate"], two, metadata.load_fields(),
                                      {"lat": "latitude"}) == {"lat": ["latitude", "lat_corrected"]}
    assert metadata.propose_field("metadata flag", [{"metadata flag": "x"}])["ecotaxa_column"] == "sample_metadata_flag_sheet"  # taken


def test_continuous_figures():
    """Continuous project: the fields of discrete samples (concentration factor 1 everywhere) are not plotted."""
    import qc
    b = "D20250601T000000_IFCB225"
    stats = {b: {"rois_per_ml": 1.0}}
    rows = [{"bin": b, "sample_concentration_factor": "1", "sample_salinity_pss": "35"}]
    plotted = lambda discrete: [c for c, *_ in qc.frame(stats, rows, [], discrete)[1]]
    assert "sample_concentration_factor" in plotted(True)
    assert "sample_concentration_factor" not in plotted(False) and "sample_salinity_pss" in plotted(False)


def test_clip_lines():
    """A coastline leaving the frame and coming back is cut in two pieces, not joined by a straight segment."""
    import pandas as pd

    import qc
    line = pd.DataFrame({"lon": [0, 1, 5, 6, 2, 3], "lat": [0] * 6, "order": range(6), "ring": [7] * 6})
    kept = qc.clip_lines(line, "ring", (-1, 4, -1, 1), 100)
    assert list(kept["lon"]) == [0, 1, 2, 3] and kept["piece"].nunique() == 2, kept
    assert len(qc.clip_lines(line, "ring", (10, 11, 10, 11), 100)) == 0
    assert len(qc.coastline()) > 10000  # the 1:50m outline is read


def test_spreadsheet_versions():
    import time
    top = tempfile.mkdtemp()
    tmp = os.path.join(top, metadata.project.METADATA)  # write() finds the current table through the project folder
    os.makedirs(tmp)
    arch = os.path.join(tmp, metadata.ARCHIVE_DIR)
    sheet = os.path.join(tmp, "cruise.csv")
    with open(sheet, "w") as f:
        f.write("a\n")
    names = lambda d, start: sorted(f for f in os.listdir(d) if f.startswith(start))
    # first save: the spreadsheet MOVES to archives/ as the original; the root keeps only the table and its .json
    used = metadata.write(tmp, {"bin": "t"}, [{"bin": "D1"}], {}, sheet, "bin")
    assert os.path.dirname(used) == arch and names(arch, "") == [os.path.basename(used)], os.listdir(arch)
    assert "_original_" in used and not os.path.exists(sheet)
    first = metadata.project.metadata_csv(top)
    assert sorted(os.listdir(tmp)) == sorted([metadata.ARCHIVE_DIR, os.path.basename(first), metadata.OUTPUT_JSON])
    # the table corrected and read again as the spreadsheet: a new table, the old one and its .json go to archives/
    time.sleep(1.1)  # another date-time for the second table
    used = metadata.write(tmp, {"bin": "t"}, [{"bin": "D2"}], {}, first, "bin")
    second = metadata.project.metadata_csv(top)
    assert second != first and used == os.path.join(arch, os.path.basename(first)), used
    stem = os.path.basename(first)[:-4]
    assert names(arch, "metadata_for_ecotaxa") == [stem + ".csv", stem + ".json"], os.listdir(arch)
    metadata.write(tmp, {"bin": "t"}, [{"bin": "D2"}], {"x": 1}, second, "bin")  # a Save that changes nothing
    assert metadata.project.metadata_csv(top) == second and len(os.listdir(arch)) == 3
    other = os.path.join(tmp, "other.csv")  # another spreadsheet read later: archived, never a second original
    with open(other, "w") as f:
        f.write("o\n")
    time.sleep(1.1)
    used = metadata.write(tmp, {"bin": "t"}, [{"bin": "D3"}], {}, other, "bin")
    assert os.path.basename(used).startswith("other_2") and len([f for f in os.listdir(arch) if "_original" in f]) == 1
    old = os.path.join(tmp, "old_original.csv")  # a project of before 2026-12-14: its _original at the root goes to archives/
    with open(old, "w") as f:
        f.write("x\n")
    metadata.keep_spreadsheet(tmp, metadata.project.metadata_csv(top), "20261214-100000")
    assert not os.path.exists(old) and os.path.exists(os.path.join(arch, "old_original.csv"))
    shutil.rmtree(top)

if __name__ == "__main__":
    test_build()
    test_checks()
    test_add_field()
    test_new_columns()
    test_clip_lines()
    test_continuous_figures()
    test_spreadsheet_versions()
    print("ok")
