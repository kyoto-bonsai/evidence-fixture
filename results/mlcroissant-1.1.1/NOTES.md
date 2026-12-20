# mlcroissant 1.1.1, run on 20 December 2026

mlcroissant 1.1.1 was the newest release on the day of the run (published 5 October 2026). The run was on macOS (arm64) with Python 3.13.13 and pandas 3.1.2, with `adapters/croissant_run.py`, once per mode. The description is Croissant 1.1. It loads with one warning, that `version` is recommended: the fixture has no version number.

## `plain`: 1 case passes, 8 fail, 2 are not evaluated

The eight failures have two causes.

1. **Ids are read as numbers.** Every `claim_id` loses its zeros (`00001` comes back as `1`), and claim 00013's `supersedes` comes back as `7.0` where the file has `00007`. The description gives both columns the type text. The checker finds rows by their id, so C01, C02, C03, C04, C06, C09, C10 and C11 all fail from this alone. Another user reported it, with a fix: [issue 1068](https://github.com/mlcommons/croissant/issues/1068) and [pull request 1069](https://github.com/mlcommons/croissant/pull/1069), approved and still open on the day of the run.
2. **The words `NA` and `null` come back empty** (claims 00011 and 00012, both snapshots). The report shows C09 as `row_missing` because of the first cause. To see the second, open the exported `claims.csv`: rows `11` and `12` are `known` with nothing in `value`.

Every other cell came back as it went in. With the zeros of `claim_id` put back by hand in the export, only three cases fail: C06 (the `7.0`), C09 (`NA` and `null`) and C11 (both). C05 passes as it is: every quoted passage is whole.

## `linked`: 1 case passes, 10 are not evaluated (8 for a table that could not be read, and C07 and C08)

`supersedes` refers to `claim_id` in the same table. The description loads, and then four of the six tables cannot be read: both `claims` and both `claim_evidence`, each with "Graph contains a cycle or graph changed during iteration" (`unreadable-linked.json`). The two `evidence` tables are read, and C05 passes.

The Croissant 1.1 specification describes a reference as pointing to a field of another record set, so a reference inside one table may be outside what it means to cover. A small example is in [a comment on issue 904](https://github.com/mlcommons/croissant/issues/904#issuecomment-7884017200).

That comment gives a way round, a second record set that holds only the ids. It works for the example there. On this fixture it removes the cycle error and is not enough on 1.1.1: the same four tables then fail because the join compares `supersedes`, read as numbers, with ids read as text. With pull request 1069 the two v2 tables are read, and the two v1 tables still fail in that join; in v1 `supersedes` is empty in every row. This was tried with a changed copy of the description that is not in this repository.

## Also tried, the same day

| Version | `plain` | `linked` |
|---|---|---|
| 1.1.1 with pandas 2.3.3 (Python 3.10 and 3.12) and pandas 3.0.2 (Python 3.14) | The same | The same |
| 1.1.0 | The same | The same |
| The project's main branch at 4a987a4 | The same | The same |
| Pull request 1069 at 7302281 | The ids come back whole. Only C09 and C11 fail, both from `NA` and `null` | The same |
