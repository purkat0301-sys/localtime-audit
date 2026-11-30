> **Your nightly import says 02:30 on 2026-03-08. In New York that time never happened. Your data has one hour that does not exist and one that happens twice, and nothing warned you.**
> localtime-audit scans a CSV column of local timestamps, flags the ones that fall in a daylight-saving gap or fold, and resolves each with a policy you choose. Zero dependencies; checked against Python's PEP 495, GNU `date` and `zdump`.

<div align="center">

# localtime-audit

**Find the timestamps that do not exist, and the ones that happen twice.**

[![CI](https://github.com/purkat0301-sys/localtime-audit/actions/workflows/ci.yml/badge.svg)](https://github.com/purkat0301-sys/localtime-audit/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-3776AB.svg)](pyproject.toml)
[![Dependencies: 0](https://img.shields.io/badge/dependencies-0-brightgreen.svg)](pyproject.toml)

<img src="docs/check.svg" alt="localtime-audit check on a made-up orders file: two nonexistent times and one that happens twice" width="900">

<sub>Real output on the made-up file <a href="examples/orders.csv">examples/orders.csv</a>, made with <a href="https://github.com/purkat0301-sys/readme-shots">readme-shots</a>.</sub>

</div>

---

## Why

Local time without an offset is ambiguous twice a year. When the clocks go forward, an hour of local times does not exist: `02:30` on that night is not a moment. When they go back, an hour happens twice: `01:30` could be either of two moments an hour apart. Databases, `pandas` and spreadsheets pick one silently, and orders, logs and shifts end up an hour off. Zones differ in size too (Lord Howe moves 30 minutes, Samoa once skipped a whole day).

## Quick start

```bash
pip install git+https://github.com/purkat0301-sys/localtime-audit

localtime-audit check orders.csv --column placed_at --tz Europe/Berlin
localtime-audit resolve "2026-03-29 02:30" --tz Europe/Berlin --gap forward
localtime-audit transitions Europe/Berlin 2026
```

`check` exits 1 if it finds a nonexistent, ambiguous or unreadable value. Timestamps that already carry an offset (`...Z`, `+05:00`) are skipped and counted. `--format` takes a strptime pattern for non-ISO dates.

New in 0.2.0:

- **One zone per row:** `--tz-column site_tz` reads each row's IANA zone from a column; `--tz` is then the fallback for empty cells. An unknown zone makes that row unreadable, not the file.
- **Several layouts:** repeat `--format` to try more than one. If two of them read a value as different times (`03/04/2026` as day-first and month-first), the value is refused instead of guessed.
- **Spreadsheet serials:** `--format excel` (1900 system, `46089.5` = 2026-03-08 12:00) and `--format excel-1904`. Serial 60, Excel's nonexistent 1900-02-29, is refused.

```bash
localtime-audit check shifts.csv --column starts_at --tz-column site_tz --tz Europe/Berlin
localtime-audit check export.csv --column exported --tz America/New_York --format excel
```

<div align="center">
<img src="docs/zones.svg" alt="check with a zone per row: the same 02:30 is missing in Berlin, fine in London, doubled in Sydney" width="900">
</div>

```python
import datetime as dt
from localtime_audit import zone, classify, resolve

ny = zone("America/New_York")
classify(dt.datetime(2026, 3, 8, 2, 30), ny)           # 'gap'
resolve(dt.datetime(2026, 3, 8, 2, 30), ny)             # UTC 07:30, i.e. 03:30 local
resolve(dt.datetime(2026, 11, 1, 1, 30), ny, ambiguous="second")
```

<div align="center">
<img src="docs/resolve.svg" alt="resolving a gap and a fold in New York, and the clock changes of Samoa in 2011" width="900">
</div>

## Policies

| situation | choices | default |
|---|---|---|
| time does not exist | `forward` (add the length of the gap), `backward` (subtract it), `error` | `forward` |
| time happens twice | `first` (before the clocks go back), `second`, `error` | `first` |

These are the same readings as Python's `fold=0` and `fold=1`; the policy is explicit here so it is visible in your code.

## What was measured

[docs/EVAL.md](docs/EVAL.md) has the method, the first-run problems and what is not covered.

<div align="center">
<img src="docs/eval.svg" alt="agreement between this tool, PEP 495, GNU date and zdump over 485 zones" width="900">
</div>

- **485 zones, 42929 local times** (over half placed right at real clock changes): this tool, Python PEP 495 and GNU `date` give the same answer on **all 42929**.
- **Resolution:** `first/forward` and `second/backward` equal `fold=0` and `fold=1` on all 17104 gaps and folds.
- **Clock changes:** the list for 2425 zone-years equals `zdump -v` on all 2425.
- **Spreadsheet serials:** 20000 random serials, 1900 and 1904 systems, against LibreOffice Calc: no disagreement except 69 values that are an exact whole second, where LibreOffice's floating point shows the second before (EVAL.md section 3).
- Limits: all judges read the same zone files, so this checks the logic and not the time zone database; 114 zone names were left out of the glibc comparison because this machine has no file for them; real CSV exports were not used. The evals are not run in CI; 55 tests are, on Python 3.10 to 3.13.

## Limits

- Needs the system time zone database (or `pip install tzdata` on Windows).
- ISO 8601 local timestamps by default; other layouts need `--format`.
- Values with an explicit offset are not checked. A zone column must hold IANA names (`Europe/Berlin`), not abbreviations like `CET` or `EST`.
- Spreadsheet serials are read as plain numbers with a decimal point; a serial written with a decimal comma is refused.

## Compared with other options

Found by GitHub search on 2026-11-29, not run: a tiny gap/fold resolver for PEP 495 (0 stars) and general-purpose date libraries. This tool adds the CSV scan, policies and the clock-change list; it does not replace a date library.

## Develop

```bash
python -m pip install -r requirements-dev.txt -e .
python -m pytest
```

Dependencies are pinned in `requirements-dev.txt`, and the workflow actions are pinned to commit SHAs. Plan: [ROADMAP.md](ROADMAP.md). Changes: [CHANGELOG.md](CHANGELOG.md).

## License

MIT, see [LICENSE](LICENSE).
