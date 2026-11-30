"""Command line: check, resolve, transitions."""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import io
import re
import sys
from decimal import Decimal
from pathlib import Path

from . import __version__
from .core import AmbiguousTimeError, NonexistentTimeError, ZoneError, describe, inspect, resolve, transitions, zone

_ISO = re.compile(r"^\s*(\d{4})-(\d{2})-(\d{2})(?:[T ](\d{2}):(\d{2})(?::(\d{2})(?:\.\d+)?)?)?\s*$")
_AWARE = re.compile(r"(Z|[+-]\d{2}:?\d{2})\s*$")


_SERIAL = re.compile(r"^\s*\d+(?:\.\d+)?\s*$")
_EXCEL_1900 = dt.datetime(1899, 12, 30)
_EXCEL_1904 = dt.datetime(1904, 1, 1)
EXCEL = ("excel", "excel-1904")


def excel_serial(text: str, system: str = "excel") -> dt.datetime:
    """A spreadsheet serial date-time (days since the epoch, the fraction is the time of day), to the microsecond.

    ``excel`` is the 1900 system of Windows Excel and LibreOffice (1 = 1900-01-01). It counts the
    nonexistent day 1900-02-29 as serial 60, so 60 is refused and serials below it are shifted by a
    day. ``excel-1904`` is the 1904 system of old Mac workbooks (0 = 1904-01-01).
    """
    if not _SERIAL.match(text):
        raise ValueError(f"not a spreadsheet serial number: {text!r}")
    days, _, frac = text.strip().partition(".")
    whole = int(days)
    micros = round(Decimal("0." + (frac or "0")) * 86_400_000_000)  # exact decimal arithmetic, no float drift
    if whole > 2_958_465:  # 9999-12-31 in the 1900 system
        raise ValueError(f"serial {text.strip()} is after 9999")
    if system == "excel":
        if whole < 1:
            raise ValueError(f"serial {text.strip()} is before 1900-01-01")
        if whole == 60:
            raise ValueError(f"serial {text.strip()} is 1900-02-29, a day that did not exist (a known spreadsheet bug)")
    try:
        if system == "excel":
            base = _EXCEL_1900 + dt.timedelta(days=whole + (1 if whole < 60 else 0))
        else:
            base = _EXCEL_1904 + dt.timedelta(days=whole)
        return base + dt.timedelta(microseconds=micros)
    except OverflowError:
        raise ValueError(f"serial {text.strip()} is after 9999") from None


def _one(s: str, fmt: str) -> dt.datetime:
    if fmt in EXCEL:
        return excel_serial(s, fmt)
    return dt.datetime.strptime(s, fmt)


def parse_local(text: str, fmt: str | list[str] | None = None) -> dt.datetime | None:
    """A naive datetime, or None if the text is not a local timestamp (empty, or it carries an offset).

    ``fmt`` is a strptime pattern, ``excel`` / ``excel-1904`` for spreadsheet serials, or a list of
    them tried in turn. When two of them read the same text as different times, the text is refused.
    """
    s = text.strip()
    if not s:
        return None
    if fmt:
        fmts = [fmt] if isinstance(fmt, str) else list(fmt)
        got: dict[dt.datetime, str] = {}
        errors = []
        for f in fmts:
            try:
                got.setdefault(_one(s, f), f)
            except ValueError as e:
                errors.append(str(e))
        if len(got) > 1:
            raise ValueError(f"{text!r} reads differently under " + " and ".join(repr(f) for f in got.values()))
        if got:
            return next(iter(got))
        if len(fmts) == 1:
            raise ValueError(errors[0])
        raise ValueError(f"{text!r} matches none of the formats " + ", ".join(repr(f) for f in fmts))
    if _AWARE.search(s) and len(s) > 10:
        return None
    m = _ISO.match(s)
    if not m:
        raise ValueError(f"not an ISO local timestamp: {text!r}")
    y, mo, d, h, mi, sec = (int(x) if x else 0 for x in m.groups())
    return dt.datetime(y, mo, d, h, mi, sec)


def _column(head: list[str], name: str) -> int | None:
    if name.isdigit():
        return int(name)
    return head.index(name) if name in head else None


