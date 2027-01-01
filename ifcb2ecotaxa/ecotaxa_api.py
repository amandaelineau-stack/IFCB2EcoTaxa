"""EcoTaxa API (https://ecotaxa.obs-vlfr.fr/api/docs): statistics of projects (EcoTaxa statistics page) and the
import of the zips of step 5 (upload_ecotaxa.py). No UI code here. Only create_project / upload_file / start_import
write to EcoTaxa.

Each person logs in with their own EcoTaxa account: the password is only sent to EcoTaxa to get a token, never
saved. The token is kept on this computer in the file the R client ecotaxarapi uses (Documents/.R/ecotaxa/token),
so R and the app share it. EcoTaxa shows each account only the projects it has access to.
"""
import json
import os
import re
import urllib.error
import urllib.parse
import urllib.request

API = "https://ecotaxa.obs-vlfr.fr/api"
# Where ecotaxarapi::save_api_token() writes it: "~/.R/ecotaxa/token", and R's ~ is Documents on Windows
TOKEN_FILE = os.path.join(os.path.expanduser("~"), "Documents" if os.name == "nt" else "", ".R", "ecotaxa", "token")
STATUS = {"nb_validated": "Validated", "nb_dubious": "Dubious", "nb_predicted": "Predicted",
          "nb_unclassified": "Not classified"}


# A project split in parts in EcoTaxa: "… 1/4", "… (2 of 4)", "… part 3", "… 1 sur 4", "… _p2", at the end of the title
PART_RE = re.compile(r"[\s_\-–(\[]*(?:(?:part|partie|p)\s*\.?\s*(\d+)(?:\s*(?:/|of|sur|on)\s*\d+)?|(\d+)\s*(?:/|of|sur|on)\s*\d+)[)\]]?\s*$",
                     re.IGNORECASE)


def split_title(title):
    """(title without its part number, part number or None): "IFCB PAP2025 2/4" -> ("IFCB PAP2025", 2)."""
    m = PART_RE.search(title)
    if not m or not title[:m.start()].strip():
        return title, None
    return title[:m.start()].strip(" _-–"), int(m.group(1) or m.group(2))


# Objects per EcoTaxa project: above about a million, prediction and annotation get very slow on the EcoTaxa server
# of 2026 (Amanda's rule for split projects); editable in step 5
MAX_OBJECTS = 1_000_000


def split_bins(objects, max_objects=MAX_OBJECTS):
    """The bins of {bin: objects} in time order, cut into as few consecutive parts as possible, each of at most
    max_objects objects (unless one bin alone has more) and of about the same size. A bin is never cut: one bin is one
    EcoTaxa sample. Returns [[bin, ...], ...]."""
    import math
    bins = sorted(objects)
    total = sum(objects.values())
    n = max(1, math.ceil(total / max_objects))
    while True:
        parts, size, target = [[]], 0, total / n
        for b in bins:
            if parts[-1] and len(parts) < n and size + objects[b] / 2 > target * len(parts):
                parts.append([])
            parts[-1].append(b)
            size += objects[b]
        if n >= len(bins) or all(sum(objects[b] for b in p) <= max_objects or len(p) == 1 for p in parts):
            return parts
        n += 1


def part_titles(base, n):
    """Titles of the parts of a split project, read back by split_title: "IFCB PAP2025 1/3" ... (no number if n is 1)."""
    return [base] if n == 1 else [f"{base} {i}/{n}" for i in range(1, n + 1)]


class NotLoggedIn(Exception):
    """No token, or EcoTaxa refused it (expired): log in again."""


class CorruptZip(Exception):
    """A zip that cannot be read whole (written by two runs at once, or cut by a lost connection): not sent."""


def read_token():
    try:
        with open(TOKEN_FILE, encoding="utf-8") as f:
            return f.read().strip().strip('"') or None
    except OSError:
        return None


def _call(route, token=None, body=None, method=None, **params):
    query = urllib.parse.urlencode({k: v for k, v in params.items() if v is not None})
    req = urllib.request.Request(f"{API}/{route}" + (f"?{query}" if query else ""), method=method,
                                 data=json.dumps(body).encode() if body is not None else None,
                                 headers={"Content-Type": "application/json",
                                          **({"Authorization": f"Bearer {token}"} if token else {})})
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        if e.code in (401, 403) and route != "login":
            raise NotLoggedIn("EcoTaxa refused the token (expired?): log in again") from None
        raise


