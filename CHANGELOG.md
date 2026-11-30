# Changelog

Dates are Asia/Shanghai.

## [0.2.0] - 2026-11-30
- `check --tz-column COLUMN`: each row's IANA zone comes from a column; `--tz` becomes the fallback for empty cells (and is no longer required when a zone column is given). Unknown zones make only that row unreadable.
- `--format` can be repeated (check and resolve). A value that two formats read as different times is refused.
- `--format excel` and `--format excel-1904` read spreadsheet serial date-times exactly (decimal arithmetic, to the microsecond); serial 60 (1900-02-29) is refused.
- Measured against LibreOffice Calc on 20000 serials per date system (docs/EVAL.md section 3).
- New examples `examples/shifts.csv` and `examples/serials.csv`, checked in CI; 27 new tests (55 in total).

## [0.1.0] - 2026-11-29
- `localtime-audit check FILE --column C --tz ZONE`: flags local timestamps that do not exist (DST gap) or happen twice (fold), with a forward fix for each gap; timestamps that carry an offset are skipped and counted.
- `localtime-audit resolve TIME --tz ZONE`: one local time to a UTC instant with an explicit policy (`--gap forward|backward|error`, `--ambiguous first|second|error`).
- `localtime-audit transitions ZONE YEAR`: the clock changes of a zone, in plain words (handles 30-minute changes and whole skipped days).
- Python API: `inspect`, `classify`, `resolve`, `transitions`.
- Measured against PEP 495 `fold`, GNU `date` and `zdump -v` (docs/EVAL.md).
