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
import argparse, csv, hashlib, io, json, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
FIX = os.path.join(HERE, "fixture")
TABLES = {"claims": ["claim_id"], "evidence": ["evidence_id"], "claim_evidence": ["claim_id", "evidence_id"]}   # table -> key columns
SNAPS = ("v1", "v2")
REPORT_SCHEMA = "1.0"


class Malformed(Exception):
    """A table that cannot be read row by row: matching it by key would hide what was lost."""


def load(path, label):
    with open(path, "rb") as f:
        data = f.read()
    try:
        text = data.decode("utf-8")   # the whole file at once, so the offset is the file's own
    except UnicodeDecodeError as e:
        raise Malformed("%s is not UTF-8 text (at byte offset %d)" % (label, e.start))
    try:
        rows = [r for r in csv.reader(io.StringIO(text, newline="")) if r]   # a blank line holds nothing to lose
    except csv.Error as e:
        raise Malformed("%s cannot be read as CSV (%s)" % (label, e))
    if not rows:
        raise Malformed("%s is empty: not even a header row" % label)
    header = rows[0]
    for n, r in enumerate(rows[1:], 2):
        if len(r) != len(header):
            raise Malformed("%s row %d has %d cells; the header has %d" % (label, n, len(r), len(header)))
    return header, rows[1:]


def keyed(path, table, label):
    """(header, {key tuple: row dict}). The key columns are found by name. A key that
    appears twice is Malformed: a dictionary would keep only the last copy."""
    header, rows = load(path, label)
    missing = [c for c in TABLES[table] if c not in header]
    if missing:
        raise Malformed("%s has no %s column" % (label, missing[0]))
    out = {}
    for n, r in enumerate(rows, 2):
        row = dict(zip(header, r))
        k = tuple(row[c] for c in TABLES[table])
        if k in out:
            raise Malformed("%s row %d repeats the key %s" % (label, n, "|".join(k)))
        out[k] = row
    return header, out


def fixture(snap, table):
    return keyed(os.path.join(FIX, "snapshots", snap, table + ".csv"), table, "fixture %s/%s.csv" % (snap, table))


def candidate(cand, snap, table):
    """The tool's export of one table, or None if the file is not there. Raises Malformed."""
    p = os.path.join(cand, snap, table + ".csv")
    if not os.path.exists(p):
        return None
    return keyed(p, table, "%s/%s.csv" % (snap, table))


