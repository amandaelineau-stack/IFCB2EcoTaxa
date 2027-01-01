"""python test_upload_ecotaxa.py: what is imported, and the import request sent to EcoTaxa (no network)."""
import os as _os, sys as _sys
_REPO = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
_sys.path[:0] = [_os.path.join(_REPO, "ifcb2ecotaxa"), _os.path.join(_REPO, "scripts")]  # run from anywhere

import ecotaxa_api
import upload_ecotaxa

zips = {"D20250601T000000_IFCB225": "a.zip", "D20250601T010000_IFCB225": "b.zip"}
assert upload_ecotaxa.plan(zips, {"d20250601t000000_ifcb225": 7}) == (["b.zip"], [], ["a.zip"])
assert upload_ecotaxa.plan(zips, {"D20250601T000000_IFCB225": 7}, update=True) == (["b.zip"], [("a.zip", 7)], [])
assert ecotaxa_api.split_title("ifcb_sn225_jc278_PAP2025_3/4")[0] == ecotaxa_api.split_title("ifcb_sn225_jc278_PAP2025_1/4")[0]
assert ecotaxa_api.import_request("/x.zip") == {"source_path": "/x.zip", "taxo_mappings": {}, "skip_loaded_files": True,
                                                 "skip_existing_objects": True, "update_mode": ""}
r = ecotaxa_api.import_request("/x.zip", update=True)
assert r["update_mode"] == "Yes" and r["skip_existing_objects"] and not r["skip_loaded_files"]
parts = [{"projid": 11, "title": "X 1/2", "bins": ["D20250601T000000_IFCB225"]},
         {"projid": 12, "title": "X 2/2", "bins": ["D20250603T000000_IFCB225"]}]
assert upload_ecotaxa.part_of("D20250601T000000_IFCB225", parts) == 11
assert upload_ecotaxa.part_of("D20250602T000000_IFCB225", parts) == 12  # added later: the part of its time
assert upload_ecotaxa.part_of("D20250609T000000_IFCB225", parts) == 12  # after the last part
o = {f"D2025060{d}T000000_IFCB225": 300_000 for d in range(1, 8)}
split = ecotaxa_api.split_bins(o)
assert len(split) == 3 and sum(map(len, split)) == 7 and all(sum(o[b] for b in p) <= 1_000_000 for p in split)
assert [b for p in split for b in p] == sorted(o)  # in time order, no bin cut or lost
assert ecotaxa_api.split_bins({"a": 2_000_000, "b": 1}) == [["a"], ["b"]]  # one bin above the limit stays whole
assert [ecotaxa_api.split_title(t) for t in ecotaxa_api.part_titles("IFCB PAP2025", 2)] == [("IFCB PAP2025", 1), ("IFCB PAP2025", 2)]
src = {"managers": [{"id": 1, "name": "A", "email": "a@x", "organisation": "NOC"}],
       "annotators": [{"id": 2, "name": "B", "email": "b@x", "organisation": None}], "contact": {"id": 1, "name": "A"},
       "initclassiflist": "45072,78418", "classiffieldlist": "area=area", "cnn_network_id": "ifcb",
       "cnn_image_position": 1, "classifsettings": "baseproject=18456"}
body = ecotaxa_api.members_request(src, {"id": 9, "name": "Me", "email": "m@x", "organisation": "NOC"})
assert [m["id"] for m in body["managers"]] == [1, 9] and body["contact"]["id"] == 1 and body["viewers"] == []
assert body["initclassiflist"] == "45072,78418" and body["classiffieldlist"] == "area=area"
assert body["cnn_network_id"] == "ifcb" and body["cnn_image_position"] == 1
assert "classifsettings" not in body  # Amanda: never the prediction settings of the old project
assert body["annotators"][0]["organisation"] == ""  # EcoTaxa wants a text
assert [m["id"] for m in ecotaxa_api.members_request(src, {"id": 1})["managers"]] == [1]
# annotation propagation: plan and the table sent
o = lambda cid, st, w=10, who=7: {"file_name": "1/2.png", "width": w, "height": 5, "category_id": cid, "category": f"t{cid}",
                                  "status": st, "who": who, "when": "2026-04-20T14:36:11.923062"}
src = {"a": o(1, "V"), "b": o(2, "V"), "c": o(3, "D"), "d": o(4, "V"), "e": o(5, "V"), "f": o(6, "V")}
tgt = {"a": o(9, "P"), "b": o(2, "V"), "c": o(8, "V"), "d": o(4, "V", w=99), "e": o(None, None)}
act = {r["object_id"]: r["action"] for r in ecotaxa_api.propagation_plan(src, tgt)}
assert act == {"a": "copied", "b": "already the same", "c": "kept", "d": "image differs", "e": "copied",
               "f": "not in the target"}, act
plan = ecotaxa_api.propagation_plan(src, tgt, overwrite=True)
assert {r["object_id"]: r["action"] for r in plan}["c"] == "overwritten"
rows = ecotaxa_api.annotation_rows(plan, src, {7: {"name": "Sophie Clayton", "email": "s@x"}})
assert rows[0] == ["object_id", *ecotaxa_api.ANNOTATION_COLUMNS] and len(rows) == 2 + 3  # a, c, e
assert rows[2] == ["a", "validated", "Sophie Clayton", "s@x", "20260420", "143611", "t1", "1"], rows[2]
assert [r[1] for r in rows[2:]] == ["validated", "dubious", "validated"]
assert ecotaxa_api.import_request("x", update="Cla")["update_mode"] == "Cla"
print("ok")

