# Dolt 2.6.2, run on 18 December 2026

The stored reports are from a second run that day, with the checker that reads both snapshots in each case.

Both modes: 9 cases pass, 2 differ (C05 and C11), case by case the same as Dolt 2.2.3. The cause is the one described in `../dolt-2.2.3/NOTES.md`: `dolt table import` drops the leading space of an unquoted CSV field, on purpose. The schemas Dolt made are the same as in 2.2.3.