def cmd_check(a) -> int:
    if not a.tz and not a.tz_column:
        print("error: give --tz ZONE, --tz-column COLUMN, or both", file=sys.stderr)
        return 2
    try:
        default = zone(a.tz) if a.tz else None
    except ZoneError as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    text = sys.stdin.read() if a.file == "-" else Path(a.file).read_text(encoding="utf-8-sig")
    rows = list(csv.reader(io.StringIO(text), delimiter=a.delimiter))
    if not rows:
        print("error: empty file", file=sys.stderr)
        return 2
    head = rows[0]
    col = _column(head, a.column)
    tzcol = _column(head, a.tz_column) if a.tz_column else None
    for want, got in ((a.column, col), (a.tz_column, tzcol)):
        if want and got is None:
            print(f"error: no column {want!r}; columns are {', '.join(head)}", file=sys.stderr)
            return 2
    zones: dict[str, object] = {}
    counts = {"ok": 0, "gap": 0, "ambiguous": 0, "skipped": 0, "unreadable": 0}
    for no, row in enumerate(rows[1:], 2):
        if max(col, tzcol or 0) >= len(row):
            counts["unreadable"] += 1
            print(f"row {no}: no column {max(col, tzcol or 0)}")
            continue
        try:
            t = parse_local(row[col], a.format)
        except ValueError as e:
            counts["unreadable"] += 1
            print(f"row {no}: {e}")
            continue
        if t is None:
            counts["skipped"] += 1
            continue
        name = row[tzcol].strip() if tzcol is not None else ""
        if name:
            if name not in zones:
                try:
                    zones[name] = zone(name)
                except ZoneError as e:
                    zones[name] = e
            tz = zones[name]
            if isinstance(tz, ZoneError):
                counts["unreadable"] += 1
                print(f"row {no}: {tz}")
                continue
        elif default is not None:
            tz, name = default, a.tz
        else:
            counts["unreadable"] += 1
            print(f"row {no}: no time zone in column {a.tz_column!r} and no --tz fallback")
            continue
        info = inspect(t, tz)
        counts[info.kind] += 1
        shown = row[col].strip() if not a.format or all(f not in EXCEL for f in a.format) else f"{row[col].strip()} ({t:%Y-%m-%d %H:%M:%S})"
        if info.kind == "gap":
            fwd = resolve(t, tz, "forward").astimezone(tz)
            print(f"row {no}: {shown}: does not exist in {name}; the clocks skip it (forward fix: {fwd:%Y-%m-%d %H:%M:%S})")
        elif info.kind == "ambiguous":
            a1, a2 = (i.astimezone(tz) for i in (info.instants[0], info.instants[-1]))
            print(f"row {no}: {shown}: happens twice in {name} (offsets {a1:%z} and {a2:%z})")
    total = sum(counts.values())
    print(f"{total} row(s): {counts['ok']} ok, {counts['gap']} nonexistent, {counts['ambiguous']} ambiguous, {counts['skipped']} skipped (empty or carries an offset), {counts['unreadable']} unreadable")
    return 1 if counts["gap"] or counts["ambiguous"] or counts["unreadable"] else 0


def cmd_resolve(a) -> int:
    try:
        tz = zone(a.tz)
        t = parse_local(a.time, a.format)
        if t is None:
            raise ValueError("this timestamp already carries an offset")
        info = inspect(t, tz)
        u = resolve(t, tz, a.gap, a.ambiguous)
    except (ZoneError, ValueError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 2 if not isinstance(e, (AmbiguousTimeError, NonexistentTimeError)) else 1
    print(f"{t:%Y-%m-%d %H:%M:%S} in {a.tz}: {info.kind}")
    print(f"  -> {u.astimezone(tz).isoformat(sep=' ')}  (UTC {u:%Y-%m-%d %H:%M:%S})")
    return 0


def cmd_transitions(a) -> int:
    try:
        tz = zone(a.zone)
    except ZoneError as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    trs = transitions(tz, a.year)
    if not trs:
        print(f"{a.zone} {a.year}: no offset change")
    for tr in trs:
        print(f"{a.zone} {describe(tr, tz)}")
    return 0


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="localtime-audit", description="Find local times that do not exist or happen twice in a time zone.")
    p.add_argument("--version", action="version", version=f"localtime-audit {__version__}")
    sub = p.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("check", help="scan a CSV column of local timestamps")
    c.add_argument("file", help="CSV file or - for stdin")
    c.add_argument("--column", required=True, help="column name or 0-based index")
    c.add_argument("--tz", help="IANA zone, e.g. Europe/Berlin (with --tz-column: the zone for rows whose zone cell is empty)")
    c.add_argument("--tz-column", help="column (name or 0-based index) that holds each row's IANA zone")
    c.add_argument("--format", action="append", help="strptime format, or excel / excel-1904 for spreadsheet serials; repeat to try several (default: ISO 8601 local)")
    c.add_argument("--delimiter", default=",")
    c.set_defaults(fn=cmd_check)
    r = sub.add_parser("resolve", help="turn one local time into a UTC instant with an explicit policy")
    r.add_argument("time")
    r.add_argument("--tz", required=True)
    r.add_argument("--gap", choices=["forward", "backward", "error"], default="forward")
    r.add_argument("--ambiguous", choices=["first", "second", "error"], default="first")
    r.add_argument("--format", action="append", help="as for check; repeatable")
    r.set_defaults(fn=cmd_resolve)
    t = sub.add_parser("transitions", help="list the clock changes of a zone in a year")
    t.add_argument("zone")
    t.add_argument("year", type=int)
    t.set_defaults(fn=cmd_transitions)
    a = p.parse_args(argv)
    try:
        return a.fn(a)
    except BrokenPipeError:
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
