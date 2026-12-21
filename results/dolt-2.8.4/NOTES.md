# Dolt 2.8.4, run on 18 December 2026

Dolt 2.8.4 was the newest release on the day of the run (published 15 December 2026). The run was on macOS (arm64), with `adapters/dolt_run.py`, once per mode.

Run again on 21 December 2026, when the checker was changed to find a row whose id came back as a number by that number: the same two cases differ, and the stored reports are from that run.

Both modes: 9 cases pass, 2 differ (C05 and C11), case by case the same as Dolt 2.2.3 and 2.6.2. The cause is the one described in `../dolt-2.2.3/NOTES.md`: `dolt table import` drops the leading space of an unquoted CSV field, as its CSV reader is written to do. The schemas Dolt made are the same as in 2.2.3 and 2.6.2.
