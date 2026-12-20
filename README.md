# evidence-fixture

A small, invented data set for finding out what a data tool keeps and what it loses when the data is a set of claims with their sources.

Every row is made up. No row describes a real place, law or source.

## What it is for

If you publish facts with sources, your data has a few cases that tools often change without saying so: an id like `00042` that becomes the number 42, a value that is unknown and one that does not apply both turning into the same empty cell, a quotation that loses its line break. This fixture holds each of those cases once. Load it into your tool, export it again, and the checker tells you which cases came back unchanged.

## What is in it

Three tables, as CSV, in two snapshots (`fixture/snapshots/v1` and `v2`):

- `claims.csv`: one row per claim. An id that is text, a value, a state (`known`, `unknown`, `not_applicable`), the date the fact took effect, the date it was last checked, and which earlier claim it replaces.
- `evidence.csv`: one row per source passage, with the quoted words.
- `claim_evidence.csv`: which evidence belongs to which claim, and in what role.

Also `fixture/edits/`, two edits of the first snapshot that change the same cell in different ways, and `fixture/expected.json`, which holds a checksum for each of the six snapshot files (the two edits have none), the expected difference between the two snapshots, and the expected conflict.

## The cases

| Case | What must survive | What the checker reads |
|---|---|---|
| C01 | Text ids keep their leading zeros | The set of `claim_id` values in `claims` and in `claim_evidence`, in both snapshots, compared both ways |
| C02 | Known, unknown and not applicable stay three different things | `value_state` of every claim, and `value` of claims 00002 and 00003, in both snapshots; `value` of claim 00014, in v2, where it is added |
| C03 | The date a fact took effect and the date it was checked stay two fields, unchanged | `effective_date` and `verified_date` of every claim, in both snapshots |
| C04 | A claim keeps all of its evidence rows | The links of claim 00006 (both snapshots) and 00013 (v2 only), with their roles |
| C05 | Quoted text keeps its commas, line breaks, quotation marks, tabs, and leading and trailing spaces | `quoted_text` of every evidence row, in both snapshots |
| C06 | A correction keeps the record it replaced | In v2: `status` of claims 00007 and 00013, `supersedes` of 00013, `value` of 00007 |
| C07 | The difference between the two snapshots is the expected one | The file given to `--diff` |
| C08 | Two edits to the same cell are reported as a conflict, at that cell | The file given to `--conflicts` |
| C09 | The words `NA` and `null`, when they are the value, are not turned into missing values | `value` of claims 00011 and 00012, in both snapshots |
| C10 | `007`, `1.10` and `9007199254740993` stay exactly as written | `value` of claims 00008, 00009 and 00010, in both snapshots |
| C11 | Everything, cell by cell, in both snapshots | Every cell of the three tables, in both snapshots |

Rows are found by their key (`claim_id`, `evidence_id`, or both for a link), not by their place in the file. Claims 00013 and 00014 are only in v2, so they are read there alone.

## Use

Needs Python 3.9 or later and nothing else. The tests pass on Python 3.9, 3.12, 3.13 and 3.14 on macOS, on Python 3.9, 3.12 and 3.14 on Linux and on Python 3.14 on Windows; GitHub runs them on all three at every push (`.github/workflows/tests.yml`). On Windows nothing beyond the tests has been tried.

Clone this repository and run these from its folder:

```
python3 fixture/build.py                      # writes the snapshots again; the bytes do not change
python3 -m unittest discover -s tests         # 27 tests
python3 check.py --candidate DIR --tool NAME --tool-version V [-o report.json] [--strict]
```

`DIR` holds `v1/` and `v2/`, each with the three CSV files as your tool exported them. The report goes to standard output, or to the file `-o` names.

C07 and C08 need two more files from your tool. Without them those two cases end as `not_evaluated`.

- `--diff diff.json`: what changed between the two snapshots, in the shape of `diff_v1_to_v2` in `fixture/expected.json`. For each table, the keys of the rows `added`, `removed` and `changed`; a two-column key is written `00006|E-0004`.
- `--conflicts conflicts.json`: the cells your tool reported in conflict after merging the two files in `fixture/edits/`, as a list: `[{"table": "claims", "claim_id": "00005", "column": "value"}]`.

## The report

