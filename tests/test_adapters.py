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

    def tree(self, top=None):
        """Every file and folder under the folder, with each file's bytes."""
        top, found = top or self.tmp, {}
        for folder, folders, files in os.walk(top):
            for name in folders:
                found[os.path.relpath(os.path.join(folder, name), top)] = None
            for name in files:
                with open(os.path.join(folder, name), "rb") as f:
                    found[os.path.relpath(os.path.join(folder, name), top)] = f.read()
        return found

    def with_reader(self, name, reader, *args):
        readers_run.READERS[name] = reader
        try:
            return self.run_reader("--reader", name, *args)
        finally:
            del readers_run.READERS[name]

    @staticmethod
    def ghost(text):   # a reader whose package is not installed
        return readers_run.package("no-such-package-for-this-test"), None

    def held(self, first, more):
        return ("readers_run.py: --out %s already holds an export (%s%s); nothing was changed: give a folder with no export in it\n"
                % (self.tmp, first, " and %d more" % more if more else ""))

    def test_a_folder_that_holds_an_export_is_refused_and_left_as_it_was(self):
        # Whichever reader is asked for next, the export in the folder stays, with the line that says what made it.
        status, out, err = self.run_reader("--reader", "python-csv", "--out", self.tmp)
        self.assertEqual((status, err), (0, ""))
        before = self.tree()
        self.assertEqual(len([k for k, v in before.items() if v is not None]), 7)
        first = os.path.join("v1", "claims.csv")
        self.assertEqual(self.run_reader("--reader", "python-csv", "--out", self.tmp), (2, "", self.held(first, 6)))
        self.assertEqual(self.with_reader("ghost", self.ghost, "--out", self.tmp), (2, "", self.held(first, 6)))
        status, out, err = self.run_reader("--reader", "panda", "--out", self.tmp)   # a name it does not know
        self.assertEqual((status, out), (2, ""))
        self.assertTrue(err.startswith("readers_run.py: give --reader (one of: "), err)
        self.assertEqual(self.tree(), before)

    def test_files_the_adapter_did_not_write_are_never_removed(self):
        # An export another adapter made has the same six file names and no reader.txt.
        for snap in ("v1", "v2"):
            shutil.copytree(os.path.join(SNAPSHOTS, snap), os.path.join(self.tmp, snap))
        before = self.tree()
        first = os.path.join("v1", "claims.csv")
        self.assertEqual(self.with_reader("ghost", self.ghost, "--out", self.tmp), (2, "", self.held(first, 5)))
        self.assertEqual(self.run_reader("--reader", "python-csv", "--out", self.tmp), (2, "", self.held(first, 5)))
        self.assertEqual(self.tree(), before)
        # A reader.txt somebody wrote by hand, and nothing else.
        shutil.rmtree(self.tmp)
        os.mkdir(self.tmp)
        with open(os.path.join(self.tmp, "reader.txt"), "w", encoding="utf-8") as f:
            f.write("my own note\n")
        before = self.tree()
        self.assertEqual(self.with_reader("ghost", self.ghost, "--out", self.tmp), (2, "", self.held("reader.txt", 0)))
        self.assertEqual(self.run_reader("--reader", "python-csv", "--out", self.tmp), (2, "", self.held("reader.txt", 0)))
        self.assertEqual(self.tree(), before)

    def test_other_files_in_the_folder_stay_where_they_are(self):
        os.mkdir(os.path.join(self.tmp, "v1"))
        for name in ("notes.txt", os.path.join("v1", "extra.csv")):
            with open(os.path.join(self.tmp, name), "w", encoding="utf-8") as f:
                f.write("not this adapter's\n")
        before = self.tree()
        status, out, err = self.run_reader("--reader", "python-csv", "--out", self.tmp)
        self.assertEqual((status, err), (0, ""))
        after = self.tree()
        self.assertEqual({k: v for k, v in after.items() if k in before}, before)
        self.assertEqual(len(after) - len(before), 1 + 6 + 1)   # v2, six tables, reader.txt
        self.assertEqual(sorted(k[:3] for k, v in check.run(self.tmp).items() if v["status"] != "pass"), ["C07", "C08"])

    def test_a_run_that_cannot_finish_leaves_the_folder_as_it_found_it(self):
        def stops_at(n, error):
            def reader(text):
                calls = []
                def go(src, dst):
                    calls.append(src)
                    if len(calls) == n:
                        raise error
                    shutil.copyfile(src, dst)
                return "broken 0", go
            return reader
        os.mkdir(os.path.join(self.tmp, "v2"))   # a folder that was there before the run stays; one the run made goes
        with open(os.path.join(self.tmp, "notes.txt"), "w", encoding="utf-8") as f:
            f.write("not this adapter's\n")
        before, here = self.tree(), os.getcwd()
        for n in (1, 3, 6):   # the first table, a later one in v1, the last one in v2
            with self.assertRaises(SystemExit):
                self.with_reader("broken", stops_at(n, SystemExit("readers_run.py: stopped for this test")), "--out", self.tmp)
            self.assertEqual((os.getcwd(), self.tree()), (here, before), n)
        status, out, err = self.with_reader("broken", stops_at(4, ImportError("no module named for this test")), "--out", self.tmp)
        self.assertEqual((status, out, err), (2, "", "readers_run.py: broken cannot run: no module named for this test\n"))
        self.assertEqual((os.getcwd(), self.tree()), (here, before))
        new = os.path.join(self.tmp, "not", "there", "yet")   # folders the run had to make
        with self.assertRaises(SystemExit):
            self.with_reader("broken", stops_at(5, SystemExit("readers_run.py: stopped for this test")), "--out", new)
        self.assertEqual(self.tree(), before)

    def test_an_out_that_is_not_a_folder_is_refused(self):
        note = os.path.join(self.tmp, "note.txt")
        with open(note, "w", encoding="utf-8") as f:
            f.write("a file\n")
        os.mkdir(os.path.join(self.tmp, "export"))
        with open(os.path.join(self.tmp, "export", "v1"), "w", encoding="utf-8") as f:
            f.write("a file where a folder would go\n")
        before = self.tree()
        for out, not_a_folder in ((note, note), (os.path.join(note, "sub"), note), (os.path.join(self.tmp, "export"), os.path.join(self.tmp, "export", "v1"))):
            self.assertEqual(self.run_reader("--reader", "python-csv", "--out", out),
                             (2, "", "readers_run.py: --out %s: %s is not a folder; nothing was changed\n" % (out, not_a_folder)))
        self.assertEqual(self.tree(), before)

if __name__ == "__main__":
    unittest.main()
