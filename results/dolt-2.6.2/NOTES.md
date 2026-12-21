# Dolt 2.6.2, run on 18 December 2026

A second run that day used the checker that reads v2 as well as v1 wherever a case's rows are in both. A third, on 21 December 2026, used the checker as changed that day, which finds a row whose id came back as a number by that number. The same two cases differed each time, and the stored reports are from the third run.

Both modes: 9 cases pass, 2 differ (C05 and C11), case by case the same as Dolt 2.2.3. The cause is the one described in `../dolt-2.2.3/NOTES.md`: `dolt table import` drops the leading space of an unquoted CSV field, as its CSV reader is written to do. The schemas Dolt made are the same as in 2.2.3.
