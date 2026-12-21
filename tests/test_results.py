"""The stored reports, and what README.md says about them. Run with: python3 -m unittest discover -s tests"""
import json, os, sys, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "results"))
import check  # noqa: E402
import table  # noqa: E402

RESULTS = os.path.join(ROOT, "results")

def read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()

def reasons(rep):
    return {k[:3]: v["reason"] for k, v in rep["cases"].items() if v["status"] == "fail"}

class Results(unittest.TestCase):
    def test_every_stored_report_is_from_this_checker(self):
        seen = 0
        for folder, _, files in os.walk(RESULTS):
            for name in files:
                if name.startswith("report-") and name.endswith(".json"):
                    rep = json.loads(read(os.path.join(folder, name)))
                    self.assertEqual(rep["report_schema"], check.REPORT_SCHEMA, name)
                    self.assertEqual(sorted(rep["cases"]), sorted(check.run(os.path.join(ROOT, "fixture", "snapshots"))), name)
                    seen += 1
        self.assertEqual(seen, 30)   # 20 for readers, 8 for Dolt, 2 for mlcroissant

    def test_the_readme_shows_the_table_the_reports_give(self):
        shown = table.table() in read(os.path.join(ROOT, "README.md"))
        self.assertTrue(shown, "README.md does not show the output of results/table.py as it now is")

    def test_what_the_readme_says_beside_the_table(self):
        # "C02, C03 and C04 passed wherever the tables could be read"
        for row in table.ROWS:
            for p in table.reports(row):
                for name in ("C02", "C03", "C04"):
                    c = table.case(table.report(p), name)
                    self.assertIn((c["status"], c["reason"]), (("pass", "ok"), ("not_evaluated", "file_missing")), (p, name))
        # "told to keep every cell as text, each of the readers returned all nine cases"
        names = [n for n in os.listdir(os.path.join(RESULTS, "readers")) if n.endswith("-text.json")]
        self.assertEqual(len(names), 9)
        for name in names:
            rep = table.report("readers/" + name)
            self.assertEqual(rep["counts"], {"pass": 9, "fail": 0, "not_evaluated": 2}, name)
        # a case shown as changed, broken, emptied or rewritten failed, and nothing that failed is left out of the table
        shown = {name for name, _ in table.SHOWN}
        for row in table.ROWS:
            for p in table.reports(row):
                self.assertLessEqual(set(reasons(table.report(p))), shown, p)
        # "C07 and C08 ... Dolt was the only one asked, and it passed both"
        for row in table.ROWS:
            for p in table.reports(row):
                asked = [table.case(table.report(p), name)["status"] for name in ("C07", "C08")]
                self.assertEqual(asked, ["pass", "pass"] if p.startswith("dolt-") else ["not_evaluated", "not_evaluated"], p)

    def test_the_versions_file_names_what_each_report_names(self):
        lines = dict(line.split(": ", 1) for line in read(os.path.join(RESULTS, "readers", "versions.txt")).splitlines())
        self.assertEqual(len(lines), 20)
        for name, line in lines.items():
            rep = table.report("readers/report-%s.json" % name)
            self.assertIn(" %s" % rep["tool_version"].split(",")[0], line, name)
            self.assertEqual(name.endswith("-text"), "every cell kept as text" in line, name)
            self.assertEqual(name.endswith("-text"), rep["tool_version"].endswith(", every cell kept as text"), name)

    def test_the_stored_dolt_reports_say_what_the_readme_says(self):
        # README.md: "On Dolt 2.2.3, 2.6.2, 2.8.4 and 2.8.6 ... C05 and C11 fail", in both modes.
        for version in ("2.2.3", "2.6.2", "2.8.4", "2.8.6"):
            for mode in ("declared", "inferred"):
                rep = table.report("dolt-%s/report-%s.json" % (version, mode))
                self.assertEqual((rep["tool"], rep["tool_version"]), ("dolt", version))
                self.assertEqual(rep["counts"], {"pass": 9, "fail": 2, "not_evaluated": 0})
                self.assertEqual(reasons(rep), {"C05": "text_changed", "C11": "content_differs"})

    def test_the_stored_croissant_reports_say_what_the_readme_says(self):
        plain, linked = (table.report("mlcroissant-1.1.1/report-%s.json" % mode) for mode in ("plain", "linked"))
        self.assertEqual(plain["counts"], {"pass": 5, "fail": 4, "not_evaluated": 2})
        self.assertEqual(reasons(plain), {"C01": "id_changed", "C06": "history_lost",
                                          "C09": "literal_became_missing", "C11": "content_differs"})
        self.assertEqual(linked["counts"], {"pass": 1, "fail": 0, "not_evaluated": 10})
        self.assertEqual(table.case(linked, "C05")["status"], "pass")
        unreadable = json.loads(read(os.path.join(RESULTS, "mlcroissant-1.1.1", "unreadable-linked.json")))
        self.assertEqual(sorted(unreadable), ["v1/claim_evidence.csv", "v1/claims.csv", "v2/claim_evidence.csv", "v2/claims.csv"])

if __name__ == "__main__":
    unittest.main()