def project(token, projid):
    """One project (title, objcount...); NotLoggedIn or HTTPError 404 if this account cannot see it."""
    return _call(f"projects/{projid}", token)


def create_project(token, title, clone_of=None, instrument="IFCB"):
    """A new private EcoTaxa project managed by this account (it must be allowed to create projects); with clone_of,
    the members, contact, taxonomy preset, sorting fields and CNN network of that project (not its objects). Returns the number of the new project."""
    # No EcoTaxa clone (clone_of_id): it keeps the column mapping of the old project, and a project of an older
    # pipeline then refuses the new tables ("Too many custom fields", AR7E 24184 -> 24681); it copies classifsettings too
    projid = _call("projects/create", token, body={"title": title, "instrument": instrument, "visible": False, "access": "0"})
    if clone_of:
        copy_members(token, int(clone_of), projid)
    return projid


def copy_members(token, source, projid):
    """Give project projid the members, contact, taxonomy preset, sorting fields and CNN network of project source."""
    _call(f"projects/{projid}", token, body=members_request(project(token, source), me(token)), method="PATCH")


def members_request(source, user):
    """The PATCH body giving a project the managers, annotators, viewers, contact, taxonomy preset, sorting fields and
    CNN network of source (a project as GET projects/<id> returns it); user, who creates it, stays a manager so as not
    to lose it. Never the prediction settings (classifsettings): Amanda sets them again in each project."""
    def person(m):
        return {"id": m.get("id"), "name": m.get("name"), "email": m.get("email"), "organisation": m.get("organisation") or ""}
    body = {role: [person(m) for m in source.get(role) or []] for role in ("managers", "annotators", "viewers")}
    if all(m["id"] != user["id"] for m in body["managers"]):
        body["managers"].append(person(user))
    if source.get("contact"):
        body["contact"] = person(source["contact"])
    # preset of taxa, sort and display fields of the annotation page, CNN network and its image position
    for field in ("initclassiflist", "classiffieldlist", "cnn_network_id", "cnn_image_position"):
        if source.get(field):
            body[field] = source[field]
    return body


def upload_file(token, path, folder="ifcb2ecotaxa"):
    """Send a file to the account's file area on the EcoTaxa server; returns the server path to import. EcoTaxa unpacks
    a zip at once into a folder of the zip's name and deletes the zip: that folder is returned, relative to the file area
    (EcoTaxa then deletes it after the import)."""
    import uuid
    boundary = uuid.uuid4().hex
    name = os.path.basename(path)
    with open(path, "rb") as f:
        data = f.read()  # shortcut: whole zip in memory (a bin is a few MB); use the TUS chunked route if zips reach GBs
    if name.lower().endswith(".zip"):  # EcoTaxa answers only "422" for a corrupt zip: tested here, with a clear message
        import io
        import zipfile
        try:
            bad = zipfile.ZipFile(io.BytesIO(data)).testzip()
        except zipfile.BadZipFile as e:
            bad = str(e)
        if bad:
            raise CorruptZip(f"corrupt zip ({bad}), not sent")
    body = (f'--{boundary}\r\nContent-Disposition: form-data; name="path"\r\n\r\n{folder}/{name}\r\n'
            f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="{name}"\r\n'
            f"Content-Type: application/zip\r\n\r\n").encode() + data + f"\r\n--{boundary}--\r\n".encode()
    req = urllib.request.Request(f"{API}/user_files/", data=body, method="POST",
                                 headers={"Content-Type": f"multipart/form-data; boundary={boundary}",
                                          "Authorization": f"Bearer {token}"})
    try:
        with urllib.request.urlopen(req, timeout=600) as r:
            json.load(r)  # the absolute server path: the import wants it relative to the file area, as My Files shows it
        return f"{folder}/{name[:-4]}" if name.lower().endswith(".zip") else f"{folder}/{name}"
    except urllib.error.HTTPError as e:
        if e.code in (401, 403):
            raise NotLoggedIn("EcoTaxa refused the token (expired?): log in again") from None
        if e.code == 422:  # its reason is in the answer: corrupt or empty archive, limit reached, file type refused
            raise RuntimeError(f"EcoTaxa refused the file (HTTP 422): {e.read().decode(errors='replace')[:300]}") from None
        raise


