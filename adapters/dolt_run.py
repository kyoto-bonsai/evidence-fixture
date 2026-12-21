#!/usr/bin/env python3
"""Put the fixture through Dolt and write what came back.

  python3 adapters/dolt_run.py --mode declared|inferred --out DIR

declared: tables are created first with every column as text, then loaded.
inferred: Dolt creates each table from the CSV and chooses the column types.
Writes DIR/v1, DIR/v2 (exports), DIR/diff.json, DIR/conflicts.json, DIR/dolt-version.txt.
Works in a new temporary Dolt repository and touches no other database.
"""
import argparse, csv, json, os, shutil, subprocess, sys, tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FIX = os.path.join(ROOT, "fixture")
KEYS = {"claims": ["claim_id"], "evidence": ["evidence_id"], "claim_evidence": ["claim_id", "evidence_id"]}

def dolt(repo, *args, ok=(0,)):
    p = subprocess.run(["dolt"] + list(args), cwd=repo, stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True)
    if p.returncode not in ok:
        raise SystemExit("dolt %s failed (%d): %s" % (" ".join(args), p.returncode, (p.stderr or p.stdout)[:600]))
    return p.stdout

def header(table, snap="v1"):
    with open(os.path.join(FIX, "snapshots", snap, table + ".csv"), newline="", encoding="utf-8") as f:
        return next(csv.reader(f))

def create_declared(repo):
    for table, keys in KEYS.items():
        cols = ", ".join("`%s` %s" % (c, "varchar(64) not null" if c in keys else "text") for c in header(table))
        dolt(repo, "sql", "-q", "create table `%s` (%s, primary key (%s))" % (table, cols, ", ".join("`%s`" % k for k in keys)))

def load(repo, mode, src_dir, first, tables=KEYS):
    for table in tables:
        src = os.path.join(src_dir, table + ".csv")
        if mode == "inferred" and first:
            dolt(repo, "table", "import", "-c", "--pk", ",".join(KEYS[table]), table, src)
        else:
            dolt(repo, "table", "import", "-r", table, src)

def export(repo, out_dir):
    os.makedirs(out_dir, exist_ok=True)
    for table in KEYS:
        dolt(repo, "table", "export", "-f", table, os.path.join(out_dir, table + ".csv"))

def sql_json(repo, query):
    out = dolt(repo, "sql", "-r", "json", "-q", query)
    return json.loads(out).get("rows", []) if out.strip() else []

def diff(repo):
    d = {}
    for table, keys in KEYS.items():
        rows = sql_json(repo, "select * from dolt_diff('HEAD~1', 'HEAD', '%s')" % table)
        k = lambda r, side: "|".join(str(r.get("%s_%s" % (side, c))) for c in keys)
        d[table] = {"added": sorted(k(r, "to") for r in rows if r["diff_type"] == "added"),
                    "removed": sorted(k(r, "from") for r in rows if r["diff_type"] == "removed"),
                    "changed": sorted(k(r, "to") for r in rows if r["diff_type"] == "modified")}
    return d

def conflicts(repo, mode, base_commit):
    tmp = tempfile.mkdtemp()
    try:
        for side in ("ours", "theirs"):
            dolt(repo, "checkout", "-b", side, base_commit)
            shutil.copy(os.path.join(FIX, "edits", side + ".claims.csv"), os.path.join(tmp, "claims.csv"))
            load(repo, mode, tmp, False, tables=["claims"])
            dolt(repo, "add", "."); dolt(repo, "commit", "-m", side)
        dolt(repo, "checkout", "ours")
        dolt(repo, "merge", "theirs", ok=(0, 1))
        found = []
        for r in sql_json(repo, "select * from dolt_conflicts_claims"):
            for col in header("claims"):
                b, o, t = r.get("base_" + col), r.get("our_" + col), r.get("their_" + col)
                if o != t and o != b and t != b:
                    found.append({"table": "claims", "claim_id": str(r.get("base_claim_id")), "column": col})
        merged = {str(r["claim_id"]): r for r in sql_json(repo, "select claim_id, note from claims")}
        return found, {k: merged.get(k, {}).get("note") for k in ("00002", "00009", "2", "9") if k in merged}
    finally:
        shutil.rmtree(tmp)

def write(path, text):
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)

def main():
    ap = argparse.ArgumentParser(description="Put the fixture through Dolt and write what came back.")
    ap.add_argument("--mode", choices=["declared", "inferred"], required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    out = os.path.abspath(a.out)
    for snap in ("v1", "v2"):   # before anything is written
        for table in KEYS:
            source, path = (os.path.join(d, snap, table + ".csv") for d in (os.path.join(FIX, "snapshots"), out))
            if os.path.exists(path) and os.path.samefile(path, source):
                sys.stderr.write("dolt_run.py: --out %s holds the fixture's own files; choose another folder\n" % a.out)
                return 2
    if not shutil.which("dolt"):
        sys.stderr.write("dolt_run.py: Dolt is not installed (no dolt on PATH); see https://www.dolthub.com/docs/introduction/installation/\n")
        return 2
    os.makedirs(out, exist_ok=True)
    repo = tempfile.mkdtemp(prefix="fixture-dolt-")
    try:
        dolt(repo, "init", "--name", "fixture", "--email", "fixture@example.invalid")
        if a.mode == "declared":
            create_declared(repo)
        load(repo, a.mode, os.path.join(FIX, "snapshots", "v1"), True)
        dolt(repo, "add", "."); dolt(repo, "commit", "-m", "v1")
        base = sql_json(repo, "select hashof('HEAD') as h")[0]["h"]
        export(repo, os.path.join(out, "v1"))
        load(repo, a.mode, os.path.join(FIX, "snapshots", "v2"), False)
        dolt(repo, "add", "."); dolt(repo, "commit", "-m", "v2")
        export(repo, os.path.join(out, "v2"))
        write(os.path.join(out, "diff.json"), json.dumps(diff(repo), indent=2, sort_keys=True))
        found, clean = conflicts(repo, a.mode, base)
        write(os.path.join(out, "conflicts.json"), json.dumps(found, indent=2, sort_keys=True))
        write(os.path.join(out, "clean-merge-notes.json"), json.dumps(clean, indent=2, sort_keys=True))
        write(os.path.join(out, "dolt-version.txt"), dolt(repo, "version").splitlines()[0] + "\n")
        write(os.path.join(out, "schema.sql"), dolt(repo, "schema", "show"))
    finally:
        shutil.rmtree(repo, ignore_errors=True)
    with open(os.path.join(out, "dolt-version.txt"), encoding="utf-8") as f:
        version = f.read().strip()
    print("dolt_run.py: %s, mode %s: wrote v1/, v2/, diff.json, conflicts.json, clean-merge-notes.json, "
          "dolt-version.txt and schema.sql to %s" % (version, a.mode, out))
    return 0

if __name__ == "__main__":
    sys.exit(main())
