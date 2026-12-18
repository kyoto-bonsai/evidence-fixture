#!/usr/bin/env python3
"""Write the fixture's two snapshots, its edit pair and expected.json.

Every row is invented. No row describes a real place, law or source.
Deterministic: running it twice writes the same bytes.
"""
import csv, hashlib, io, json, os

HERE = os.path.dirname(os.path.abspath(__file__))
CLAIMS = ["claim_id", "jurisdiction", "question", "value", "value_state",
          "effective_date", "verified_date", "status", "supersedes", "note"]
EVIDENCE = ["evidence_id", "source_title", "locator", "quoted_text", "retrieved_date"]
LINKS = ["claim_id", "evidence_id", "role"]

# value_state is one of: known, unknown, not_applicable. An unknown or
# not-applicable value is an empty cell; only the state column tells them apart.
C1 = [
 ["00001", "Northmarch", "Filing window", "30 days", "known", "2024-01-01", "2026-03-04", "current", "", ""],
 ["00002", "Northmarch", "Annual report due", "", "unknown", "", "2026-03-04", "current", "", "The register does not say."],
 ["00003", "Northmarch", "Franchise levy", "", "not_applicable", "", "2026-03-04", "current", "", "No such levy exists there."],
 ["00004", "Port Aven", "Filing window", "45 days", "known", "2025-07-01", "2026-02-11", "current", "", ""],
 ["00005", "Port Aven", "Notice period", "30 days", "known", "2023-10-12", "2026-02-11", "current", "", ""],
 ["00006", "Port Aven", "Registered office rule", "A street address, not a box", "known", "2019-05-05", "2026-02-11", "current", "", "Value has a comma."],
 ["00007", "Calder Reach", "Filing window", "60 days", "known", "2022-01-01", "2026-01-20", "current", "", ""],
 ["00008", "Calder Reach", "Form number", "007", "known", "2020-01-01", "2026-01-20", "current", "", "A number that is text."],
 ["00009", "Calder Reach", "Fee code", "1.10", "known", "2020-01-01", "2026-01-20", "current", "", "Trailing zero matters."],
 ["00010", "Calder Reach", "Record number", "9007199254740993", "known", "2020-01-01", "2026-01-20", "current", "", "Larger than a double holds exactly."],
 ["00011", "Isle of Wren", "Abbreviation used", "NA", "known", "2018-03-01", "2026-01-20", "current", "", "The value is the two letters N and A."],
 ["00012", "Isle of Wren", "Default term", "null", "known", "2018-03-01", "2026-01-20", "current", "", "The value is the word null."],
]
E1 = [
 ["E-0001", "Northmarch Register Act", "s. 12(1)", "A filing shall be made within 30 days.", "2026-03-04"],
 ["E-0002", "Northmarch Register Act", "s. 12(2)", 'The registrar may "for good cause" extend the period, once, by notice.', "2026-03-04"],
 ["E-0003", "Port Aven Companies Code", "§ 17-29-101", "A company shall file within 45 days.\nA late filing is not void.", "2026-02-11"],
 ["E-0004", "Port Aven Companies Code", "§ 17-29-104(b)", "Notice of 30 days, in writing, to each member.", "2026-02-11"],
 ["E-0005", "Port Aven Registrar Guidance", "p. 3", "The office must be a street address; a box, a suite number alone, or a \"virtual\" office is refused.", "2026-02-11"],
 ["E-0006", "Calder Reach Filing Rules", "r. 4", "Sixty (60) days from formation.", "2026-01-20"],
 ["E-0007", "Calder Reach Filing Rules", "Sched. 1", "Form 007\tFee code 1.10", "2026-01-20"],
 ["E-0008", "Calder Reach Register", "entry", " Record 9007199254740993 ", "2026-01-20"],
 ["E-0009", "Isle of Wren Glossary", "N", "NA: the café licence class “not assessed”.", "2026-01-20"],
 ["E-0010", "Isle of Wren Glossary", "T", "A term is null unless renewed.", "2026-01-20"],
]
L1 = [
 ["00001", "E-0001", "supports"], ["00001", "E-0002", "context"],
 ["00004", "E-0003", "supports"], ["00005", "E-0004", "supports"],
 ["00006", "E-0005", "supports"], ["00006", "E-0003", "context"], ["00006", "E-0004", "context"],
 ["00007", "E-0006", "supports"], ["00008", "E-0007", "supports"], ["00009", "E-0007", "supports"],
 ["00010", "E-0008", "supports"], ["00011", "E-0009", "supports"], ["00012", "E-0010", "supports"],
]

