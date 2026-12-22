#!/usr/bin/env python3
"""Read the fixture's CSV files with one reader, write them out again with the same tool, and say what ran.

  python3 adapters/readers_run.py --reader NAME --out DIR
  python3 adapters/readers_run.py --list

A plain name is the reader as it comes: no option that changes how a cell is read. A name that ends
in -text is the same reader told to keep every cell as text. Each of the six snapshot files is read
and written on its own. Writes DIR/v1, DIR/v2 and DIR/reader.txt (one line: what ran, with versions).
Works on temporary copies of the snapshots. Installs nothing: when a reader's package or program is
missing it stops with one sentence and status 2. DIR must not already hold an export: when reader.txt
or one of the six CSV files is there, it stops with one sentence and status 2 and changes nothing.
It reads all six files before it writes any, and it makes each file only where nothing is. It has
no step that replaces or removes a file in DIR. reader.txt is the last file it makes: a run that is
stopped before it has finished leaves the files it had made, the last of them possibly cut short.
A run that stops while it writes, and that leaves a file in DIR or met one there that it did not make,
ends its sentence with "retry with a new --out folder": the next run in DIR would be refused.
"""
import argparse, csv, os, platform, shutil, subprocess, sys, tempfile
from importlib import metadata

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SNAPS = ("v1", "v2")
TABLES = ("claims", "evidence", "claim_evidence")


class Missing(Exception):
    """A package or a program this reader needs is not there."""


def package(name):
    try:
        return "%s %s" % (name, metadata.version(name))
    except metadata.PackageNotFoundError:
        raise Missing("the Python package %s is not installed for this Python" % name)


def program(name):
    path = shutil.which(name)
    if not path:
        raise Missing("the program %s is not on PATH" % name)
    return path


def run(args, cwd, stdout=None):
    try:
        done = subprocess.run(args, cwd=cwd, stdout=stdout or subprocess.PIPE, stderr=subprocess.PIPE, timeout=300)
    except subprocess.TimeoutExpired:
        raise SystemExit("readers_run.py: %s did not finish in five minutes" % args[0])
    if done.returncode:
        raise SystemExit("readers_run.py: %s failed (%d): %s" % (args[0], done.returncode, done.stderr.decode("utf-8", "replace")[:600]))
    return done.stdout.decode("utf-8", "replace") if stdout is None else ""


def columns(src):
    with open(src, newline="", encoding="utf-8") as f:
        return next(csv.reader(f))


# Each reader is (what ran, with versions) and a function that reads SRC and writes DST.
# SRC and DST are in.csv and out.csv in an empty temporary folder, which is also the working folder.

def python_csv(text):
    def go(src, dst):
        with open(src, newline="", encoding="utf-8") as f, open(dst, "w", newline="", encoding="utf-8") as g:
            csv.writer(g, lineterminator="\n").writerows(csv.reader(f))
    return "Python csv module", go


def pandas(text):
    version = package("pandas")
    def go(src, dst):
        import pandas as pd
        frame = pd.read_csv(src, dtype=str, keep_default_na=False) if text else pd.read_csv(src)
        frame.to_csv(dst, index=False)
    return version, go


def pyarrow(text):
    version = package("pyarrow")
    def go(src, dst):
        import pyarrow as pa
        from pyarrow import csv as pc
        options = pc.ConvertOptions(column_types={c: pa.string() for c in columns(src)}) if text else None
        pc.write_csv(pc.read_csv(src, convert_options=options), dst)
    return version, go


def polars(text):
    version = package("polars")
    def go(src, dst):
        import polars as pl
        (pl.read_csv(src, infer_schema=False) if text else pl.read_csv(src)).write_csv(dst)
    return version, go


def duckdb(text):
    version = package("duckdb")
    def go(src, dst):
        import duckdb as db
        reader = "read_csv('in.csv', all_varchar = true)" if text else "read_csv('in.csv')"
        db.connect(":memory:").execute("COPY (SELECT * FROM %s) TO 'out.csv' (HEADER, DELIMITER ',')" % reader)
    return version, go


def sqlite(text):
    exe = program("sqlite3")
    version = "sqlite3 " + run([exe, "--version"], None).split()[0]
    def go(src, dst):
        run([exe, ":memory:", "-cmd", ".import --csv in.csv t", "-cmd", ".headers on", "-cmd", ".mode csv",
             "-cmd", ".once out.csv", "select * from t;"], os.path.dirname(src))
    return version, go