# The running marker of the propagation (hourglass of the menu): written during the work, removed after, even on error
import os
import tempfile
import propagate_annotations
_d = tempfile.mkdtemp()
propagate_annotations.RECORD_DIR, propagate_annotations.RUNNING = _d, os.path.join(_d, "running.json")
try:
    with propagate_annotations.busy("test"):
        assert propagate_annotations.running()["pid"] == os.getpid()
        raise ValueError
except ValueError:
    pass
assert propagate_annotations.running() is None
print("ok (running marker)")

# A corrupt zip (one byte changed in a file) is refused before anything is sent, with a clear message
import zipfile
_z = os.path.join(_d, "pap2025_D20250604T175038_IFCB225.zip")
with zipfile.ZipFile(_z, "w", zipfile.ZIP_STORED) as z:
    z.writestr("ecotaxa_x.tsv", "object_id\n[t]\n" + "a" * 1000)
raw = bytearray(open(_z, "rb").read())
raw[raw.index(b"aaaa") + 10] = ord("b")
open(_z, "wb").write(raw)
try:
    ecotaxa_api.upload_file("no token needed", _z)
    raise AssertionError("a corrupt zip was sent")
except ecotaxa_api.CorruptZip as e:
    assert "corrupt zip" in str(e)
print("ok (corrupt zip)")

# Copy over several targets: one import per target, each with its own objects; the plan saved and read again
_src = {"a": {"file_name": "1.png", "width": 2, "height": 2, "category_id": 1, "category": "t1", "status": "V", "who": 7,
              "when": "2026-04-20T14:36:11"},
        "b": {"file_name": "2.png", "width": 2, "height": 2, "category_id": 2, "category": "t2", "status": "D", "who": 7,
              "when": "2026-04-21T10:00:00"}}
_tgt = {"a": {"file_name": "x", "width": 2, "height": 2, "category_id": None, "category": None, "status": None,
              "who": None, "when": None, "projid": 11},
        "b": {"file_name": "y", "width": 2, "height": 2, "category_id": None, "category": None, "status": None,
              "who": None, "when": None, "projid": 12}}
_plan = ecotaxa_api.propagation_plan(_src, _tgt)
assert {r["object_id"]: r["target_project"] for r in _plan} == {"a": 11, "b": 12}
_run = os.path.join(_d, "run")
os.makedirs(_run)
propagate_annotations.write_plan(_run, _plan, _src)
_plan2, _src2 = propagate_annotations.read_plan(_run)
assert [r["target_project"] for r in _plan2] == [11, 12] and set(_src2) == {"a", "b"}
_sent = []
_saved = ecotaxa_api.users_of, ecotaxa_api.upload_file, ecotaxa_api.start_import, ecotaxa_api.job
ecotaxa_api.users_of = lambda token, ids: {7: {"name": "A B", "email": "a@b"}}
ecotaxa_api.upload_file = lambda token, path: path
ecotaxa_api.start_import = lambda token, t, path, update: _sent.append((t, update)) or len(_sent)
ecotaxa_api.job = lambda token, j: {"state": "F", "progress_pct": 100}
try:
    out = propagate_annotations.send("t", _plan2, _src2, _run)
finally:
    ecotaxa_api.users_of, ecotaxa_api.upload_file, ecotaxa_api.start_import, ecotaxa_api.job = _saved
assert _sent == [(11, "Cla"), (12, "Cla")] and {t: v[0] for t, v in out.items()} == {11: 1, 12: 1}, (_sent, out)
assert open(os.path.join(_run, "ecotaxa_annotations_12.tsv"), encoding="utf-8").read().splitlines()[2].startswith("b\tdubious")
print("ok (several targets)")

# Annotation backup: one row per validated/dubious object, with its taxonomic hierarchy
import backup_annotations
_saved = ecotaxa_api.objects, ecotaxa_api.users_of, ecotaxa_api.taxa
_obj = {"V": {"b": {"status": "V", "who": 7, "when": "2026-04-20T14:36:11", "category": "Copepoda", "category_id": 5}},
        "D": {"a": {"status": "D", "who": None, "when": None, "category": "detritus", "category_id": 9}}}
ecotaxa_api.objects = lambda token, p, flt, progress=None: _obj[flt]
ecotaxa_api.users_of = lambda token, ids: {7: {"name": "A B", "email": "a@b"}}
ecotaxa_api.taxa = lambda token, ids: {5: {"lineage": "Copepoda<Crustacea"}}
try:
    _rows = backup_annotations.table("t", 1)
finally:
    ecotaxa_api.objects, ecotaxa_api.users_of, ecotaxa_api.taxa = _saved
assert _rows[0] == backup_annotations.COLUMNS and [r[0] for r in _rows[2:]] == ["a", "b"]
assert _rows[3][1:6] == ["validated", "A B", "a@b", "20260420", "143611"] and _rows[3][-1] == "Copepoda<Crustacea"
assert _rows[2][1] == "dubious" and _rows[2][-1] == ""
assert backup_annotations.when_text({"frequency": "monthly", "day": 15, "at": "18:30"}) == "every month, day 15, at 18:30"
print("ok (annotation backup)")

# objects(): a status filter EcoTaxa times out on (504) is done on this side, from every object
import urllib.error
_saved = ecotaxa_api._call
def _fake_call(route, token, body=None, **kw):
    if body:
        raise urllib.error.HTTPError(route, 504, "Gateway Time-out", {}, None)
    rows = [["a", "a.png", 1, 1, 5, "X", "V", 7, None], ["b", "b.png", 1, 1, 5, "X", "P", None, None]]
    return {"details": rows, "object_ids": [1, 2], "total_ids": 2}
ecotaxa_api._call = _fake_call
try:
    assert list(ecotaxa_api.objects("t", 1, "V")) == ["a"]
finally:
    ecotaxa_api._call = _saved
print("ok (status filter timed out)")