def snapshot2():
    c = [r[:] for r in C1]; e = [r[:] for r in E1]; l = [r[:] for r in L1]
    c[6][7] = "superseded"                      # 00007 stays, marked superseded
    c.append(["00013", "Calder Reach", "Filing window", "90 days", "known", "2026-01-01", "2026-04-02", "current", "00007", "Corrects 00007."])
    c.append(["00014", "Isle of Wren", "Filing window", "", "unknown", "", "2026-04-02", "current", "", ""])
    c[2][6] = "2026-04-02"                      # 00003 checked again, value unchanged
    e.append(["E-0011", "Calder Reach Filing Rules (2026)", "r. 4", "Ninety (90) days from formation.", "2026-04-02"])
    l.remove(["00006", "E-0004", "context"])
    l.append(["00013", "E-0011", "supports"]); l.append(["00013", "E-0006", "contradicts"])
    return c, e, l

def to_bytes(header, rows):
    buf = io.StringIO(newline="")
    w = csv.writer(buf, lineterminator="\n", quoting=csv.QUOTE_MINIMAL)
    w.writerow(header); w.writerows(rows)
    return buf.getvalue().encode("utf-8")

def key_diff(old, new, nkey):
    ko = {tuple(r[:nkey]): r for r in old}; kn = {tuple(r[:nkey]): r for r in new}
    j = lambda k: "|".join(k)
    return {"added": sorted(j(k) for k in kn if k not in ko),
            "removed": sorted(j(k) for k in ko if k not in kn),
            "changed": sorted(j(k) for k in kn if k in ko and kn[k] != ko[k])}

def put(path, data):
    """Write bytes, so that no platform changes a line ending on the way to disk."""
    with open(path, "wb") as f:
        f.write(data)


def main():
    c2, e2, l2 = snapshot2()
    snaps = {"v1": (C1, E1, L1), "v2": (c2, e2, l2)}
    sums = {}
    for name, (c, e, l) in snaps.items():
        d = os.path.join(HERE, "snapshots", name); os.makedirs(d, exist_ok=True)
        for fn, header, rows in (("claims.csv", CLAIMS, c), ("evidence.csv", EVIDENCE, e), ("claim_evidence.csv", LINKS, l)):
            b = to_bytes(header, rows)
            put(os.path.join(d, fn), b)
            sums[name + "/" + fn] = hashlib.sha256(b).hexdigest()
    # Two edits of v1 that touch the same cell differently, plus one harmless edit each.
    ours = [r[:] for r in C1]; theirs = [r[:] for r in C1]
    ours[4][3] = "45 days"; ours[1][9] = "Checked the register again."
    theirs[4][3] = "60 days"; theirs[8][9] = "Trailing zero matters. Confirmed."
    d = os.path.join(HERE, "edits"); os.makedirs(d, exist_ok=True)
    put(os.path.join(d, "ours.claims.csv"), to_bytes(CLAIMS, ours))
    put(os.path.join(d, "theirs.claims.csv"), to_bytes(CLAIMS, theirs))
    expected = {
        "schema_version": "1.0",
        "sha256": sums,
        "diff_v1_to_v2": {"claims": key_diff(C1, c2, 1), "evidence": key_diff(E1, e2, 1),
                          "claim_evidence": key_diff(L1, l2, 2)},
        "conflict": {"table": "claims", "claim_id": "00005", "column": "value",
                     "base": "30 days", "ours": "45 days", "theirs": "60 days"},
        "clean_merge_cells": [["00002", "note"], ["00009", "note"]],
    }
    put(os.path.join(HERE, "expected.json"), (json.dumps(expected, indent=2, sort_keys=True) + "\n").encode("utf-8"))

if __name__ == "__main__":
    main()
