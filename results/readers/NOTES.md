# Eleven readers, run on 21 December 2026

Each reader read the six snapshot files and wrote them out again with the same tool, through `adapters/readers_run.py`, on macOS (arm64) with Python 3.13.13. `versions.txt` holds the line each run printed. The eight Python packages were each the newest release on PyPI that day. SQLite and LibreOffice were the copies installed on the machine. Each report is the checker's reading of one export. The reports were made again later that day from the same exports, after the checker began to hold a link to the id the export gives its claim: no case changed.

A plain name (`report-pandas.json`) is the reader with nothing set: no option that changes how a cell is read. A name that ends in `-text` is the same reader told to keep every cell as text, and its report says so in `tool_version`. C07 and C08 are `not_evaluated` in every run: these readers keep no history, so there is no difference to compare and nothing to merge.

## None of this is a fault in the reader

Each reader does what its documentation says. With nothing set it guesses a type for every column, and some also read words like `NA` as a missing value. A column that runs from `00001` to `00014` looks like whole numbers, and a guess is all the reader has. These runs show what the guess does to a table of claims, and which option turns it off.

## With nothing set

| Reader | What came back changed |
|---|---|
| Python's `csv` module | Nothing. The bytes are the same |
| DuckDB 2.0.1 | Nothing. The bytes are the same. It read `claim_id` and `supersedes` as text and the three date columns as dates |
| SQLite 3.51.0, `.import --csv` | No cell. The bytes differ in line ends and in which cells are quoted |
| Arrow (pyarrow 27.0.0), Polars 2.2.0, Frictionless 5.21.0, sqlite-utils 4.4 | The ids: `00007` came back as `7`. Claim 00013's `supersedes` came back as `7` too, so it still names its row |
| csvkit 2.2.0 (`in2csv`) | The ids, and the words `NA` and `null`, which came back empty |
| LibreOffice 26.2.5.2 | The ids, and three values that are text made of digits: `007` came back as `7`, `1.10` as `1.1`, and `9007199254740993` as `9.00719925474099E+015` |
| pandas 3.1.2 | The ids; `NA` and `null`, which came back empty; and claim 00013's `supersedes`, which came back as `7.0` while the claim it names has the id `7` |
| Hugging Face `datasets` 5.2.0 | The same three as pandas. Its CSV loader reads the file with pandas |

In every one of these runs the checker found each claim by the number its id had become, and the cases that read the rest of the row passed on what was there: C02, C03, C04 and C05 passed in all of them.

## Told to keep every cell as text

Nine readers have such an option, and with it all nine cases came back in each. `README.md` lists what was set, reader by reader. The `csv` module and SQLite's `.import` read every cell as text as they come.

## To run one again

```
python3 adapters/readers_run.py --reader pandas --out out-pandas &&
python3 check.py --candidate out-pandas --tool pandas \
    --tool-version "$(cut -d' ' -f2 out-pandas/reader.txt)" -o report-pandas.json
```

`out-pandas` must not already hold an export: the adapter replaces none, and stops with one sentence if it finds one. It installs nothing. With uv, one run with a pinned version and no install is:

```
uv run --no-project --python 3.13 --with pandas==3.1.2 python adapters/readers_run.py --reader pandas --out out-pandas
```
