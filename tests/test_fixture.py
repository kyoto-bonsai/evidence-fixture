"""Run with: python3 -m unittest discover -s tests"""
import csv, hashlib, io, json, os, shutil, subprocess, sys, tempfile, unittest
from contextlib import redirect_stderr

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import check  # noqa: E402

FIX = os.path.join(ROOT, "fixture")
FILES = ["claims.csv", "evidence.csv", "claim_evidence.csv"]

def copy_snapshots(dst):
    for snap in ("v1", "v2"):
        shutil.copytree(os.path.join(FIX, "snapshots", snap), os.path.join(dst, snap))

def read_bytes(path):
    with open(path, "rb") as f:
        return f.read()

def read_json(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)

def write_json(path, value):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(value, f)

def rewrite(path, fn):
    with open(path, newline="", encoding="utf-8") as f:
        rows = list(csv.reader(f))
    rows = [rows[0]] + [fn(dict(zip(rows[0], r))) for r in rows[1:]]
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(rows[0])
        w.writerows([[r[h] for h in rows[0]] for r in rows[1:]])

class Fixture(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        copy_snapshots(self.tmp)

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def test_build_is_deterministic_and_matches_checksums(self):
        before = {s + "/" + f: read_bytes(os.path.join(FIX, "snapshots", s, f)) for s in ("v1", "v2") for f in FILES}
        done = subprocess.run([sys.executable, "-X", "dev", os.path.join(FIX, "build.py")], stderr=subprocess.PIPE)
        self.assertEqual((done.returncode, done.stderr), (0, b""))   # no warning either: every file is closed
        exp = read_json(os.path.join(FIX, "expected.json"))
        for k, b in before.items():
            self.assertEqual(read_bytes(os.path.join(FIX, "snapshots", k)), b)
            self.assertEqual(hashlib.sha256(b).hexdigest(), exp["sha256"][k])

    def test_untouched_copy_passes_and_leaves_two_not_evaluated(self):
        r = check.run(self.tmp)
        self.assertEqual([k for k, v in r.items() if v["status"] == "fail"], [])
        self.assertEqual(sorted(k for k, v in r.items() if v["status"] == "not_evaluated"),
                         ["C07_snapshot_difference_as_expected", "C08_conflicting_edit_reported"])
        self.assertEqual(r["C11_whole_content_round_trip"]["detail"], "bytes identical")

    def test_expected_difference_and_conflict(self):
        exp = read_json(os.path.join(FIX, "expected.json"))
        d = exp["diff_v1_to_v2"]
        self.assertEqual(d["claims"], {"added": ["00013", "00014"], "removed": [], "changed": ["00003", "00007"]})
        self.assertEqual(d["claim_evidence"]["removed"], ["00006|E-0004"])
        dp = os.path.join(self.tmp, "diff.json"); write_json(dp, d)
        cp = os.path.join(self.tmp, "conf.json")
        write_json(cp, [{"table": "claims", "claim_id": "00005", "column": "value"}])
        r = check.run(self.tmp, dp, cp)
        self.assertTrue(all(v["status"] == "pass" for v in r.values()), r)
        write_json(cp, [])
        self.assertEqual(check.run(self.tmp, dp, cp)["C08_conflicting_edit_reported"]["status"], "fail")

    def damage(self, snap, table, fn):
        rewrite(os.path.join(self.tmp, snap, table + ".csv"), fn)
        return check.run(self.tmp)

    def test_ids_read_as_numbers_fail_c01(self):
        def f(r):
            r["claim_id"] = str(int(r["claim_id"])); return r
        self.assertEqual(self.damage("v1", "claims", f)["C01_text_ids_keep_leading_zeros"]["reason"], "id_changed")

    def test_state_column_flattened_fails_c02(self):
        def f(r):
            if r["value_state"] == "not_applicable": r["value_state"] = "unknown"
            return r
        self.assertEqual(self.damage("v1", "claims", f)["C02_known_unknown_not_applicable_distinct"]["status"], "fail")

    def test_reformatted_date_fails_c03(self):
        def f(r):
            if r["effective_date"]:
                y, m, d = r["effective_date"].split("-"); r["effective_date"] = "%s/%s/%s" % (m, d, y)
            return r
        self.assertEqual(self.damage("v2", "claims", f)["C03_effective_and_verified_dates_separate"]["status"], "fail")

    def test_flattened_line_break_and_trimmed_space_fail_c05(self):
        def f(r):
            r["quoted_text"] = r["quoted_text"].replace("\n", " ").strip(); return r
        self.assertEqual(self.damage("v1", "evidence", f)["C05_quoted_text_commas_breaks_quotes_tabs_spaces"]["status"], "fail")

    def test_dropped_superseded_row_fails_c06(self):
        p = os.path.join(self.tmp, "v2", "claims.csv")
        with open(p, encoding="utf-8") as f:
            lines = [l for l in f.read().split("\n") if not l.startswith("00007,")]
        with open(p, "w", encoding="utf-8") as f:
            f.write("\n".join(lines))
        r = check.run(self.tmp)
        self.assertEqual(r["C06_correction_keeps_superseded_record"]["reason"], "history_lost")
        self.assertEqual(r["C11_whole_content_round_trip"]["reason"], "content_differs")

    def test_literal_words_and_text_numbers_fail_c09_c10(self):
        def f(r):
            if r["value"] in ("NA", "null"): r["value"] = ""
            if r["value"] == "1.10": r["value"] = "1.1"
            if r["value"] == "9007199254740993": r["value"] = "9007199254740992"
            return r
        r = self.damage("v1", "claims", f)
        self.assertEqual(r["C09_words_that_look_like_missing_values"]["reason"], "literal_became_missing")
        self.assertEqual(r["C10_numbers_that_are_text"]["reason"], "number_reformatted")

    def test_missing_file_is_not_evaluated_never_pass(self):
        os.remove(os.path.join(self.tmp, "v1", "evidence.csv"))
        r = check.run(self.tmp)
        self.assertEqual(r["C05_quoted_text_commas_breaks_quotes_tabs_spaces"]["status"], "not_evaluated")
        self.assertEqual(r["C11_whole_content_round_trip"]["status"], "not_evaluated")

    def edit_lines(self, snap, table, fn):
        p = os.path.join(self.tmp, snap, table + ".csv")
        with open(p, newline="", encoding="utf-8") as f:
            text = f.read()
        with open(p, "w", newline="", encoding="utf-8") as f:
            f.write(fn(text))
        return check.run(self.tmp)

    def test_a_repeated_key_or_a_row_of_the_wrong_width_fails_never_passes(self):
        # A conflicting copy of the first row, before the original: a dictionary would keep only one.
        def dup(text):
            lines = text.split("\n")
            return "\n".join([lines[0], lines[1].replace("30 days", "99 days")] + lines[1:])
        r = self.edit_lines("v1", "claims", dup)
        self.assertEqual(r["C11_whole_content_round_trip"]["reason"], "table_malformed")
        self.assertIn("repeats the key 00001", r["C11_whole_content_round_trip"]["detail"])
        self.assertEqual(r["C01_text_ids_keep_leading_zeros"]["reason"], "table_malformed")
        shutil.rmtree(self.tmp); self.tmp = tempfile.mkdtemp(); copy_snapshots(self.tmp)
        r = self.edit_lines("v1", "claims", lambda t: t.replace("\n", ",extra\n", 2).replace(",extra", "", 1))
        self.assertEqual(r["C11_whole_content_round_trip"]["reason"], "table_malformed")
        self.assertIn("row 2 has 11 cells; the header has 10", r["C11_whole_content_round_trip"]["detail"])

    def test_an_empty_export_fails_with_a_reason(self):
        r = self.edit_lines("v1", "claims", lambda t: "")
        self.assertEqual(r["C11_whole_content_round_trip"]["reason"], "table_malformed")
        self.assertIn("is empty", r["C02_known_unknown_not_applicable_distinct"]["detail"])

    def test_a_changed_id_is_told_apart_from_a_changed_value(self):
        r = self.edit_lines("v2", "claims", lambda t: t.replace("\n00014,", "\n14,"))
        self.assertEqual(r["C01_text_ids_keep_leading_zeros"]["reason"], "id_changed")
        self.assertIn("v2 claims.claim_id: not in the export 00014; not in the fixture '14'", r["C01_text_ids_keep_leading_zeros"]["detail"])
        # the row is still read, by its number, and the report says so
        self.assertEqual(r["C03_effective_and_verified_dates_separate"], check.result("pass", "ok", check.BY_NUMBER))
        self.assertEqual(self.reasons(r), {"C01": "id_changed", "C11": "content_differs"})
        self.assertEqual(r["C11_whole_content_round_trip"]["detail"], "v2/claims: 1 of 14 rows not as written, e.g. 00014")

    def test_a_lost_link_fails_c04_and_not_c01(self):
        r = self.edit_lines("v1", "claim_evidence", lambda t: t.replace("00006,E-0004,context\n", ""))
        self.assertEqual(r["C04_claim_with_several_evidence_rows"]["reason"], "link_lost")
        self.assertEqual(r["C01_text_ids_keep_leading_zeros"]["status"], "pass")

    def test_cases_read_both_snapshots(self):
        r = self.edit_lines("v2", "evidence", lambda t: t.replace(", Record", ",Record"))
        self.assertEqual(r["C05_quoted_text_commas_breaks_quotes_tabs_spaces"]["reason"], "text_changed")
        self.assertIn("v2 evidence[E-0008]", r["C05_quoted_text_commas_breaks_quotes_tabs_spaces"]["detail"])

    def fresh(self):
        shutil.rmtree(self.tmp); self.tmp = tempfile.mkdtemp(); copy_snapshots(self.tmp)

    def reasons(self, r):
        return {k[:3]: v["reason"] for k, v in r.items() if v["status"] == "fail"}

    def test_a_missing_file_does_not_hide_a_malformed_one(self):
        os.remove(os.path.join(self.tmp, "v1", "evidence.csv"))
        r = self.edit_lines("v2", "evidence", lambda t: t.replace("\n", ",extra\n", 2).replace(",extra", "", 1))
        self.assertEqual(r["C05_quoted_text_commas_breaks_quotes_tabs_spaces"]["reason"], "table_malformed")
        self.assertEqual(r["C11_whole_content_round_trip"]["reason"], "table_malformed")
        self.assertIn("v2/evidence.csv row 2", r["C11_whole_content_round_trip"]["detail"])

    def test_a_changed_id_is_counted_once_and_a_pointer_to_it_must_follow(self):
        # As README.md says: C01 reports the id, and every other case reads the row by its number.
        # Here the correction still says 00007, and the export has no row with that id any more.
        c06 = "C06_correction_keeps_superseded_record"
        r = self.edit_lines("v2", "claims", lambda t: t.replace("\n00007,", "\n7,"))
        self.assertEqual(self.reasons(r), {"C01": "id_changed", "C06": "history_lost", "C11": "content_differs"})
        self.assertIn("v2 claims[00013].supersedes: '00007' no longer names its row, 00007, whose id in the export is '7'", r[c06]["detail"])
        self.fresh()   # the pointer written the way the id now is: the history is whole
        r = self.edit_lines("v2", "claims", lambda t: t.replace("\n00007,", "\n7,").replace(",current,00007,", ",current,7,"))
        self.assertEqual(self.reasons(r), {"C01": "id_changed", "C11": "content_differs"})
        self.assertEqual(r[c06], check.result("pass", "ok", check.BY_NUMBER))
        self.fresh()   # the same number written another way is not that id
        r = self.edit_lines("v2", "claims", lambda t: t.replace("\n00007,", "\n7,").replace(",current,00007,", ",current,7.0,"))
        self.assertEqual(self.reasons(r), {"C01": "id_changed", "C06": "history_lost", "C11": "content_differs"})
        self.fresh()   # the ids as written and the pointer changed
        r = self.edit_lines("v2", "claims", lambda t: t.replace(",current,00007,", ",current,7,"))
        self.assertEqual(self.reasons(r), {"C06": "history_lost", "C11": "content_differs"})
        self.assertEqual(r[c06]["detail"], "v2 claims[00013].supersedes: '7' no longer names its row, 00007, whose id in the export is '00007'")

    def test_a_link_must_name_its_claim_the_way_the_export_spells_it(self):
        # The link rows are found by number, and that is not enough: a link that says 6 names no row
        # of a claims table that still says 00006. Joined on the id, the claim has lost its evidence.
        c04 = "C04_claim_with_several_evidence_rows"
        r = self.edit_lines("v1", "claim_evidence", lambda t: t.replace("\n00006,", "\n6,"))
        self.assertEqual(self.reasons(r), {"C01": "id_changed", "C04": "link_lost", "C11": "content_differs"})
        self.assertEqual(r[c04]["detail"], "; ".join(
            ["v1 claim_evidence[00006|%s].claim_id: '6' no longer names its row, 00006, whose id in the export is '00006'" % e
             for c, e in check.fixture("v1", "claim_evidence")[1] if c == "00006"] + [check.BY_NUMBER]))
        self.fresh()   # the other way round: the claims renumbered, the links as written
        r = self.edit_lines("v1", "claims", lambda t: t.replace("\n00006,", "\n6,"))
        self.assertEqual(self.reasons(r), {"C01": "id_changed", "C04": "link_lost", "C11": "content_differs"})
        self.assertIn("v1 claim_evidence[00006|E-0005].claim_id: '00006' no longer names its row, 00006, whose id in the export is '6'", r[c04]["detail"])
        self.fresh()   # both renumbered the same way: the link holds, and C01 reports the ids
        self.edit_lines("v1", "claims", lambda t: t.replace("\n00006,", "\n6,"))
        r = self.edit_lines("v1", "claim_evidence", lambda t: t.replace("\n00006,", "\n6,"))
        self.assertEqual(self.reasons(r), {"C01": "id_changed", "C11": "content_differs"})
        self.assertEqual(r[c04], check.result("pass", "ok", check.BY_NUMBER))
        self.fresh()   # the same number written two ways is not the same id
        self.edit_lines("v1", "claims", lambda t: t.replace("\n00006,", "\n6,"))
        r = self.edit_lines("v1", "claim_evidence", lambda t: t.replace("\n00006,", "\n6.0,"))
        self.assertEqual(self.reasons(r)["C04"], "link_lost")
        self.assertIn("'6.0' no longer names its row, 00006, whose id in the export is '6'", r[c04]["detail"])

    def test_a_link_to_a_row_the_export_does_not_have_fails_c04(self):
        c04 = "C04_claim_with_several_evidence_rows"
        r = self.edit_lines("v1", "claims", lambda t: "".join(l for l in t.splitlines(keepends=True) if not l.startswith("00006,")))
        self.assertEqual(self.reasons(r)["C04"], "link_lost")
        self.assertIn("v1 claim_evidence[00006|E-0005].claim_id: the row it names, 00006, is not in the export", r[c04]["detail"])
        self.fresh()
        r = self.edit_lines("v1", "evidence", lambda t: t[:t.index("E-0005,")] + t[t.index("E-0006,"):])
        self.assertEqual(self.reasons(r)["C04"], "link_lost")
        self.assertEqual(r[c04]["detail"], "v1 claim_evidence[00006|E-0005].evidence_id: the row it names, E-0005, is not in the export")

    def test_a_missing_link_is_named_once(self):
        # C04 reads three cells of each link. A link that is gone is one thing to report, not three.
        r = self.edit_lines("v2", "claim_evidence", lambda t: "".join(l for l in t.splitlines(keepends=True) if not l.startswith("00006,E-0005,")))
        self.assertEqual(self.reasons(r)["C04"], "link_lost")
        self.assertEqual(r["C04_claim_with_several_evidence_rows"]["detail"], "not found by its key: v2 claim_evidence[00006|E-0005]")

    def test_the_fixture_names_only_rows_it_has(self):
        # What C04 and C06 hold an export to, the fixture meets itself: every cell that names a row names one that is there.
        for snap in check.SNAPS:
            for (table, column), named in check.REFERS.items():
                there = check.fixture(snap, named)[1]
                for row in check.fixture(snap, table)[1].values():
                    if row[column]:
                        self.assertIn((row[column],), there, "%s %s.%s" % (snap, table, column))

    def test_the_by_number_note_does_not_speak_for_c01_when_c01_could_not_run(self):
        self.numbered()
        os.remove(os.path.join(self.tmp, "v1", "claim_evidence.csv"))
        r = check.run(self.tmp)
        self.assertEqual(r["C01_text_ids_keep_leading_zeros"], check.result("not_evaluated", "file_missing", "v1/claim_evidence.csv"))
        self.assertEqual(r["C02_known_unknown_not_applicable_distinct"], check.result("pass", "ok", check.BY_NUMBER))
        self.assertTrue(check.BY_NUMBER.endswith("which C01 reports when it can read its files"))

    def numbered(self, pointer=lambda n: n):
        """Every claim id as the number it spells, in both snapshots: what a reader that guesses types writes."""
        def claims(r):
            r["claim_id"] = str(int(r["claim_id"]))
            if r["supersedes"]:
                r["supersedes"] = pointer(str(int(r["supersedes"])))
            return r
        def links(r):
            r["claim_id"] = str(int(r["claim_id"])); return r
        for snap in ("v1", "v2"):
            rewrite(os.path.join(self.tmp, snap, "claims.csv"), claims)
            rewrite(os.path.join(self.tmp, snap, "claim_evidence.csv"), links)
        return check.run(self.tmp)

    def test_ids_read_as_numbers_are_one_failure_and_not_eight(self):
        r = self.numbered()
        self.assertEqual(self.reasons(r), {"C01": "id_changed", "C11": "content_differs"})
        for case in ("C02", "C03", "C04", "C06", "C09", "C10"):
            self.assertEqual([v for k, v in r.items() if k.startswith(case)], [check.result("pass", "ok", check.BY_NUMBER)])
        self.assertEqual(r["C05_quoted_text_commas_breaks_quotes_tabs_spaces"], check.result("pass", "ok"))   # no number in those ids
        self.assertEqual(r["C11_whole_content_round_trip"]["detail"], "v1/claims: 12 of 12 rows not as written, e.g. 00001")

    def test_what_else_was_lost_in_renumbered_rows_is_still_reported(self):
        def f(r):
            if r["value"] in ("NA", "null"): r["value"] = ""
            return r
        self.numbered(pointer=lambda n: n + ".0")
        r = self.damage("v1", "claims", f)
        self.assertEqual(self.reasons(r), {"C01": "id_changed", "C06": "history_lost",
                                           "C09": "literal_became_missing", "C11": "content_differs"})
        self.assertTrue(r["C09_words_that_look_like_missing_values"]["detail"].endswith(check.BY_NUMBER))
        self.assertIn("'7.0' no longer names its row, 00007, whose id in the export is '7'", r["C06_correction_keeps_superseded_record"]["detail"])

    def test_a_row_is_found_by_number_only_when_one_row_can_be_meant(self):
        # two rows that spell 7: neither is taken for 00007, and the cases that read it say the row is missing
        def two(text):
            lines = text.replace("\n00007,", "\n7,").split("\n")
            seven = [l for l in lines if l.startswith("7,")][0]
            return "\n".join(lines[:-1] + ["07" + seven[1:], ""])
        r = self.edit_lines("v1", "claims", two)
        self.assertEqual(self.reasons(r), {"C01": "id_changed", "C02": "row_missing", "C03": "row_missing", "C11": "content_differs"})
        self.assertEqual(r["C02_known_unknown_not_applicable_distinct"]["detail"], "not found by its key: v1 claims[00007]")
        self.assertEqual(r["C11_whole_content_round_trip"]["detail"],
                         "v1/claims: 1 of 12 rows not as written, e.g. 00007; 2 rows the fixture does not have")

    def test_a_dropped_row_is_missing_wherever_it_is_read(self):
        r = self.edit_lines("v2", "claims", lambda t: "".join(l for l in t.splitlines(keepends=True) if not l.startswith("00014,")))
        self.assertEqual(self.reasons(r), {"C01": "row_missing", "C02": "row_missing", "C03": "row_missing", "C11": "content_differs"})

    def test_an_id_rewritten_into_something_else_is_a_missing_row(self):
        # only an id that came back as the number it spells is followed
        r = self.edit_lines("v2", "claims", lambda t: t.replace("\n00007,", "\nA7,"))
        self.assertEqual(self.reasons(r), {"C01": "id_changed", "C02": "row_missing", "C03": "row_missing",
                                           "C06": "history_lost", "C11": "content_differs"})
        self.assertEqual(r["C06_correction_keeps_superseded_record"]["detail"], "not found by its key: v2 claims[00007]")   # two cells of that row are read; the row is named once

    def test_keys_by_number(self):
        self.assertEqual([check.as_number(x) for x in ("00007", "7", "7.0", "7.00", "1.10", "7.5", "E-0007", "", " 7", "-7")],
                         ["7", "7", "7", "7", "1.10", "7.5", "E-0007", "", " 7", "-7"])
        want = {("00007",): 1, ("00008",): 1, ("E-1",): 1}
        self.assertEqual(check.matched(want, {("7",): 1, ("00008",): 1, ("E-1",): 1}),
                         {("00007",): ("7",), ("00008",): ("00008",), ("E-1",): ("E-1",)})
        self.assertEqual(check.matched(want, {("7",): 1, ("7.0",): 1}), {})   # two rows spell 7
        self.assertEqual(check.matched({("00007",): 1, ("7",): 1}, {("7",): 1, ("07",): 1}), {("7",): ("7",), ("00007",): ("07",)})
        self.assertEqual(check.matched({("00006", "E-0005"): 1}, {("6.0", "E-0005"): 1}), {("00006", "E-0005"): ("6.0", "E-0005")})
        self.assertEqual(check.matched({("00006", "E-0005"): 1}, {("6", "E-5"): 1}), {})

    def test_an_added_row_is_id_changed_in_c01(self):
        r = self.edit_lines("v1", "claims", lambda t: t + t.split("\n")[1].replace("00001,", "99999,", 1) + "\n")
        self.assertEqual(self.reasons(r), {"C01": "id_changed", "C11": "content_differs"})
        self.assertEqual(r["C01_text_ids_keep_leading_zeros"]["detail"], "v1 claims.claim_id: not in the fixture '99999'")

    def test_a_renamed_column(self):
        r = self.edit_lines("v1", "claims", lambda t: t.replace("effective_date", "retired", 1))
        self.assertEqual(self.reasons(r), {"C03": "column_missing", "C11": "header_differs"})
        self.fresh()
        r = self.edit_lines("v1", "claims", lambda t: t.replace("claim_id", "retired", 1))
        self.assertEqual(set(self.reasons(r).values()), {"table_malformed"})
        self.assertEqual(sorted(self.reasons(r)), ["C01", "C02", "C03", "C04", "C09", "C10", "C11"])   # C04: its links name claims
        self.assertEqual(r["C01_text_ids_keep_leading_zeros"]["detail"], "v1/claims.csv has no claim_id column")

    def test_a_file_that_is_not_csv_text_fails_with_a_reason(self):
        p = os.path.join(self.tmp, "v1", "claims.csv")
        with open(p, "wb") as f:
            f.write(b"\xff")
        r = check.run(self.tmp)
        self.assertEqual(r["C11_whole_content_round_trip"]["reason"], "table_malformed")
        self.assertIn("v1/claims.csv is not UTF-8 text", r["C11_whole_content_round_trip"]["detail"])
        self.fresh()
        r = self.edit_lines("v1", "claims", lambda t: t + "x" * 140000 + "\n")
        self.assertEqual(r["C11_whole_content_round_trip"]["reason"], "table_malformed")
        self.assertIn("v1/claims.csv cannot be read as CSV", r["C11_whole_content_round_trip"]["detail"])

    def test_a_link_moved_to_a_claim_that_has_links_passes_c01_and_fails_c04_and_c11(self):
        # C01 compares sets of ids, and both sets are as they were; README.md says which cases report it.
        r = self.edit_lines("v1", "claim_evidence", lambda t: t.replace("\n00006,E-0005,", "\n00001,E-0005,"))
        self.assertEqual(r["C01_text_ids_keep_leading_zeros"]["status"], "pass")
        self.assertEqual(self.reasons(r), {"C04": "link_lost", "C11": "content_differs"})

    def test_every_id_is_listed_in_the_detail(self):
        r = self.edit_lines("v1", "claims", lambda t: "".join(
            line.lstrip("0") if line[:1] == "0" else line for line in t.splitlines(keepends=True)))
        detail = r["C01_text_ids_keep_leading_zeros"]["detail"]
        self.assertEqual(r["C01_text_ids_keep_leading_zeros"]["reason"], "id_changed")
        for n in range(1, 13):
            self.assertIn("%05d" % n, detail.split("not in the fixture")[0])
            self.assertIn("'%d'" % n, detail.split("not in the fixture")[1])

    def test_the_byte_offset_of_text_that_is_not_utf8_is_the_files_own(self):
        p = os.path.join(self.tmp, "v1", "claims.csv")
        with open(p, "wb") as f:
            f.write(b"a" * 9000 + b"\xff" + b"a" * 9000)
        r = check.run(self.tmp)
        self.assertIn("v1/claims.csv is not UTF-8 text (at byte offset 9000)", r["C11_whole_content_round_trip"]["detail"])

    def test_reading_stops_at_the_first_malformed_file(self):
        for snap in ("v1", "v2"):
            with open(os.path.join(self.tmp, snap, "claims.csv"), "w", encoding="utf-8") as f:
                f.write("")
        r = check.run(self.tmp)
        self.assertEqual(r["C01_text_ids_keep_leading_zeros"]["detail"], "v1/claims.csv is empty: not even a header row")
        # a failure the CSV parser raises names the file, and no row
        self.fresh()
        r = self.edit_lines("v1", "claims", lambda t: t + "x" * 140000 + "\n")
        self.assertNotIn(" row ", r["C11_whole_content_round_trip"]["detail"])

    def test_command_line_exit_status(self):
        out = os.path.join(self.tmp, "report.json")
        self.assertEqual(check.main(["--candidate", self.tmp, "--tool", "copy", "--tool-version", "0", "-o", out]), 0)
        rep = read_json(out)
        self.assertEqual(rep["counts"], {"pass": 9, "fail": 0, "not_evaluated": 2})
        self.assertEqual(rep["report_schema"], "1.1")
        args = ["--candidate", self.tmp, "--tool", "copy", "--tool-version", "0", "-o", out]
        self.assertEqual(check.main(args + ["--strict"]), 1)   # two cases were not exercised

    def test_inputs_that_cannot_be_checked_stop_with_status_2(self):
        base = ["--tool", "copy", "--tool-version", "0", "-o", os.path.join(self.tmp, "r.json")]
        err = io.StringIO()
        with redirect_stderr(err):
            self.assertEqual(check.main(["--candidate", os.path.join(self.tmp, "nowhere")] + base), 2)
            self.assertEqual(check.main(["--candidate", os.path.join(self.tmp, "v1")] + base), 2)
            self.assertEqual(check.main(["--candidate", self.tmp, "--diff", os.path.join(self.tmp, "no.json")] + base), 2)
            bad = os.path.join(self.tmp, "bad.json")
            with open(bad, "w") as f:
                f.write("{not json")
            self.assertEqual(check.main(["--candidate", self.tmp, "--conflicts", bad] + base), 2)
        lines = err.getvalue().strip().split("\n")
        self.assertEqual(len(lines), 4)
        self.assertTrue(all(l.startswith("check.py: ") for l in lines), lines)
        self.assertNotIn("Traceback", err.getvalue())

if __name__ == "__main__":
    unittest.main()
