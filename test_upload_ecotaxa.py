"""python test_upload_ecotaxa.py: what is imported, and the import request sent to EcoTaxa (no network)."""
import ecotaxa_api
import upload_ecotaxa

zips = {"D20250601T000000_IFCB225": "a.zip", "D20250601T010000_IFCB225": "b.zip"}
assert upload_ecotaxa.plan(zips, {"d20250601t000000_ifcb225": 7}) == (["b.zip"], [], ["a.zip"])
assert upload_ecotaxa.plan(zips, {"D20250601T000000_IFCB225": 7}, update=True) == (["b.zip"], [("a.zip", 7)], [])
assert ecotaxa_api.split_title("ifcb_sn225_jc278_PAP2025_3/4")[0] == ecotaxa_api.split_title("ifcb_sn225_jc278_PAP2025_1/4")[0]
assert ecotaxa_api.import_request("/x.zip") == {"source_path": "/x.zip", "taxo_mappings": {}, "skip_loaded_files": True,
                                                 "skip_existing_objects": True, "update_mode": ""}
r = ecotaxa_api.import_request("/x.zip", update=True)
assert r["update_mode"] == "Yes" and not r["skip_existing_objects"] and not r["skip_loaded_files"]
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
       "initclassiflist": "45072,78418", "classiffieldlist": "area=area"}
body = ecotaxa_api.members_request(src, {"id": 9, "name": "Me", "email": "m@x", "organisation": "NOC"})
assert [m["id"] for m in body["managers"]] == [1, 9] and body["contact"]["id"] == 1 and body["viewers"] == []
assert body["initclassiflist"] == "45072,78418" and body["classiffieldlist"] == "area=area"
assert body["annotators"][0]["organisation"] == ""  # EcoTaxa wants a text
assert [m["id"] for m in ecotaxa_api.members_request(src, {"id": 1})["managers"]] == [1]
print("ok")