def read_json(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def sha256_of(path):
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def result(status, reason, detail=""):
    return {"status": status, "reason": reason, "detail": detail}


def open_all(cand, files):
    """Read the (snapshot, table) files a case needs, in order. Returns (tables, None), or
    (None, result): table_malformed at the first malformed file, where reading stops; otherwise
    file_missing for the first missing one. So a malformed table is reported even when another
    file the case needs is missing."""
    got, missing = {}, None
    for snap, table in files:
        if (snap, table) in got:
            continue
        try:
            got[(snap, table)] = candidate(cand, snap, table)
        except Malformed as e:
            return None, result("fail", "table_malformed", str(e))
        if got[(snap, table)] is None and missing is None:
            missing = "%s/%s.csv" % (snap, table)
    if missing:
        return None, result("not_evaluated", "file_missing", missing)
    return got, None


def column_case(cand, reads, reason_changed, reason_missing="row_missing"):
    """Compare cells. `reads` is a list of (snapshot, table, column, claim ids or None for every row).
    A row not found by its key ends as reason_missing; a cell that differs, as reason_changed."""
    tables, stop = open_all(cand, [(snap, table) for snap, table, _, _ in reads])
    if stop:
        return stop
    missing, changed = [], []
    for snap, table, column, ids in reads:
        header, rows = tables[(snap, table)]
        if column not in header:
            return result("fail", "column_missing", "%s/%s.csv has no %s column" % (snap, table, column))
        for k, row in fixture(snap, table)[1].items():
            if ids is not None and k[0] not in ids:
                continue
            where = "%s %s[%s]" % (snap, table, "|".join(k))
            if k not in rows:
                missing.append(where)
            elif rows[k][column] != row[column]:
                changed.append("%s.%s: want %r, got %r" % (where, column, row[column], rows[k][column]))
    if missing:
        return result("fail", reason_missing, "not found by its key: " + "; ".join(missing[:6]))
    if changed:
        return result("fail", reason_changed, "; ".join(changed[:6]))
    return result("pass", "ok")


def id_case(cand, reads):
    """C01: the ids in a key column, as a set, both ways. An id the fixture does not have (a
    rewritten id, or an added row) is id_changed; ids that are only missing are row_missing.
    The detail lists every such id. A set cannot see a link moved between two claims that
    each still have a link afterwards: C11 reports that, and C04 when the link is one it reads."""
    tables, stop = open_all(cand, [(snap, table) for snap, table, _ in reads])
    if stop:
        return stop
    notes, extra_seen = [], False
    for snap, table, column in reads:   # column is a key column, so keyed() has already checked it is there
        want = {row[column] for row in fixture(snap, table)[1].values()}
        have = {row[column] for row in tables[(snap, table)][1].values()}
        lost, extra = sorted(want - have), sorted(have - want)
        if lost or extra:
            extra_seen = extra_seen or bool(extra)
            parts = []
            if lost:
                parts.append("not in the export " + ", ".join(lost))
            if extra:
                parts.append("not in the fixture " + ", ".join(repr(x) for x in extra))
            notes.append("%s %s.%s: %s" % (snap, table, column, "; ".join(parts)))
    if notes:
        return result("fail", "id_changed" if extra_seen else "row_missing", "; ".join(notes))
    return result("pass", "ok")


def whole_content(cand):
    byte_same = True
    expected = read_json(os.path.join(FIX, "expected.json"))["sha256"]
    tables, stop = open_all(cand, [(snap, table) for snap in SNAPS for table in TABLES])
    if stop:
        return stop
    for snap in SNAPS:
        for table in TABLES:
            hw, want = fixture(snap, table)
            hg, rows = tables[(snap, table)]
            if hw != hg:
                return result("fail", "header_differs", "%s/%s: %r" % (snap, table, hg))
            if want != rows:
                diff = sorted("|".join(k) for k in set(want) | set(rows) if want.get(k) != rows.get(k))
                return result("fail", "content_differs", "%s/%s: %d rows differ, e.g. %s" % (snap, table, len(diff), diff[0]))
            if sha256_of(os.path.join(cand, snap, table + ".csv")) != expected["%s/%s.csv" % (snap, table)]:
                byte_same = False
    return result("pass", "ok", "bytes identical" if byte_same else "content equal; bytes differ (quoting, order or line ends)")


def supplied(path, want, reason_missing, reason_fail):
    if not path:
        return result("not_evaluated", reason_missing)
    got = read_json(path)
    if got == want:
        return result("pass", "ok")
    return result("fail", reason_fail, "want %s, got %s" % (json.dumps(want, sort_keys=True)[:300], json.dumps(got, sort_keys=True)[:300]))


def both(table, column, ids=None):
    return [(snap, table, column, ids) for snap in SNAPS]


def run(cand, diff=None, conflicts=None):
    """What each case reads is listed in README.md. A claim id that is only in v2 (00013, 00014)
    is read in v2 alone; C06 reads v2 alone; C07 and C08 read the two JSON files."""
    exp = read_json(os.path.join(FIX, "expected.json"))
    r = {}
    r["C01_text_ids_keep_leading_zeros"] = id_case(cand, [(snap, t, "claim_id") for snap in SNAPS for t in ("claims", "claim_evidence")])
    r["C02_known_unknown_not_applicable_distinct"] = column_case(cand, both("claims", "value_state") + both("claims", "value", {"00002", "00003", "00014"}), "state_lost")
    r["C03_effective_and_verified_dates_separate"] = column_case(cand, both("claims", "effective_date") + both("claims", "verified_date"), "date_changed")
    r["C04_claim_with_several_evidence_rows"] = column_case(cand, both("claim_evidence", "role", {"00006", "00013"}), "link_lost", "link_lost")
    r["C05_quoted_text_commas_breaks_quotes_tabs_spaces"] = column_case(cand, both("evidence", "quoted_text"), "text_changed")
    r["C06_correction_keeps_superseded_record"] = column_case(cand, [("v2", "claims", "status", {"00007", "00013"}), ("v2", "claims", "supersedes", {"00013"}), ("v2", "claims", "value", {"00007"})], "history_lost", "history_lost")
    r["C07_snapshot_difference_as_expected"] = supplied(diff, exp["diff_v1_to_v2"], "no_diff_supplied", "diff_differs")
    r["C08_conflicting_edit_reported"] = supplied(conflicts, [{k: exp["conflict"][k] for k in ("table", "claim_id", "column")}], "no_conflict_report_supplied", "conflict_not_as_expected")
    r["C09_words_that_look_like_missing_values"] = column_case(cand, both("claims", "value", {"00011", "00012"}), "literal_became_missing")
    r["C10_numbers_that_are_text"] = column_case(cand, both("claims", "value", {"00008", "00009", "00010"}), "number_reformatted")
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
