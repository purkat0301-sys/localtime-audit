# Changelog

Dates are Asia/Shanghai.

## [0.1.0] - 2026-11-29
- `localtime-audit check FILE --column C --tz ZONE`: flags local timestamps that do not exist (DST gap) or happen twice (fold), with a forward fix for each gap; timestamps that carry an offset are skipped and counted.
- `localtime-audit resolve TIME --tz ZONE`: one local time to a UTC instant with an explicit policy (`--gap forward|backward|error`, `--ambiguous first|second|error`).
- `localtime-audit transitions ZONE YEAR`: the clock changes of a zone, in plain words (handles 30-minute changes and whole skipped days).
- Python API: `inspect`, `classify`, `resolve`, `transitions`.
- Measured against PEP 495 `fold`, GNU `date` and `zdump -v` (docs/EVAL.md).