One JSON object, `report_schema` 1.0. Every case ends as `pass`, `fail` or `not_evaluated`, with a reason code and a line of detail. `not_evaluated` is never counted as a pass: a case your run did not exercise is reported as not exercised.

| Reason | Status | Case | Meaning |
|---|---|---|---|
| `ok` | pass | any | Came back as it went in |
| `id_changed` | fail | C01 | The export has a claim id that the fixture does not: an id was rewritten into a new one, or a row was added. The detail lists every id not in the export and every id not in the fixture |
| `state_lost` | fail | C02 | Known, unknown and not applicable no longer differ |
| `date_changed` | fail | C03 | A date changed |
| `link_lost` | fail | C04 | An evidence row of a claim went missing, or changed its role |
| `text_changed` | fail | C05 | Quoted text changed |
| `history_lost` | fail | C06 | A correction lost the record it replaced, or that record changed |
| `diff_differs` | fail | C07 | The difference is not the expected one |
| `conflict_not_as_expected` | fail | C08 | The conflict was missed, or reported at the wrong cell |
| `literal_became_missing` | fail | C09 | `NA` or `null` became a missing value |
| `number_reformatted` | fail | C10 | A number written as text was reformatted |
| `header_differs` | fail | C11 | The header row differs in any way: a column missing, renamed, added or moved |
| `content_differs` | fail | C11 | Some cells differ, or a row is missing or added |
| `row_missing` | fail | C01, C02, C03, C05, C09, C10 | A row the case reads is not in the export under its key. In C01: claim ids are missing from the export and it has none the fixture lacks. C04 and C06 report a missing row as `link_lost` and `history_lost` |
| `column_missing` | fail | C02 to C06, C09, C10 | A column the case reads, other than a key, is not in the export (C11 reports this as `header_differs`) |
| `table_malformed` | fail | every case that reads the table, so never C07 or C08 | A table cannot be read row by row: it is not UTF-8 text, it cannot be parsed as CSV, it is empty, a row has more or fewer cells than the header, a key column is missing, or a key appears twice. The detail names the file, and the row when a row has the wrong number of cells or repeats a key. Reading stops at the first malformed file, and it is reported even when another file the case reads is missing |
| `file_missing` | not_evaluated | every case that reads the file, so never C07 or C08 | An exported file is not in `DIR`, and no file the case reads is malformed |
| `no_diff_supplied`, `no_conflict_report_supplied` | not_evaluated | C07, C08 | `--diff` or `--conflicts` was not given |

Exit status:

| Status | Meaning |
|---|---|
| 0 | No case failed. Read `counts.not_evaluated` in the report: 0 does not mean every case was exercised. With `--strict`, 0 means every case was exercised and passed. |
| 1 | A case failed (or, with `--strict`, one was not exercised) |
| 2 | The check could not run: `DIR` is not there or holds neither snapshot, or a `--diff` or `--conflicts` file is missing or not JSON. One sentence on standard error says which. |

## An adapter that exists: Dolt

