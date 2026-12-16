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

Also `fixture/edits/`, two edits of the first snapshot that change the same cell in different ways, and `fixture/expected.json`, which holds a checksum for every file, the expected difference between the two snapshots, and the expected conflict.

## The cases

| Case | What must survive |
|---|---|
| C01 | Text ids keep their leading zeros |
| C02 | Known, unknown and not applicable stay three different things |
| C03 | The date a fact took effect and the date it was checked stay two fields, unchanged |
| C04 | A claim keeps all of its evidence rows |
| C05 | Quoted text keeps its commas, line breaks, quotation marks, tabs, and leading and trailing spaces |
| C06 | A correction keeps the record it replaced |
| C07 | The difference between the two snapshots is the expected one |
| C08 | Two edits to the same cell are reported as a conflict, at that cell |
| C09 | The words `NA` and `null`, when they are the value, are not turned into missing values |
| C10 | `007`, `1.10` and `9007199254740993` stay exactly as written |
| C11 | Everything, cell by cell, in both snapshots |

## Use

Needs Python 3.9 or later and nothing else.

```
python3 fixture/build.py                      # writes the snapshots again; the bytes do not change
python3 -m unittest discover -s tests         # 11 tests
python3 check.py --candidate DIR --tool NAME --tool-version V
```

`DIR` holds `v1/` and `v2/`, each with the three CSV files as your tool exported them. For C07 and C08, pass `--diff diff.json` and `--conflicts conflicts.json` in the shape `expected.json` uses.

## The report

One JSON object, `report_schema` 1.0. Every case ends as `pass`, `fail` or `not_evaluated`, with a reason code. `not_evaluated` is never counted as a pass: a case your run did not exercise is reported as not exercised. The command exits with status 1 if any case fails.

## An adapter that exists: Dolt

`python3 adapters/dolt_run.py --mode declared|inferred --out DIR` loads both snapshots into a new temporary Dolt repository, commits each, exports them, reads the difference, and merges the two edits. `declared` creates the tables with text columns first. `inferred` lets Dolt choose the column types from the CSV.

Results from one run are in `results/`. A result describes one version of one tool on one day, and nothing more.

## Limits

- It is a fixture, not a benchmark. It has 14 claims. Passing it shows that these cases survived, not that a tool is correct.
- CSV has no way to say "missing" apart from an empty cell. The fixture puts the difference in a column of its own (`value_state`) for that reason.
- The checker compares cell contents. It records, but does not fail, a file whose bytes differ only in quoting, row order or line ends.

## Licence

MIT. See `LICENSE`.

Andrew Steven Pierce orchestrates the AI agents that drafted this, and is accountable for them.