def import_request(source_path, update=False):
    """The body of /file_import: new objects only, or (update) new values for objects already in the project; update
    "Cla" also updates their annotation (category, status, annotator, date). EcoTaxa never replaces the images of
    existing objects, even in update mode."""
    # skip_existing_objects stays True in update mode: otherwise EcoTaxa refuses every object whose image is already
    # there ("already in EcoTaxa or being imported"); the update itself does not look at it (ecotaxa_back TSVFile).
    return {"source_path": source_path, "taxo_mappings": {}, "skip_loaded_files": not update,
            "skip_existing_objects": True, "update_mode": "Cla" if update == "Cla" else "Yes" if update else ""}


def start_import(token, projid, source_path, update=False):
    """Start an import job; returns its id."""
    r = _call(f"file_import/{projid}", token, body=import_request(source_path, update))
    if r.get("errors"):
        raise RuntimeError("; ".join(r["errors"]))
    return r["job_id"]


def job(token, job_id):
    """state P pending, S starting, R running, A asking a question, E error, F finished; progress_pct, errors."""
    return _call(f"jobs/{job_id}/", token)


def login(username, password):
    """Ask EcoTaxa for a token and save it (not the password). Raises HTTPError 401/403 on a wrong password."""
    token = _call("login", body={"username": username, "password": password})
    os.makedirs(os.path.dirname(TOKEN_FILE), exist_ok=True)
    with open(TOKEN_FILE, "w", encoding="utf-8") as f:
        f.write(token)
    return token


def logout():
    try:
        os.remove(TOKEN_FILE)
    except OSError:
        pass


def me(token):
    return _call("users/me", token)


def projects(token, instrument="IFCB"):
    """The projects of this instrument the account can see, as dicts: projid, title, contact, managers, objects,
    pct_validated, and group = the title without its part number (split projects share it), part."""
    out = []
    for p in _call("projects/search", token, instrument_filter=instrument, window_size=10000):
        group, part = split_title(p["title"])
        out.append({"projid": p["projid"], "title": p["title"], "group": group, "part": part,
                    "contact": (p.get("contact") or {}).get("name", ""),
                    "managers": ", ".join(m.get("name", "") for m in p.get("managers") or []),
                    "annotators": ", ".join(m.get("name", "") for m in p.get("annotators") or []),
                    "objects": p.get("objcount") or 0, "pct_validated": round(p.get("pctvalidated") or 0, 1)})
    return out


def project_status(token, ids):
    """{projid: {nb_validated, nb_dubious, nb_predicted, nb_unclassified}}."""
    rows = _call("project_set/taxo_stats", token, ids=",".join(map(str, ids)))
    return {r["projid"]: {k: r.get(k) or 0 for k in STATUS} for r in rows}


def taxa_counts(token, ids):
    """One row per project and taxon with objects: projid, taxon id, the counts of STATUS."""
    rows = _call("project_set/taxo_stats", token, ids=",".join(map(str, ids)), taxa_ids="all")
    out = []
    for r in rows:
        for taxon in r.get("used_taxa") or [None]:
            if taxon is not None and taxon != -1:
                out.append({"projid": r["projid"], "taxon": taxon, **{k: r.get(k) or 0 for k in STATUS}})
    return out


def taxa(token, ids):
    """{taxon id: {name, display_name, lineage, group}}; group = root of the lineage ('living', 'not-living'...)."""
    out = {}
    ids = sorted(set(ids))
    for i in range(0, len(ids), 200):  # the ids go in the URL
        for t in _call("taxon_set/query", token, ids=",".join(map(str, ids[i:i + 200]))):
            lineage = t.get("lineage") or []
            root = lineage[-1] if lineage else ""
            # "Biota" = root of the WoRMS taxa, "living" = root of the older EcoTaxa tree: both are living organisms
            out[t["id"]] = {"name": t["name"], "display_name": t.get("display_name") or t["name"],
                            "lineage": " > ".join(reversed(lineage)), "group": "living" if root == "Biota" else root}
    return out


