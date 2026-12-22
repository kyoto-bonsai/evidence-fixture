"""The adapters, as far as they run with Python alone. Run with: python3 -m unittest discover -s tests"""
import hashlib, io, json, os, platform, shutil, subprocess, sys, tempfile, unittest
from contextlib import redirect_stderr, redirect_stdout
from unittest import mock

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

    @staticmethod
    def copies(seen=None, at=None, then=None):
        """A reader that copies each file. It notes what it is given, and at call number AT it first calls THEN."""
        def reader(text):
            calls = []
            def go(src, dst):
                calls.append(src)
                if seen is not None:
                    seen.append(len(calls))
                if len(calls) == at:
                    then()
                shutil.copyfile(src, dst)
            return "copies 0", go
        return reader

    def test_a_run_that_cannot_finish_leaves_the_folder_as_it_found_it(self):
        def stop(error):
            def then():
                raise error
            return then
        os.mkdir(os.path.join(self.tmp, "v2"))
        with open(os.path.join(self.tmp, "notes.txt"), "w", encoding="utf-8") as f:
            f.write("not this adapter's\n")
        before, here = self.tree(), os.getcwd()
        for n in (1, 3, 6):   # the first table, a later one in v1, the last one in v2
            for error in (SystemExit("readers_run.py: stopped for this test"), KeyboardInterrupt()):
                with self.assertRaises(type(error)):
                    self.with_reader("broken", self.copies(at=n, then=stop(error)), "--out", self.tmp)
                self.assertEqual((os.getcwd(), self.tree()), (here, before), n)
        status, out, err = self.with_reader("broken", self.copies(at=4, then=stop(ImportError("no module named for this test"))), "--out", self.tmp)
        self.assertEqual((status, out, err), (2, "", "readers_run.py: broken cannot run: no module named for this test\n"))
        self.assertEqual((os.getcwd(), self.tree()), (here, before))
        new = os.path.join(self.tmp, "not", "there", "yet")   # no folder is made for a run that does not finish reading
        with self.assertRaises(SystemExit):
            self.with_reader("broken", self.copies(at=5, then=stop(SystemExit("readers_run.py: stopped for this test"))), "--out", new)
        self.assertEqual(self.tree(), before)

    def test_nothing_is_written_until_all_six_files_are_read(self):
        out, seen, found = os.path.join(self.tmp, "new"), [], []
        status, _, err = self.with_reader("copies", self.copies(seen, at=6, then=lambda: found.append(os.path.lexists(out))), "--out", out)
        self.assertEqual((status, err, seen, found), (0, "", [1, 2, 3, 4, 5, 6], [False]))
        self.assertEqual(len([k for k, v in self.tree(out).items() if v is not None]), 7)

    AGAIN = "; retry with a new --out folder"

    @classmethod
    def left(cls, made, cut=None, theirs=False):
        """How a run that could not finish ends its sentence: what it leaves in the folder, and, when one
        of the seven files is in the folder (its own or, with THEIRS, another run's), what to do next."""
        if not made and not cut:
            return "this run wrote no file" + (cls.AGAIN if theirs else "")
        return "%s and removed nothing%s%s" % (
            "this run left the %d of its 7 files it had finished (%s)" % (len(made), ", ".join(made)) if made else "this run finished none of its 7 files",
            "; %s is there and may be cut short" % cut if cut else "", cls.AGAIN)

    def appeared(self, out, name, made):
        return "readers_run.py: --out %s: %s was put there after this run began and was not replaced; %s\n" % (out, name, self.left(made, theirs=True))

    def test_two_runs_at_once_in_one_folder(self):
        # While one run is still reading, another finishes a whole export in the same folder.
        # The run that comes second to the folder writes nothing, and the finished export stays as it is.
        other = []
        def a_whole_run():
            other.append(self.run_reader("--reader", "python-csv", "--out", self.tmp))
            other.append(self.tree())
        here = os.getcwd()
        got = self.with_reader("slow", self.copies(at=6, then=a_whole_run), "--out", self.tmp)
        self.assertEqual((other[0][0], other[0][2]), (0, ""))
        self.assertEqual(len([k for k, v in other[1].items() if v is not None]), 7)
        self.assertEqual(got, (2, "", self.appeared(self.tmp, os.path.join("v1", "claims.csv"), [])))
        self.assertEqual((os.getcwd(), self.tree()), (here, other[1]))
        with open(os.path.join(self.tmp, "reader.txt"), encoding="utf-8") as f:
            self.assertTrue(f.read().startswith("Python csv module (Python "))

    def test_a_file_that_appears_while_a_run_reads_is_never_replaced(self):
        # Somebody else's file turns up after the first look at the folder. It stays as it is. So do the
        # files this run had made before it met it: the adapter has no step that removes a file.
        names = self.NAMES
        for n, name in enumerate(names):
            out = os.path.join(self.tmp, "run%d" % n)
            def plant():
                os.makedirs(os.path.dirname(os.path.join(out, name)), exist_ok=True)
                with open(os.path.join(out, name), "w", encoding="utf-8") as f:
                    f.write("somebody else's\n")
            got = self.with_reader("slow", self.copies(at=6, then=plant), "--out", out)
            self.assertEqual(got, (2, "", self.appeared(out, name, names[:n])), name)
            tree = self.tree(out)
            self.assertEqual(tree[name], b"somebody else's\n".replace(b"\n", os.linesep.encode()), name)
            self.assertEqual(sorted(k for k, v in tree.items() if v is not None), sorted(names[:n + 1]), name)
            for made in names[:n]:   # what the run did write is the fixture's own bytes
                with open(os.path.join(SNAPSHOTS, made), "rb") as f:
                    self.assertEqual(tree[made], f.read(), made)

    NAMES = [os.path.join(snap, table + ".csv") for snap in ("v1", "v2") for table in ("claims", "evidence", "claim_evidence")] + ["reader.txt"]

    def whole(self, name):
        """What a finished run of the reader 'copies' leaves in the file NAME."""
        if name == "reader.txt":
            return ("copies 0 (Python %s)" % platform.python_version() + os.linesep).encode("utf-8")
        with open(os.path.join(SNAPSHOTS, name), "rb") as f:
            return f.read()

    def test_a_run_stopped_at_any_point_while_it_writes_removes_nothing(self):
        # The run is stopped at each of its seven files in turn, at four moments: before the file is made,
        # when it is made and still empty, when half of it is written, and when it is finished but not yet counted.
        class Stopped:
            def __init__(self, f, half):
                self.f, self.half = f, half
            def __enter__(self):
                return self
            def write(self, data):
                self.f.write(data[:len(data) // 2] if self.half else data)
                if self.half:
                    self.f.close()
                    raise KeyboardInterrupt()
            def __exit__(self, kind, error, trace):
                self.f.close()
                if kind is None:
                    raise KeyboardInterrupt()
                return False
        for n, name in enumerate(self.NAMES):
            for moment in ("before", "empty", "half", "finished"):
                out, made = os.path.join(self.tmp, "run%d%s" % (n, moment)), []
                def opens(path, mode="r", *more, **named):
                    if mode != "xb":
                        return open(path, mode, *more, **named)
                    made.append(path)
                    if len(made) <= n:
                        return open(path, mode)
                    if moment == "before":
                        raise KeyboardInterrupt()
                    f = open(path, mode)
                    if moment == "empty":
                        f.close()
                        raise KeyboardInterrupt()
                    return Stopped(f, moment == "half")
                err = io.StringIO()
                readers_run.READERS["copies"] = self.copies()
                try:
                    with mock.patch.object(readers_run, "open", opens, create=True), redirect_stderr(err), self.assertRaises(KeyboardInterrupt):
                        readers_run.main(["--reader", "copies", "--out", out])
                finally:
                    del readers_run.READERS["copies"]
                want = {made_before: self.whole(made_before) for made_before in self.NAMES[:n]}
                if moment != "before":
                    want[name] = {"empty": b"", "half": self.whole(name)[:len(self.whole(name)) // 2], "finished": self.whole(name)}[moment]
                tree = self.tree(out)
                self.assertEqual({k: v for k, v in tree.items() if v is not None}, want, (name, moment))
                self.assertEqual(err.getvalue(), "readers_run.py: --out %s: stopped while writing %s; %s\n"
                                 % (out, name, self.left(self.NAMES[:n], None if moment == "before" else name)), (name, moment))
                # reader.txt is the last file made: no stopped run leaves it whole beside a file that is not.
                if "reader.txt" in want:
                    self.assertEqual(sorted(want), sorted(self.NAMES))
                    self.assertTrue(all(want[k] == self.whole(k) for k in self.NAMES[:6]))
                # The sentence says to retry with a new folder exactly when the stopped run left a file, which is when the next run there is refused.
                self.assertEqual(err.getvalue().endswith(self.AGAIN + "\n"), bool(want), (name, moment))
                self.assertEqual(err.getvalue().count("\n"), 1, (name, moment))
                # The next run is told the folder holds an export, and changes nothing. A folder the stopped run made no file in is free.
                status, _, said = self.run_reader("--reader", "python-csv", "--out", out)
                if want:
                    self.assertEqual((status, self.tree(out)), (2, tree), (name, moment))
                    self.assertIn("already holds an export (%s" % sorted(want, key=self.NAMES.index)[0], said)
                    self.assertIn("nothing was changed", said)
                else:
                    self.assertEqual((status, said), (0, ""), (name, moment))
                    self.assertEqual(sorted(k for k, v in self.tree(out).items() if v is not None), sorted(self.NAMES))

    def test_a_file_that_cannot_be_finished_is_named(self):
        # The file is made and the write then fails, as on a full disk. The file is this run's and may be cut short, and the sentence says so.
        class Full:
            def __init__(self, f):
                self.f = f
            def __enter__(self):
                return self
            def write(self, data):
                self.f.write(data[:10])
                raise OSError(28, "No space left on device")
            def __exit__(self, kind, error, trace):
                self.f.close()
                return False
        out, made = os.path.join(self.tmp, "new"), []
        def opens(path, mode="r", *more, **named):
            if mode != "xb":
                return open(path, mode, *more, **named)
            made.append(path)
            return Full(open(path, mode)) if len(made) == 3 else open(path, mode)
        with mock.patch.object(readers_run, "open", opens, create=True):
            got = self.with_reader("copies", self.copies(), "--out", out)
        self.assertEqual(got, (2, "", "readers_run.py: --out %s: could not write %s (No space left on device); %s\n"
                               % (out, self.NAMES[2], self.left(self.NAMES[:2], self.NAMES[2]))))
        self.assertEqual({k: v for k, v in self.tree(out).items() if v is not None},
                         {self.NAMES[0]: self.whole(self.NAMES[0]), self.NAMES[1]: self.whole(self.NAMES[1]), self.NAMES[2]: self.whole(self.NAMES[2])[:10]})

    def test_a_folder_that_cannot_be_written_stops_with_one_sentence(self):
        out = os.path.join(self.tmp, "new")
        def makedirs(path, **more):
            raise PermissionError(13, "Permission denied")
        with mock.patch.object(readers_run.os, "makedirs", makedirs):
            got = self.with_reader("copies", self.copies(), "--out", out)
        self.assertEqual(got, (2, "", "readers_run.py: --out %s: could not write %s (Permission denied); this run wrote no file\n" % (out, os.path.join("v1", "claims.csv"))))
        self.assertFalse(os.path.lexists(out))

    def test_runs_started_together_in_one_new_folder(self):
        # Separate processes, started as near to the same moment as the system allows, all given one new folder.
        # Whatever the timing, one of them makes the export and each of the others stops with status 2 and one sentence.
        script = os.path.join(ROOT, "adapters", "readers_run.py")
        alone = os.path.join(self.tmp, "alone")
        subprocess.run([sys.executable, script, "--reader", "python-csv", "--out", alone], stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=True)
        for attempt in range(3):
            out = os.path.join(self.tmp, "together%d" % attempt)
            runs = [subprocess.Popen([sys.executable, script, "--reader", "python-csv", "--out", out],
                                     stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True) for _ in range(4)]
            done = [(run.communicate(), run.returncode) for run in runs]
            self.assertEqual(sorted(status for _, status in done), [0, 2, 2, 2], done)
            for (said, err), status in done:
                if status:
                    self.assertEqual((said, len(err.splitlines())), ("", 1), err)
                    self.assertIn("readers_run.py: --out %s" % out, err)
                else:
                    self.assertEqual(err, "")
            self.assertEqual(self.tree(out), self.tree(alone))

    def test_v1_and_v2_must_be_two_folders(self):
        os.mkdir(os.path.join(self.tmp, "v1"))
        try:
            os.symlink("v1", os.path.join(self.tmp, "v2"), target_is_directory=True)
        except (OSError, NotImplementedError):
            self.skipTest("this system does not let the test make a link to a folder")
        before = self.tree()
        self.assertEqual(self.run_reader("--reader", "python-csv", "--out", self.tmp),
                         (2, "", "readers_run.py: --out %s: v1 and v2 there are one folder; nothing was changed\n" % self.tmp))
        self.assertEqual(self.tree(), before)

    def test_the_adapter_has_no_step_that_removes_or_replaces_a_file(self):
        with open(os.path.join(ROOT, "adapters", "readers_run.py"), encoding="utf-8") as f:
            source = f.read()
        for call in ("os.remove", "os.unlink", "os.rmdir", "os.removedirs", "os.replace", "os.rename", "os.truncate"):
            self.assertNotIn(call, source)
        self.assertEqual(source.count("rmtree("), 1)       # its own temporary folder, made by mkdtemp
        self.assertEqual(source.count('"xb"'), 1)          # the one place a file is made in the folder
        main = source[source.index("def main("):]
        for way in ('"w"', '"wb"', '"a"', '"r+', "copyfile(dst", "shutil.move", "shutil.copy("):
            self.assertNotIn(way, main[main.index("made = []"):], way)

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
