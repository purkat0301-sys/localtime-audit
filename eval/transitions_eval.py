"""Does transitions() find the same clock changes as `zdump -v`?   usage: python eval/transitions_eval.py [seed]"""
from __future__ import annotations

import datetime as dt
import os
import random
import re
import subprocess
import sys
from zoneinfo import ZoneInfo, available_timezones

from localtime_audit import transitions
from localtime_audit.core import UTC

LINE = re.compile(r"^\S+\s+(\w{3} \w{3}\s+\d+ \d\d:\d\d:\d\d \d{4}) UT = .* gmtoff=(-?\d+)$")


def zdump(zone: str, year: int):
    r = subprocess.run(["zdump", "-v", "-c", f"{year},{year + 1}", zone], capture_output=True, text=True)
    rows = []
    for line in r.stdout.splitlines():
        m = LINE.match(line)
        if m:
            t = dt.datetime.strptime(" ".join(m.group(1).split()), "%a %b %d %H:%M:%S %Y").replace(tzinfo=UTC)
            rows.append((t, int(m.group(2))))
    out = []
    for (t0, o0), (t1, o1) in zip(rows, rows[1:]):
        if o0 != o1 and t1.year == year and (t1 - t0) == dt.timedelta(seconds=1):
            out.append((t1, dt.timedelta(seconds=o0), dt.timedelta(seconds=o1)))
    return out


def main():
    seed = int(sys.argv[1]) if len(sys.argv) > 1 else 20261129
    rng = random.Random(seed)
    zones = sorted(z for z in available_timezones() if not z.startswith(("posix/", "right/")) and z != "localtime"
                   and os.path.exists(f"/usr/share/zoneinfo/{z}"))
    same = total = changes = 0
    bad = []
    for z in zones:
        for year in rng.sample(range(1970, 2037), 4) + [2026]:
            a = transitions(ZoneInfo(z), year)
            b = zdump(z, year)
            total += 1
            changes += len(b)
            if a == b:
                same += 1
            else:
                bad.append((z, year, len(a), len(b)))
    print(f"{len(zones)} zones, {total} zone-years, {changes} clock changes according to zdump")
    print(f"  identical lists (instant, offset before, offset after): {same} / {total}")
    for row in bad[:5]:
        print("  e.g. zone, year, mine, zdump:", row)


if __name__ == "__main__":
    main()
