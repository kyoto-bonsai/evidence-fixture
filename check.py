#!/usr/bin/env python3
"""Compare what a tool gave back with the fixture, case by case.

  python3 check.py --candidate DIR --tool NAME --tool-version V [-o report.json]
                   [--diff diff.json] [--conflicts conflicts.json]

DIR holds v1/ and v2/, each with claims.csv, evidence.csv and claim_evidence.csv
as the tool exported them after loading the fixture's snapshots.
Every case ends as pass, fail or not_evaluated, with a reason code.
not_evaluated is never counted as a pass. Exit status: 0 no case failed (with
--strict: and every case was exercised), 1 a case failed, 2 the check could not run.
"""
import argparse, csv, hashlib, json, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
FIX = os.path.join(HERE, "fixture")
TABLES = {"claims": 1, "evidence": 1, "claim_evidence": 2}   # table -> key columns
REPORT_SCHEMA = "1.0"

def load(path):
    with open(path, newline="", encoding="utf-8") as f:
        rows = list(csv.reader(f))
    return rows[0], rows[1:]

def keyed(path, nkey):
    header, rows = load(path)
    return header, {tuple(r[:nkey]): dict(zip(header, r)) for r in rows}

def read_json(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)

def sha256_of(path):
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()

def result(status, reason, detail=""):
    return {"status": status, "reason": reason, "detail": detail}

def cells(cand, snap, table, column, keys=None):
    """Compare one column of one table; return a list of (key, want, got)."""
    nkey = TABLES[table]
    _, want = keyed(os.path.join(FIX, "snapshots", snap, table + ".csv"), nkey)
    p = os.path.join(cand, snap, table + ".csv")
    if not os.path.exists(p):
        return None
    _, got = keyed(p, nkey)
    bad = []
    for k, row in want.items():
        if keys is not None and k[0] not in keys:
            continue
        g = got.get(k, {}).get(column)
        if g != row[column]:
            bad.append(("|".join(k), row[column], g))
    return bad

def column_case(cand, checks, reason_fail):
    bad = []
    for snap, table, column, keys in checks:
        b = cells(cand, snap, table, column, keys)
        if b is None:
            return result("not_evaluated", "file_missing", "%s/%s.csv" % (snap, table))
        bad += [(snap, table, column) + x for x in b]
    if bad:
        return result("fail", reason_fail, "; ".join("%s %s.%s[%s]: want %r, got %r" % b for b in bad[:6]))
    return result("pass", "ok")

def whole_content(cand):
    byte_same = True
    expected = read_json(os.path.join(FIX, "expected.json"))["sha256"]
    for snap in ("v1", "v2"):
        for table, nkey in TABLES.items():
            p = os.path.join(cand, snap, table + ".csv")
            if not os.path.exists(p):
                return result("not_evaluated", "file_missing", "%s/%s.csv" % (snap, table))
            hw, want = keyed(os.path.join(FIX, "snapshots", snap, table + ".csv"), nkey)
            hg, got = keyed(p, nkey)
            if hw != hg:
                return result("fail", "header_differs", "%s/%s: %r" % (snap, table, hg))
            if want != got:
                diff = [k for k in set(want) | set(got) if want.get(k) != got.get(k)]
                return result("fail", "content_differs", "%s/%s: %d rows differ, e.g. %s" % (snap, table, len(diff), "|".join(sorted(diff)[0])))
            if sha256_of(p) != expected["%s/%s.csv" % (snap, table)]:
                byte_same = False
    return result("pass", "ok", "bytes identical" if byte_same else "content equal; bytes differ (quoting, order or line ends)")

def supplied(path, want, reason_missing, reason_fail):
    if not path:
        return result("not_evaluated", reason_missing)
    got = read_json(path)
    if got == want:
        return result("pass", "ok")
    return result("fail", reason_fail, "want %s, got %s" % (json.dumps(want, sort_keys=True)[:300], json.dumps(got, sort_keys=True)[:300]))

