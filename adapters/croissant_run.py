#!/usr/bin/env python3
"""Describe the fixture in Croissant, read it back with mlcroissant and write what came back.

  python3 adapters/croissant_run.py --mode plain|linked --out DIR

plain: six tables, no reference between them.
linked: the references the data means: each link names its claim and its evidence passage,
and a claim names the earlier claim it replaces, which is a row of the same table.
Writes DIR/v1, DIR/v2 (the tables that could be read), DIR/metadata.json (the description),
DIR/unreadable.json (the tables that could not be read, with the error) and
DIR/mlcroissant-version.txt. Works on a temporary copy of the snapshots.
"""
import argparse, csv, hashlib, json, os, platform, shutil, sys, tempfile
from importlib import metadata

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SNAPS = ("v1", "v2")
KEYS = {"claims": ["claim_id"], "evidence": ["evidence_id"], "claim_evidence": ["claim_id", "evidence_id"]}
DATES = ("effective_date", "verified_date", "retrieved_date")
LINKS = {("claims", "supersedes"): ("claims", "claim_id"),   # (table, column) -> (table, column) it refers to
         ("claim_evidence", "claim_id"): ("claims", "claim_id"),
         ("claim_evidence", "evidence_id"): ("evidence", "evidence_id")}
CR = ("arrayShape citeAs column containedIn equivalentProperty extract field fileProperty fileObject fileSet format includes "
      "isArray isLiveDataset jsonPath key md5 parentField path recordSet references regex repeated replace samplingRate "
      "separator source subField transform").split()
CONTEXT = {"@language": "en", "@vocab": "https://schema.org/", "sc": "https://schema.org/",
           "cr": "http://mlcommons.org/croissant/", "rai": "http://mlcommons.org/croissant/RAI/",
           "dct": "http://purl.org/dc/terms/", "conformsTo": "dct:conformsTo",
           "data": {"@id": "cr:data", "@type": "@json"}, "examples": {"@id": "cr:examples", "@type": "@json"},
           "dataType": {"@id": "cr:dataType", "@type": "@vocab"},
           "name": {"@container": "@language"}, "description": {"@container": "@language"}}
CONTEXT.update({word: "cr:" + word for word in CR})


def rel(snap, table):
    return "fixture/snapshots/%s/%s.csv" % (snap, table)


def describe(mode):
    """The Croissant description, with file addresses that start at the root of this repository."""
    files, record_sets = [], []
    for snap in SNAPS:
        for table, keys in KEYS.items():
            path = os.path.join(ROOT, rel(snap, table))
            with open(path, "rb") as f:
                sha256 = hashlib.sha256(f.read()).hexdigest()
            with open(path, newline="", encoding="utf-8") as f:
                columns = next(csv.reader(f))
            file_id, set_id = "%s-%s.csv" % (table, snap), "%s_%s" % (table, snap)
            files.append({"@type": "cr:FileObject", "@id": file_id, "name": file_id, "contentUrl": rel(snap, table),
                          "encodingFormat": "text/csv", "sha256": sha256})
            fields = []
            for column in columns:
                field = {"@type": "cr:Field", "@id": "%s/%s" % (set_id, column), "name": column,
                         "dataType": "sc:Date" if column in DATES else "sc:Text",
                         "source": {"fileObject": {"@id": file_id}, "extract": {"column": column}}}
                if column in DATES:
                    field["source"]["format"] = "yyyy-MM-dd"
                if mode == "linked" and (table, column) in LINKS:
                    field["references"] = {"field": {"@id": "%s_%s/%s" % (LINKS[(table, column)][0], snap, LINKS[(table, column)][1])}}
                fields.append(field)
            record_sets.append({"@type": "cr:RecordSet", "@id": set_id, "name": set_id,
                                "key": [{"@id": "%s/%s" % (set_id, k)} for k in keys], "field": fields})
    url = "https://github.com/kyoto-bonsai/evidence-fixture"
    return {"@context": CONTEXT, "@type": "sc:Dataset", "conformsTo": "http://mlcommons.org/croissant/1.1",
            "name": "evidence-fixture", "description": "A small, invented data set of claims with their sources, in two snapshots. Every row is made up.",
            "license": "https://spdx.org/licenses/MIT.html", "url": url, "datePublished": "2026-12-19",
            "creator": {"@type": "sc:Person", "name": "Andrew Steven Pierce"},
            "citeAs": "@misc{evidencefixture, author = {Andrew Steven Pierce}, title = {evidence-fixture}, year = {2026}, url = {%s}}" % url,
            "distribution": files, "recordSet": record_sets}


