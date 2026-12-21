#!/usr/bin/env python3
"""Print the table of results that README.md shows, from the stored reports.

  python3 results/table.py

A cell is a tick where the case passed, one word for the report's reason where it failed, and
"not read" where a table the case needs could not be read. The last column is the same tool told
to keep every cell as text: a tick when no case failed, "the same" when the same cases failed,
otherwise the cases that failed; or the words that say why there is no such run.
tests/test_results.py holds README.md to this output.
"""
import json, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
SHOWN = (("C01", "C01 ids"), ("C05", "C05 quoted text"), ("C06", "C06 correction"), ("C09", "C09 `NA`, `null`"),
         ("C10", "C10 `007`, `1.10`"), ("C11", "C11 every cell"))
WORDS = {"ok": "\u2713", "id_changed": "changed", "text_changed": "changed", "history_lost": "broken",
         "literal_became_missing": "emptied", "number_reformatted": "rewritten", "content_differs": "no",
         "file_missing": "not read"}
ROWS = (   # label ({} is the version in the report); the report as the tool comes; the report told to keep text, or words for why there is none
    ("Python {} `csv` module", "readers/report-python-csv.json", "already text"),
    ("DuckDB {}", "readers/report-duckdb.json", "readers/report-duckdb-text.json"),
    ("SQLite {}, `.import`", "readers/report-sqlite.json", "already text"),
    ("Dolt {}", "dolt-2.8.6/report-inferred.json", "dolt-2.8.6/report-declared.json"),
    ("Arrow (pyarrow {})", "readers/report-pyarrow.json", "readers/report-pyarrow-text.json"),
    ("Polars {}", "readers/report-polars.json", "readers/report-polars-text.json"),
    ("Frictionless {}", "readers/report-frictionless.json", "readers/report-frictionless-text.json"),
    ("sqlite-utils {}", "readers/report-sqlite-utils.json", "readers/report-sqlite-utils-text.json"),
    ("csvkit {}", "readers/report-csvkit.json", "readers/report-csvkit-text.json"),
    ("LibreOffice {}", "readers/report-libreoffice.json", "readers/report-libreoffice-text.json"),
    ("pandas {}", "readers/report-pandas.json", "readers/report-pandas-text.json"),
    ("Hugging Face `datasets` {}", "readers/report-datasets.json", "readers/report-datasets-text.json"),
    ("mlcroissant {}", "mlcroissant-1.1.1/report-plain.json", "already told"),
    ("mlcroissant {}, with the correction as a reference", "mlcroissant-1.1.1/report-linked.json", "already told"),
)


def reports(row):
    """The stored reports one row of the table is drawn from."""
    return [table_report for table_report in row[1:] if table_report.endswith(".json")]


def report(path):
    with open(os.path.join(HERE, *path.split("/")), encoding="utf-8") as f:
        return json.load(f)


def case(rep, name):
    return [v for k, v in rep["cases"].items() if k.startswith(name)][0]


def failed(rep):
    return sorted(k[:3] for k, v in rep["cases"].items() if v["status"] == "fail")


def kept_as_text(rep, text):
    if not text.endswith(".json"):
        return text
    text = report(text)
    if not failed(text):
        return WORDS["ok"]
    return "the same" if failed(text) == failed(rep) else ", ".join(failed(text))


def table():
    lines = ["| Tool, with nothing set | " + " | ".join(title for _, title in SHOWN) + " | Told to keep text |",
             "|---" * (len(SHOWN) + 2) + "|"]
    for label, path, text in ROWS:
        rep = report(path)
        cells = [WORDS[case(rep, name)["reason"]] for name, _ in SHOWN]
        lines.append("| %s | %s | %s |" % (label.format(rep["tool_version"]), " | ".join(cells), kept_as_text(rep, text)))
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    sys.stdout.buffer.write(table().encode("utf-8"))