def csvkit(text):
    version = "%s with %s" % (package("csvkit"), package("agate"))
    def go(src, dst):
        with open(dst, "wb") as g:
            run([sys.executable, "-m", "csvkit.utilities.in2csv"] + (["--no-inference", "--blanks"] if text else []) + ["in.csv"],
                os.path.dirname(src), stdout=g)
    return version, go


def sqlite_utils(text):
    version = package("sqlite-utils")
    def go(src, dst):
        folder = os.path.dirname(src)
        run([sys.executable, "-m", "sqlite_utils", "insert", "t.db", "t", "in.csv", "--csv"] + (["--no-detect-types"] if text else []), folder)
        with open(dst, "wb") as g:
            run([sys.executable, "-m", "sqlite_utils", "rows", "t.db", "t", "--csv"], folder, stdout=g)
    return version, go


def datasets(text):
    version = "%s with %s and %s" % (package("datasets"), package("pandas"), package("pyarrow"))
    def go(src, dst):
        os.environ.setdefault("HF_HUB_OFFLINE", "1")   # the CSV loader is in the package: nothing is fetched
        os.environ.setdefault("HF_HUB_DISABLE_TELEMETRY", "1")
        from datasets import Features, Value, load_dataset
        more = {"features": Features({c: Value("string") for c in columns(src)}), "keep_default_na": False} if text else {}
        load_dataset("csv", data_files=src, split="train", cache_dir=os.path.join(os.path.dirname(src), "cache"), **more).to_csv(dst)
    return version, go


def frictionless(text):
    version = package("frictionless")
    def go(src, dst):
        from frictionless import Detector, Resource
        resource = Resource(path="in.csv", detector=Detector(field_type="string")) if text else Resource(path="in.csv")
        resource.write("out.csv")
    return version, go


def libreoffice(text):
    exe = program("soffice")
    version = " ".join(run([exe, "--version"], None).split()[:2])
    def go(src, dst):
        folder = os.path.dirname(src)
        # comma, double quote, UTF-8, from the first row; -text adds "text" as the format of every column
        opened = "44,34,76,1" + ("," + "/".join("%d/2" % n for n in range(1, len(columns(src)) + 1)) if text else "")
        run([exe, "--headless", "-env:UserInstallation=file://" + os.path.join(folder, "profile").replace(os.sep, "/"),
             "--infilter=Text - txt - csv (StarCalc):" + opened, "--convert-to", "csv:Text - txt - csv (StarCalc):44,34,76,1",
             "--outdir", "saved", "in.csv"], folder)
        shutil.move(os.path.join(folder, "saved", "in.csv"), dst)
    return version, go


READERS = {"python-csv": python_csv, "pandas": pandas, "pyarrow": pyarrow, "polars": polars, "duckdb": duckdb,
           "sqlite": sqlite, "csvkit": csvkit, "sqlite-utils": sqlite_utils, "datasets": datasets,
           "frictionless": frictionless, "libreoffice": libreoffice}
TEXT = ("pandas", "pyarrow", "polars", "duckdb", "csvkit", "sqlite-utils", "datasets", "frictionless", "libreoffice")   # those with a -text form


def names():
    return sorted(list(READERS) + [name + "-text" for name in TEXT])


