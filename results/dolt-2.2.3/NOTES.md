# Dolt 2.2.3, run on 16 December 2026

Both modes: 9 cases pass, 2 fail. The two failures are one cause.

**What was seen.** `dolt table import` removed the leading space from an unquoted CSV field and kept its trailing space. The cell ` Record 9007199254740993 ` (one space before, one after) was stored as `Record 9007199254740993 `.

**Narrowed down** in a separate throwaway repository, same version:

| How the value went in | Stored length | First character kept |
|---|---|---|
| Unquoted CSV field with a leading space | 15 of 16 | No |
| Unquoted CSV field with a leading tab | 8 of 9 | No |
| The same text inside double quotes in the CSV | 16 of 16 | Yes |
| An SQL `insert` of the same text | 16 of 16 | Yes |

So the change happens when the CSV is read, only for unquoted fields, and only at the start of the field. Export is not the cause: it writes fields with outer spaces inside quotes.

**Not known.** Whether the newest release behaves the same: this run used the version installed on the machine, 2.2.3, and the newest release on that day was 2.8.4. Whether it is intended. Four searches of the project's issues found no report of it.

**Everything else passed**, including in `inferred` mode: ids kept their leading zeros (the columns were created as text), `NA` and `null` stayed words, the snapshot difference matched, and the two edits to one cell were reported as a conflict at that cell while the two harmless edits merged.