def run(cand, diff=None, conflicts=None):
    exp = read_json(os.path.join(FIX, "expected.json"))
    r = {}
    r["C01_text_ids_keep_leading_zeros"] = column_case(cand, [("v1", "claims", "claim_id", None), ("v1", "claim_evidence", "claim_id", None)], "id_changed")
    r["C02_known_unknown_not_applicable_distinct"] = column_case(cand, [("v1", "claims", "value_state", None), ("v1", "claims", "value", {"00002", "00003"})], "state_lost")
    r["C03_effective_and_verified_dates_separate"] = column_case(cand, [("v2", "claims", "effective_date", None), ("v2", "claims", "verified_date", None)], "date_changed")
    r["C04_claim_with_several_evidence_rows"] = column_case(cand, [("v1", "claim_evidence", "role", {"00006"}), ("v2", "claim_evidence", "role", {"00013"})], "link_lost")
    r["C05_quoted_text_commas_breaks_quotes_tabs_spaces"] = column_case(cand, [("v1", "evidence", "quoted_text", None)], "text_changed")
    r["C06_correction_keeps_superseded_record"] = column_case(cand, [("v2", "claims", "status", {"00007", "00013"}), ("v2", "claims", "supersedes", {"00013"}), ("v2", "claims", "value", {"00007"})], "history_lost")
    r["C07_snapshot_difference_as_expected"] = supplied(diff, exp["diff_v1_to_v2"], "no_diff_supplied", "diff_differs")
    r["C08_conflicting_edit_reported"] = supplied(conflicts, [{k: exp["conflict"][k] for k in ("table", "claim_id", "column")}], "no_conflict_report_supplied", "conflict_not_as_expected")
    r["C09_words_that_look_like_missing_values"] = column_case(cand, [("v1", "claims", "value", {"00011", "00012"})], "literal_became_missing")
    r["C10_numbers_that_are_text"] = column_case(cand, [("v1", "claims", "value", {"00008", "00009", "00010"})], "number_reformatted")
    r["C11_whole_content_round_trip"] = whole_content(cand)
    return r

def problem(a):
    """One sentence if the inputs cannot be checked at all, else None."""
    if not os.path.isdir(a.candidate):
        return "--candidate %s is not a folder" % a.candidate
    if not any(os.path.isdir(os.path.join(a.candidate, s)) for s in ("v1", "v2")):
        return "--candidate %s holds neither v1/ nor v2/" % a.candidate
    for flag, path in (("--diff", a.diff), ("--conflicts", a.conflicts)):
        if path is None:
            continue
        if not os.path.isfile(path):
            return "%s %s is not a file" % (flag, path)
        try:
            read_json(path)
        except ValueError as e:
            return "%s %s is not JSON (%s)" % (flag, path, e)
    return None

def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--candidate", required=True); ap.add_argument("--tool", required=True)
    ap.add_argument("--tool-version", required=True); ap.add_argument("--diff"); ap.add_argument("--conflicts")
    ap.add_argument("-o", "--output")
    ap.add_argument("--strict", action="store_true", help="exit 1 when a case was not exercised, as when one fails")
    a = ap.parse_args(argv)
    why = problem(a)
    if why:
        sys.stderr.write("check.py: %s\n" % why)
        return 2
    cases = run(a.candidate, a.diff, a.conflicts)
    counts = {s: sum(1 for c in cases.values() if c["status"] == s) for s in ("pass", "fail", "not_evaluated")}
    report = {"report_schema": REPORT_SCHEMA, "fixture_schema": "1.0", "tool": a.tool,
              "tool_version": a.tool_version, "counts": counts, "cases": cases}
    out = json.dumps(report, indent=2, sort_keys=True) + "\n"
    if a.output:
        with open(a.output, "w", encoding="utf-8") as f:
            f.write(out)
    else:
        sys.stdout.write(out)
    return 1 if counts["fail"] or (a.strict and counts["not_evaluated"]) else 0

if __name__ == "__main__":
    sys.exit(main())
