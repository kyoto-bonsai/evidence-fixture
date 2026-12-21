"""The adapters, as far as they run with Python alone. Run with: python3 -m unittest discover -s tests"""
import hashlib, io, json, os, shutil, subprocess, sys, tempfile, unittest
from contextlib import redirect_stderr, redirect_stdout

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "adapters"))
import check  # noqa: E402
import readers_run  # noqa: E402

SNAPSHOTS = os.path.join(ROOT, "fixture", "snapshots")

def checksums():
    with open(os.path.join(ROOT, "fixture", "expected.json"), encoding="utf-8") as f:
        want = json.load(f)["sha256"]
    got = {}
    for name in want:
        with open(os.path.join(SNAPSHOTS, *name.split("/")), "rb") as f:
            got[name] = hashlib.sha256(f.read()).hexdigest()
    return want, got

class Adapters(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def test_each_adapter_refuses_the_fixtures_own_folder_and_leaves_it_as_it_was(self):
        # The refusal comes before the adapter looks for its tool, so this runs where the tool is not installed.
        for script, more in (("dolt_run.py", ["--mode", "declared"]), ("croissant_run.py", ["--mode", "plain"]),
                             ("readers_run.py", ["--reader", "python-csv"])):
            done = subprocess.run([sys.executable, os.path.join(ROOT, "adapters", script)] + more + ["--out", SNAPSHOTS],
                                  stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True)
            self.assertEqual((done.returncode, done.stdout), (2, ""), script)
            self.assertEqual(done.stderr, "%s: --out %s holds the fixture's own files; choose another folder\n" % (script, SNAPSHOTS))
        want, got = checksums()
        self.assertEqual(got, want)

    def run_reader(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            status = readers_run.main(list(args))
        return status, out.getvalue(), err.getvalue()

    def test_the_csv_module_returns_every_case(self):
        status, out, err = self.run_reader("--reader", "python-csv", "--out", self.tmp)
        self.assertEqual((status, err), (0, ""))
        self.assertTrue(out.startswith("readers_run.py: Python csv module (Python "), out)
        with open(os.path.join(self.tmp, "reader.txt"), encoding="utf-8") as f:
            self.assertTrue(f.read().startswith("Python csv module (Python "))
        r = check.run(self.tmp)
        self.assertEqual(sorted(k[:3] for k, v in r.items() if v["status"] != "pass"), ["C07", "C08"])

    def test_the_names(self):
        status, out, err = self.run_reader("--list")
        self.assertEqual((status, err), (0, ""))
        names = out.split()
        self.assertEqual(names, sorted(names))
        self.assertEqual(len(names), 20)
        for name in readers_run.TEXT:
            self.assertIn(name, readers_run.READERS)
            self.assertIn(name + "-text", names)
        self.assertNotIn("python-csv-text", names)   # the csv module and sqlite3 read text as they come

    def test_a_reader_that_cannot_run_stops_with_one_sentence_and_writes_nothing(self):
        status, out, err = self.run_reader("--reader", "no-such-reader", "--out", self.tmp)
        self.assertEqual((status, out), (2, ""))
        self.assertTrue(err.startswith("readers_run.py: give --reader (one of: csvkit, csvkit-text, "), err)
        readers_run.READERS["ghost"] = lambda text: (readers_run.package("no-such-package-for-this-test"), None)
        try:
            status, out, err = self.run_reader("--reader", "ghost", "--out", self.tmp)
        finally:
            del readers_run.READERS["ghost"]
        self.assertEqual((status, out), (2, ""))
        self.assertEqual(err, "readers_run.py: ghost cannot run: the Python package no-such-package-for-this-test is not installed for this Python\n")
        self.assertEqual(os.listdir(self.tmp), [])

    def test_an_export_from_an_earlier_run_does_not_stand_for_a_file_this_run_could_not_write(self):
        def broken(text):
            def go(src, dst):
                raise SystemExit("readers_run.py: stopped for this test")
            return "broken 0", go
        left = [os.path.join(self.tmp, "v1", "claims.csv"), os.path.join(self.tmp, "v2", "evidence.csv"), os.path.join(self.tmp, "reader.txt")]
        for path in left:   # the first file, a later one, and the line that says what ran
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w", encoding="utf-8") as f:
                f.write("left by an earlier run\n")
        readers_run.READERS["broken"] = broken
        here = os.getcwd()
        try:
            with self.assertRaises(SystemExit):
                self.run_reader("--reader", "broken", "--out", self.tmp)
        finally:
            del readers_run.READERS["broken"]
        self.assertEqual(os.getcwd(), here)
        self.assertEqual([path for path in left if os.path.exists(path)], [])

if __name__ == "__main__":
    unittest.main()