def cell(value):
    """A value as CSV text. A missing value is an empty cell; a date is written yyyy-MM-dd."""
    if value is None or value != value:   # NaN and NaT are not equal to themselves
        return ""
    if isinstance(value, bytes):
        return value.decode("utf-8")
    return value.strftime("%Y-%m-%d") if hasattr(value, "strftime") else str(value)


def write(path, text):
    with open(path, "w", encoding="utf-8", newline="") as f:
        f.write(text)


def main():
    ap = argparse.ArgumentParser(description="Describe the fixture in Croissant, read it back and write what came back.")
    ap.add_argument("--mode", choices=["plain", "linked"], required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    out, unreadable, columns = os.path.abspath(a.out), {}, {}
    for snap in SNAPS:   # before anything is written or removed
        for table in KEYS:
            source, path = os.path.join(ROOT, rel(snap, table)), os.path.join(out, snap, table + ".csv")
            if os.path.exists(path) and os.path.samefile(path, source):
                sys.stderr.write("croissant_run.py: --out %s holds the fixture's own files; choose another folder\n" % a.out)
                return 2
            with open(source, newline="", encoding="utf-8") as f:
                columns[table] = next(csv.reader(f))
    try:
        import mlcroissant
    except ImportError:
        sys.stderr.write("croissant_run.py: mlcroissant is not installed for this Python; see https://pypi.org/project/mlcroissant/\n")
        return 2
    description = json.dumps(describe(a.mode), indent=2) + "\n"
    tmp = tempfile.mkdtemp(prefix="fixture-croissant-")
    try:
        shutil.copytree(os.path.join(ROOT, "fixture", "snapshots"), os.path.join(tmp, "fixture", "snapshots"))
        write(os.path.join(tmp, "metadata.json"), description)
        dataset = mlcroissant.Dataset(jsonld=os.path.join(tmp, "metadata.json"))
        for snap in SNAPS:
            os.makedirs(os.path.join(out, snap), exist_ok=True)
            for table in KEYS:
                path, set_id = os.path.join(out, snap, table + ".csv"), "%s_%s" % (table, snap)
                if os.path.exists(path):
                    os.remove(path)   # an export of an earlier run must not stand for a table this run could not read
                try:
                    records = [{k.split("/", 1)[-1]: cell(v) for k, v in r.items()} for r in dataset.records(record_set=set_id)]
                except Exception as e:   # whatever stops the reading is the result for this table
                    unreadable["%s/%s.csv" % (snap, table)] = "%s: %s" % (type(e).__name__, str(e).replace(tmp, "TMP"))
                    continue
                with open(path, "w", newline="", encoding="utf-8") as f:
                    w = csv.DictWriter(f, columns[table], lineterminator="\n")
                    w.writeheader()
                    w.writerows(records)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    version = "mlcroissant %s (pandas %s, Python %s)" % (metadata.version("mlcroissant"), metadata.version("pandas"), platform.python_version())
    write(os.path.join(out, "metadata.json"), description)
    write(os.path.join(out, "unreadable.json"), json.dumps(unreadable, indent=2, sort_keys=True) + "\n")
    write(os.path.join(out, "mlcroissant-version.txt"), version + "\n")
    print("croissant_run.py: %s, mode %s: read %d of %d tables; wrote them, metadata.json, unreadable.json and "
          "mlcroissant-version.txt to %s" % (version, a.mode, len(SNAPS) * len(KEYS) - len(unreadable), len(SNAPS) * len(KEYS), out))
    return 0


if __name__ == "__main__":
    sys.exit(main())
