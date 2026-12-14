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
print("ok")