def main(argv=None):
    ap = argparse.ArgumentParser(description="Read the fixture's CSV files with one reader and write them out again.")
    ap.add_argument("--reader", help="one of: " + ", ".join(names()))
    ap.add_argument("--out")
    ap.add_argument("--list", action="store_true", help="print the reader names and stop")
    a = ap.parse_args(argv)
    if a.list:
        print("\n".join(names()))
        return 0
    if not a.reader or not a.out or a.reader not in names():
        sys.stderr.write("readers_run.py: give --reader (one of: %s) and --out DIR\n" % ", ".join(names()))
        return 2
    out = os.path.abspath(a.out)
    for snap in SNAPS:   # before anything is written
        for table in TABLES:
            source, path = (os.path.join(d, snap, table + ".csv") for d in (os.path.join(ROOT, "fixture", "snapshots"), out))
            if os.path.exists(path) and os.path.samefile(path, source):
                sys.stderr.write("readers_run.py: --out %s holds the fixture's own files; choose another folder\n" % a.out)
                return 2
    # Nothing in DIR is ever replaced or removed. The six files are read first, in temporary folders.
    # Only then is each file made in DIR, and only where nothing is: a file another run put there in
    # the meantime stops this run, and what this run had written by then stays.
    nearest = out
    while not os.path.lexists(nearest) and os.path.dirname(nearest) != nearest:
        nearest = os.path.dirname(nearest)
    folders = [os.path.join(out, snap) for snap in SNAPS]
    for path in [nearest] + folders:
        if os.path.lexists(path) and not os.path.isdir(path):
            sys.stderr.write("readers_run.py: --out %s: %s is not a folder; nothing was changed\n" % (a.out, path))
            return 2
    if all(os.path.isdir(path) for path in folders) and os.path.samefile(*folders):
        sys.stderr.write("readers_run.py: --out %s: %s and %s there are one folder; nothing was changed\n" % ((a.out,) + SNAPS))
        return 2
    files = [os.path.join(out, snap, table + ".csv") for snap in SNAPS for table in TABLES] + [os.path.join(out, "reader.txt")]
    held = [os.path.relpath(path, out) for path in files if os.path.lexists(path)]
    if held:
        sys.stderr.write("readers_run.py: --out %s already holds an export (%s%s); nothing was changed: give a folder with no export in it\n"
                         % (a.out, held[0], " and %d more" % (len(held) - 1) if held[1:] else ""))
        return 2
    text = a.reader.endswith("-text")
    try:
        version, go = READERS[a.reader[:-5] if text else a.reader](text)
    except Missing as e:
        sys.stderr.write("readers_run.py: %s cannot run: %s\n" % (a.reader, e))
        return 2
    here = os.getcwd()
    read = []   # what the reader gave back for each of the six files, as bytes
    try:
        for snap in SNAPS:
            for table in TABLES:
                tmp = tempfile.mkdtemp(prefix="fixture-reader-")
                try:
                    src, dst = os.path.join(tmp, "in.csv"), os.path.join(tmp, "out.csv")
                    shutil.copyfile(os.path.join(ROOT, "fixture", "snapshots", snap, table + ".csv"), src)
                    os.chdir(tmp)
                    go(src, dst)
                    with open(dst, "rb") as f:
                        read.append(f.read())
                finally:
                    os.chdir(here)
                    shutil.rmtree(tmp, ignore_errors=True)   # this run's own temporary folder
    except ImportError as e:
        sys.stderr.write("readers_run.py: %s cannot run: %s\n" % (a.reader, e))
        return 2
    line = "%s%s (Python %s)" % (version, ", every cell kept as text" if text else "", platform.python_version())
    read.append((line + os.linesep).encode("utf-8"))
    made = []     # the files this run has finished, in the order of FILES
    mine = None   # the file this run is making
    try:
        for path, data in zip(files, read):
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "xb") as f:   # "x": make the file only if nothing is there
                mine = path
                f.write(data)
            made.append(path)
    except BaseException as e:
        if len(made) == len(files):   # stopped after the seventh file was finished
            raise
        path = files[len(made)]
        name, there = os.path.relpath(path, out), os.path.lexists(path)
        theirs = there and mine != path and isinstance(e, OSError)   # a file is there and this run did not make it
        if made or (there and not theirs):
            left = "%s and removed nothing%s" % (
                "this run left the %d of its 7 files it had finished (%s)" % (len(made), ", ".join(os.path.relpath(p, out) for p in made))
                if made else "this run finished none of its 7 files",
                "; %s is there and may be cut short" % name if there and not theirs else "")
        else:
            left = "this run wrote no file"
        if made or there:   # one of the seven files is in DIR now, so the next run there would be refused
            left += "; retry with a new --out folder"
        if theirs:
            sys.stderr.write("readers_run.py: --out %s: %s was put there after this run began and was not replaced; %s\n" % (a.out, name, left))
            return 2
        if isinstance(e, OSError):
            sys.stderr.write("readers_run.py: --out %s: could not write %s (%s); %s\n" % (a.out, name, e.strerror or e, left))
            return 2
        sys.stderr.write("readers_run.py: --out %s: stopped while writing %s; %s\n" % (a.out, name, left))
        raise
    print("readers_run.py: %s: wrote v1/, v2/ and reader.txt to %s" % (line, out))
    return 0

if __name__ == "__main__":
    sys.exit(main())