Dolt must be installed and on your PATH ([installation](https://www.dolthub.com/docs/introduction/installation/)). The adapter installs nothing; without Dolt it stops with one sentence and status 2. It stops the same way if `DIR` is the fixture's own folder.

`python3 adapters/dolt_run.py --mode declared|inferred --out DIR` loads both snapshots into a new temporary Dolt repository, commits each, exports them, reads the difference, and merges the two edits. `declared` creates the tables with text columns first. `inferred` lets Dolt choose the column types from the CSV. The temporary repository is deleted afterwards. In `DIR` it writes:

- `v1/` and `v2/`: the three tables as Dolt exported them;
- `diff.json` and `conflicts.json`: for `--diff` and `--conflicts`;
- `clean-merge-notes.json`: the `note` cells of claims `00002` and `00009` after the merge. Each edit changed one of them and only one, so both edits should survive; `clean_merge_cells` in `expected.json` lists them. The checker does not read this file; compare it by eye;
- `dolt-version.txt` and `schema.sql`: the version that ran and the tables it made.

One run, from adapter to report:

```
python3 adapters/dolt_run.py --mode declared --out out-declared
python3 check.py --candidate out-declared --diff out-declared/diff.json --conflicts out-declared/conflicts.json \
    --tool dolt --tool-version "$(cut -d' ' -f3 out-declared/dolt-version.txt)" -o report-declared.json --strict
```

The adapter prints one line when it has written its files. On Dolt 2.2.3, 2.6.2 and 2.8.4 the report ends with status 1: C05 and C11 fail, both from one evidence passage (`E-0008`, in both snapshots) whose leading space Dolt's CSV reader drops on import, as it is written to do. `results/dolt-2.2.3/NOTES.md` explains it.

Results are in `results/`, one folder per version. A result describes one version of one tool on one day, and nothing more.

## Another adapter: Croissant

[Croissant](https://github.com/mlcommons/croissant) is a format for describing a data set so that machine-learning tools can load it, and mlcroissant is that project's Python library. mlcroissant must be installed for the Python that runs the adapter ([package page](https://pypi.org/project/mlcroissant/)); it was tried on Python 3.10, 3.12, 3.13 and 3.14. The adapter installs nothing; without mlcroissant it stops with one sentence and status 2. It stops the same way if `DIR` is the fixture's own folder.

`python3 adapters/croissant_run.py --mode plain|linked --out DIR` describes the six snapshot tables in Croissant 1.1, reads each one back through mlcroissant, and writes it as CSV. `plain` describes the tables with no reference between them. `linked` adds the references the data means: each link names its claim and its evidence, and a claim names the earlier claim it replaces, which is a row of the same table. In `DIR` it writes:

- `v1/` and `v2/`: the tables that could be read. A missing value is written as an empty cell, and a date as `yyyy-MM-dd`;
- `unreadable.json`: the tables that could not be read, with the error. The checker reports the cases that need them as `not_evaluated`;
- `metadata.json`: the Croissant description. Its file addresses start at the root of this repository;
- `mlcroissant-version.txt`: the version that ran.

```
python3 adapters/croissant_run.py --mode plain --out out-plain
python3 check.py --candidate out-plain --tool mlcroissant \
    --tool-version "$(cut -d' ' -f2 out-plain/mlcroissant-version.txt)" -o report-plain.json --strict
```

What came back on mlcroissant 1.1.1, on 20 December 2026:

- **Quoted text came back whole** (C05), in both modes.
- **Ids lost their zeros** in `plain`: `00001` became `1`. The checker finds rows by their id, so this one change fails eight cases. Another user had already [reported it](https://github.com/mlcommons/croissant/issues/1068), and [their fix](https://github.com/mlcommons/croissant/pull/1069) was approved and still open; with it, only C09 and C11 fail.
- **The words `NA` and `null` came back empty** in `plain`. That is why C09 and C11 still fail with the fix.
- **A correction that names a row of its own table stopped the reading** in `linked`: four of the six tables could not be read, so the eight cases that need them are `not_evaluated`. A small example is in [a comment from this account on the project's issue 904](https://github.com/mlcommons/croissant/issues/904#issuecomment-7884017200).

C07 and C08 are `not_evaluated` in both modes: the adapter writes no difference and no conflict report. `results/mlcroissant-1.1.1/NOTES.md` has the detail and the other versions tried.

## Limits

- It is a fixture, not a benchmark. It has 14 claims. Passing it shows that these cases survived, not that a tool is correct.
- CSV has no way to say "missing" apart from an empty cell. The fixture puts the difference in a column of its own (`value_state`) for that reason.
- The checker compares cell contents. It records, but does not fail, a file whose bytes differ only in quoting, row order or line ends.
- A table with a key that appears twice, or a row with more or fewer cells than its header, fails every case that reads it as `table_malformed`: matching rows by key would otherwise keep one copy and drop the rest without a word.
- Rows are matched by their key. An id rewritten into one the fixture does not have (`00007` becoming `7`) fails C01 as `id_changed`, C11 as `content_differs`, and each other case that reads that row with its reason for a missing row: `row_missing`, or `link_lost` in C04 and `history_lost` in C06.
- C01 compares sets of ids. A link moved between two claims that each still have a link afterwards leaves both sets as they were, so C01 passes; C11 reports it as `content_differs`, and C04 as `link_lost` when the link is one it reads.

## Licence

MIT. See `LICENSE`.

Andrew Steven Pierce orchestrates the AI agents that found and drafted this, and is accountable for them.