def samples(token, projid):
    """The samples of a project: sampleid, orig_id (the bin name for IFCB), and their free columns."""
    return _call("samples/search", token, project_ids=projid, id_pattern="*")


def sample_status(token, sample_ids):
    """{sampleid: counts of STATUS}."""
    out = {}
    sample_ids = list(sample_ids)
    for i in range(0, len(sample_ids), 200):
        for r in _call("sample_set/taxo_stats", token, sample_ids=",".join(map(str, sample_ids[i:i + 200]))):
            out[r["sample_id"]] = {k: r.get(k) or 0 for k in STATUS}
    return out


def validated_per_sample(token, projid, page=50000):
    """{sampleid: {taxon id: number of validated objects}} of a project (dubious, predicted and not classified left out)."""
    out, start = {}, 0
    while True:
        r = _call(f"object_set/{projid}/query", token, body={"statusfilter": "V"}, fields="obj.classif_id",
                  order_field="obj.objid", window_start=start, window_size=page)  # a unique order, or pages can overlap
        for sample, (taxon,) in zip(r["sample_ids"], r["details"]):
            counts = out.setdefault(sample, {})
            counts[taxon] = counts.get(taxon, 0) + 1
        start += len(r["object_ids"])
        if not r["object_ids"] or start >= r["total_ids"]:
            return out


def sample(token, sampleid):
    """One sample with its free columns (samples/search does not give them)."""
    return _call(f"sample/{sampleid}", token)


SUMMARY_COLUMNS = ["Sample", "Cruise", "Concentration_factor", "Latitude", "Longitude"]


def summary_per_bin(token, projects, progress=None):
    """Summary Classification per bin (Emilie Houliez, after her Model_summary.xlsx): one row per sample (bin) of the
    projects {projid: title}, with SUMMARY_COLUMNS then one column per taxon (EcoTaxa display name, alphabetical) =
    the number of VALIDATED images of that taxon in the bin. Concentration_factor = the sample column
    concentration_factor (sample_concentration_factor of the tables). progress(done, total) is called per sample."""
    from concurrent.futures import ThreadPoolExecutor
    counts, info = {}, {}
    for projid, title in projects.items():
        for s in samples(token, projid):
            info[s["sampleid"]] = (title, s)
        counts.update(validated_per_sample(token, projid))
    frees = {}
    with ThreadPoolExecutor(8) as pool:  # one call per sample: the free columns are not in samples/search
        for sid, cols in zip(info, pool.map(lambda sid: sample(token, sid).get("free_columns") or {}, info)):
            frees[sid] = cols
            if progress:  # here, not in the threads: Streamlit draws only from the thread of the page
                progress(len(frees), len(info))
    names = taxa(token, {t for c in counts.values() for t in c}) if counts else {}
    name = {t: names.get(t, {}).get("display_name", str(t)) for c in counts.values() for t in c}
    columns = sorted(set(name.values()), key=str.lower)
    rows = []
    for sid, (title, s) in sorted(info.items(), key=lambda x: (x[1][0], x[1][1]["orig_id"])):
        try:
            factor = float(frees[sid].get("concentration_factor"))
        except (TypeError, ValueError):
            factor = None  # no such column in the tables of this project (or not a number): empty cell
        row = {"Sample": s["orig_id"], "Cruise": title, "Concentration_factor": factor,
               "Latitude": s.get("latitude"), "Longitude": s.get("longitude"), **dict.fromkeys(columns, 0)}
        for t, n in counts.get(sid, {}).items():
            row[name[t]] += n
        rows.append(row)
    return rows, SUMMARY_COLUMNS + columns


def write_summary(rows, columns, path):
    """The summary as .xlsx (or .csv if the path ends with .csv)."""
    import pandas as pd
    df = pd.DataFrame(rows, columns=columns)
    if str(path).lower().endswith(".csv"):
        df.to_csv(path, index=False)
    else:
        df.to_excel(path, index=False, sheet_name="Summary per bin")
    return path


# ---------------------------------------------------------------- annotation propagation (one EcoTaxa project to another)
CLASSIF_STATUS = {"V": "validated", "D": "dubious", "P": "predicted"}
ANNOTATION_COLUMNS = ("object_annotation_status", "object_annotation_person_name", "object_annotation_person_email",
                      "object_annotation_date", "object_annotation_time", "object_annotation_category",
                      "object_annotation_category_id")  # as EcoTaxa's "just annotations" export (+ hierarchy, not imported)
