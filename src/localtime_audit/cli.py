"""Command line: check, resolve, transitions."""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import io
import re
import sys
from pathlib import Path

from . import __version__
from .core import AmbiguousTimeError, NonexistentTimeError, ZoneError, describe, inspect, resolve, transitions, zone

_ISO = re.compile(r"^\s*(\d{4})-(\d{2})-(\d{2})(?:[T ](\d{2}):(\d{2})(?::(\d{2})(?:\.\d+)?)?)?\s*$")
_AWARE = re.compile(r"(Z|[+-]\d{2}:?\d{2})\s*$")


def parse_local(text: str, fmt: str | None = None) -> dt.datetime | None:
    """A naive datetime, or None if the text is not a local timestamp (empty, or it carries an offset)."""
    s = text.strip()
    if not s:
        return None
    if fmt:
        return dt.datetime.strptime(s, fmt)
    if _AWARE.search(s) and len(s) > 10:
        return None
    m = _ISO.match(s)
    if not m:
        raise ValueError(f"not an ISO local timestamp: {text!r}")
    y, mo, d, h, mi, sec = (int(x) if x else 0 for x in m.groups())
    return dt.datetime(y, mo, d, h, mi, sec)


def cmd_check(a) -> int:
    try:
        tz = zone(a.tz)
    except ZoneError as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    text = sys.stdin.read() if a.file == "-" else Path(a.file).read_text(encoding="utf-8-sig")
    rows = list(csv.reader(io.StringIO(text), delimiter=a.delimiter))
    if not rows:
        print("error: empty file", file=sys.stderr)
        return 2
    head = rows[0]
    if a.column.isdigit():
        col = int(a.column)
    elif a.column in head:
        col = head.index(a.column)
    else:
        print(f"error: no column {a.column!r}; columns are {', '.join(head)}", file=sys.stderr)
        return 2
    counts = {"ok": 0, "gap": 0, "ambiguous": 0, "skipped": 0, "unreadable": 0}
    for no, row in enumerate(rows[1:], 2):
        if col >= len(row):
            counts["unreadable"] += 1
            print(f"row {no}: no column {col}")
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
        info = inspect(t, tz)
        counts[info.kind] += 1
        if info.kind == "gap":
            fwd = resolve(t, tz, "forward").astimezone(tz)
            print(f"row {no}: {row[col]}: does not exist in {a.tz}; the clocks skip it (forward fix: {fwd:%Y-%m-%d %H:%M:%S})")
        elif info.kind == "ambiguous":
            a1, a2 = (i.astimezone(tz) for i in (info.instants[0], info.instants[-1]))
            print(f"row {no}: {row[col]}: happens twice in {a.tz} (offsets {a1:%z} and {a2:%z})")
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
    c.add_argument("--tz", required=True, help="IANA zone, e.g. Europe/Berlin")
    c.add_argument("--format", help="strptime format (default: ISO 8601 local)")
    c.add_argument("--delimiter", default=",")
    c.set_defaults(fn=cmd_check)
    r = sub.add_parser("resolve", help="turn one local time into a UTC instant with an explicit policy")
    r.add_argument("time")
    r.add_argument("--tz", required=True)
    r.add_argument("--gap", choices=["forward", "backward", "error"], default="forward")
    r.add_argument("--ambiguous", choices=["first", "second", "error"], default="first")
    r.add_argument("--format")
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
