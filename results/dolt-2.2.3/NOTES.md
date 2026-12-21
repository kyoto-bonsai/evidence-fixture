# Dolt 2.2.3, run on 16 December 2026

Run again on 18 December 2026, when the checker was changed to read v2 as well as v1 wherever a case's rows are in both, and on 21 December 2026, when it was changed to find a row whose id came back as a number by that number. The same two cases differed for the same cause each time, and the stored reports are from the last run.

Both modes: 9 cases pass, 2 differ. The two differences are one cause, and it is what Dolt's CSV reader is written to do, not a defect (see "What the source says" at the end).

**What was seen.** `dolt table import` removed the leading space from an unquoted CSV field and kept its trailing space. The cell ` Record 9007199254740993 ` (one space before, one after) was stored as `Record 9007199254740993 `.

**Narrowed down** in a separate throwaway repository, same version:

| How the value went in | Stored length | First character kept |
|---|---|---|
| Unquoted CSV field with a leading space | 15 of 16 | No |
| Unquoted CSV field with a leading tab | 8 of 9 | No |
| The same text inside double quotes in the CSV | 16 of 16 | Yes |
| An SQL `insert` of the same text | 16 of 16 | Yes |

So the change happens when the CSV is read, only for unquoted fields, and only at the start of the field. Export is not the cause: Dolt writes a field that starts with a space inside quotes. A trailing space alone is written without quotes (the export has `,entry,Record 9007199254740993 ,2026-01-20`) and survives, because the reader trims only the start. The same cell, evidence `E-0008`, is in both snapshots and loses its leading space in both.

**Later versions.** Dolt 2.6.2 and Dolt 2.8.4, both run on 18 December 2026, give the same result in both modes, case by case (`results/dolt-2.6.2/`, `results/dolt-2.8.4/`). 2.8.4 was the newest release that day. Dolt 2.8.6, the newest release on 21 December 2026, gives the same result again (`results/dolt-2.8.6/`).

**Everything else passed**, including in `inferred` mode: ids kept their leading zeros (the columns were created as text), `NA` and `null` stayed words, the snapshot difference matched, and the two edits to one cell were reported as a conflict at that cell while the two harmless edits merged.

**What the source says** (read 16 December 2026, Dolt main at commit 735b5e38ca; the line was still there on 18 December, at commit 8e1555e1e5, and on 21 December, at commit 8eb1e47715). The CSV reader trims leading whitespace before each field: `go/libraries/doltcore/table/untyped/csv/reader.go`, `rs.line = bytes.TrimLeftFunc(rs.line, unicode.IsSpace)`, in place since the January 2020 rewrite, and its own tests are written `name, Age, Title`. Dolt's CSV writer quotes any field that starts with a space, so a leading space in a file Dolt itself exported survives a second import. Only a file from a writer that leaves a leading space unquoted is affected (Python's `csv.writer` is one). The fixture's two `fail` results for this case are therefore a difference between the fixture's expectation and Dolt's CSV dialect, not a fault in Dolt. The report files keep the word `fail` because that is the checker's fixed vocabulary.