COPIED = ("copied", "overwritten")  # actions of propagation_plan that send the annotation


def objects(token, projid, statusfilter=None, page=50000, progress=None):
    """{object_id: {file_name, width, height, category_id, category, status, who, when}} of a project, every object or
    those of a status filter ("V" validated, "D" dubious...). progress(done, total) after each page."""
    fields = ("obj.orig_id,img.file_name,img.width,img.height,obj.classif_id,txo.display_name,obj.classif_qual,"
              "obj.classif_who,obj.classif_when")
    out, start = {}, 0
    while True:
        try:
            r = _call(f"object_set/{projid}/query", token, body={"statusfilter": statusfilter} if statusfilter else {},
                      fields=fields, order_field="obj.objid", window_start=start, window_size=page)
        except urllib.error.HTTPError as e:
            # EcoTaxa can time out on a status filter (project 24184, "V", even 5,000 objects) while reading all is fast
            if e.code != 504 or not statusfilter:
                raise
            every = objects(token, projid, None, page, progress)
            return {k: v for k, v in every.items() if v["status"] == statusfilter}
        for orig, file_name, w, h, cid, cname, qual, who, when in r["details"]:
            out[orig] = {"file_name": file_name, "width": w, "height": h, "category_id": cid, "category": cname,
                         "status": qual, "who": who, "when": when}
        start += len(r["object_ids"])
        if progress:
            progress(start, r["total_ids"])
        if not r["object_ids"] or start >= r["total_ids"]:
            return out


def propagation_plan(source, target, overwrite=False):
    """What happens to each annotated object of source ({object_id: objects() row}) in target: copied (not annotated
    there: predicted or not classified), overwritten (annotated differently there, overwrite), kept (annotated
    differently there), already the same, image differs (same object_id, image of another size: not the same object,
    never copied) or not in the target. target_project: the "projid" of the target object (several targets), if
    given. Objects are matched by object_id: img_file_name becomes an internal path in
    EcoTaxa (e.g. 134336/7598.png), the same image has another name in each project."""
    rows = []
    for oid, s in source.items():
        t = target.get(oid)
        if t is None:
            action = "not in the target"
        elif None not in (s["width"], t["width"]) and (s["width"], s["height"]) != (t["width"], t["height"]):
            action = "image differs"
        elif (t["status"], t["category_id"]) == (s["status"], s["category_id"]):
            action = "already the same"
        elif t["status"] in ("V", "D"):
            action = "overwritten" if overwrite else "kept"
        else:
            action = "copied"
        rows.append({"object_id": oid, "action": action, "target_project": (t or {}).get("projid"),
                     "source_category": s["category"],
                     "source_status": CLASSIF_STATUS.get(s["status"], ""), "target_category": (t or {}).get("category"),
                     "target_status": CLASSIF_STATUS.get((t or {}).get("status"), ""), "source_image": s["file_name"],
                     "target_image": (t or {}).get("file_name")})
    return rows


def annotation_rows(plan, source, users):
    """The TSV rows (header, types, one row per object to copy) of the annotations to import in update mode "Cla":
    the source's category, status, annotator ({who: {name, email}}) and date, so that the authorship is kept."""
    out = [["object_id", *ANNOTATION_COLUMNS], ["[t]"] * (len(ANNOTATION_COLUMNS) + 1)]
    return out + [annotation_row(r["object_id"], source[r["object_id"]], users) for r in plan if r["action"] in COPIED]


def annotation_row(object_id, s, users):
    """object_id and the 7 annotation columns of one object (objects() row): status, annotator, date, category."""
    person = users.get(s["who"]) or {}
    when = (s["when"] or "").replace("-", "").replace(":", "")  # 2026-04-20T14:36:11.92 -> 20260420T143611.92
    return [object_id, CLASSIF_STATUS[s["status"]], person.get("name") or "", person.get("email") or "",
            when[:8], when[9:15], s["category"] or "", str(s["category_id"] or "")]


def users_of(token, ids):
    """{id: {name, email}} of these EcoTaxa users (the annotators), one call each."""
    return {i: _call(f"users/{i}", token) for i in sorted(set(ids) - {None})}
