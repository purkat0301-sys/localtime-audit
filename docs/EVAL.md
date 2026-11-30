# How localtime-audit was measured

Raw output: [eval-output.txt](eval-output.txt). Scripts: [eval/](../eval). They need a Linux box with GNU `date` and `zdump`; section 3 also needs LibreOffice (`soffice`). They are not run in CI (the unit tests are).

Three independent judges for "does this local time exist, does it happen twice":

| judge | how it decides |
|---|---|
| this tool | asks the zone for its UTC offset at 33 UTC instants within 48 hours of the local time, then counts the instants that really display that local time: 0 = gap, 1 = ok, 2+ = fold |
| Python PEP 495 | `fold=0` and `fold=1` offsets for folds; a round trip through UTC for gaps |
| GNU `date` (glibc) | a gap is "invalid date"; a fold is found by probing instants 30 minutes to 24 hours away and seeing whether they print the same local time |
| `zdump -v` | for the clock-change list only |

All three read the same zone files on this machine (tzdata 2026f), so they check the logic, not the time zone database.

## 1. Existence and ambiguity (`eval/oracle_eval.py`)

485 zones, 42929 local times (seed 20261129): 34377 ok, 4286 nonexistent, 4266 ambiguous. About 23500 of the times are placed within a day of a real clock change (from one second to a day around it); the other 19400 are random times from 1990 to 2040.

- this tool = PEP 495 = glibc on **42929 / 42929**.
- `resolve()`: for every gap and fold, `first`/`forward` equals `fold=0` and `second`/`backward` equals `fold=1`: **17104 / 17104**. (In a gap, PEP 495 `fold=0` uses the offset from before the change, which is "forward".)

## 2. The clock-change list (`eval/transitions_eval.py`)

2425 zone-years (every zone, four random years from 1970 to 2036 plus 2026): the list of (instant, offset before, offset after) equals what `zdump -v` prints in **2425 / 2425**, 1676 clock changes in total.

## 3. Spreadsheet serial dates (`eval/excel_eval.py`, added 2026-11-30, version 0.2.0)

Raw output: [excel-eval-output.txt](excel-eval-output.txt). LibreOffice Calc, run headless, is the judge: each serial is formatted with `TEXT(value; "YYYY-MM-DD HH:MM:SS")` with the 1900 date system and again with the 1904 system. 20000 random serials, 61 to 73050 (1900-03-01 to 2099-12-31), 0 to 9 decimals, seed 1, run once (seeds 11 and 12 with 2000 serials each were used while writing the code).

```
excel       serials 20000  agree 19964  LibreOffice one second early on an exact whole second 36  other disagreements 0
excel-1904  serials 20000  agree 19967  LibreOffice one second early on an exact whole second 33  other disagreements 0
```

- The first trial run disagreed on about a third of the serials: the tool rounded to the nearest second and LibreOffice truncates. The tool now keeps the time to the microsecond, as a spreadsheet stores it, and prints whole seconds like LibreOffice does.
- The remaining 69 are serials such as `26360.6` whose exact value is a whole second (14:24:00). LibreOffice works in binary floating point, lands a hair below and shows 14:23:59. The eval checks that each of these is exactly that case and nothing else; the tool's reading is the exact decimal one.
- Serials below 61 are not compared: LibreOffice does not count the nonexistent 1900-02-29 that Excel counts as serial 60. The tool follows Excel there, and unit tests cover it.
- The per-row zone column (`--tz-column`) has no separate measurement: each row is checked by the same `inspect` as in section 1. Unit tests cover the column handling.

## What went wrong on the first runs

- The first glibc comparison disagreed on 2636 times, all in zones such as `America/Fort_Wayne` and `America/Buenos_Aires`. Debian ships the old link names in a separate package, so `TZ=America/Fort_Wayne` is unknown to `date` and silently means UTC, while Python (which also finds the `tzdata` package) knew them. The eval now keeps only zones present in both places (114 skipped).
- GNU `date -f` prints nothing for a nonexistent time, so the first harness lost track of which line was which. It now reads the "invalid date" messages.
- 8 remaining differences were all `Antarctica/Casey`, whose clocks moved back 3 hours; my probe steps stopped at 2 hours. Steps now go to 24 hours (the date-line changes of Apia and Kiritimati need that too). The three judges then agreed on every case.
- `describe()` printed "00:00:00 -> 00:00:00" for Apia's skipped day; it now prints full dates.

## Not covered

- The time zone database itself: all three judges read the same files. A wrong or outdated tzdata gives wrong answers everywhere.
- Zones whose rules change more than twice within 48 hours, and the instant-by-instant history before 1970 beyond the random samples.
- Other calendars, leap seconds, and local times that carry a stated offset (they are skipped).
- Real-world CSV exports: no corpus was used.
