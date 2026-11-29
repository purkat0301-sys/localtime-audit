"""Three independent answers to "does this local time exist, and does it happen twice?"

  mine   : localtime_audit.inspect (counts the UTC instants that display the local time)
  pep495 : Python's own rule: round-trip through UTC for gaps, utcoffset(fold=0) vs fold=1 for folds
  glibc  : `date` with TZ set, run in batches (gap: the printed time differs from the input;
           fold: a second UTC instant shifted by a common step prints the same local time)

usage: python eval/oracle_eval.py [N_PER_KIND] [seed]
"""
from __future__ import annotations

import datetime as dt
import os
import random
import re
import subprocess
import sys
import tempfile
from collections import Counter
from zoneinfo import ZoneInfo, available_timezones

from localtime_audit import inspect, resolve, transitions
from localtime_audit.core import UTC

STEPS = [-86400, -14400, -10800, -7200, -3600, -1800, 1800, 3600, 7200, 10800, 14400, 86400]


def pep495(t: dt.datetime, tz: ZoneInfo) -> str:
    a = t.replace(tzinfo=tz, fold=0)
    b = t.replace(tzinfo=tz, fold=1)
    if a.utcoffset() != b.utcoffset():
        # fold: the two readings disagree; gap or fold depends on which way the offsets go
        back = a.astimezone(UTC).astimezone(tz).replace(tzinfo=None)
        return "gap" if back != t else "ambiguous"
    back = a.astimezone(UTC).astimezone(tz).replace(tzinfo=None)
    return "gap" if back != t else "ok"


def glibc(zone: str, times: list[dt.datetime]) -> list[str]:
    env = {**os.environ, "TZ": zone, "LC_ALL": "C"}
    with tempfile.NamedTemporaryFile("w", suffix=".txt") as f:
        f.write("\n".join(f"{t:%Y-%m-%d %H:%M:%S}" for t in times) + "\n")
        f.flush()
        r = subprocess.run(["date", "-f", f.name, "+%Y-%m-%d %H:%M:%S|%s"], capture_output=True, text=True, env=env)
    # GNU date refuses a local time that does not exist ("invalid date") and prints nothing for it
    invalid = {m for m in re.findall(r"invalid date .(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d).", r.stderr)}
    good = iter(r.stdout.splitlines())
    res, shown = [], []
    for t in times:
        key = f"{t:%Y-%m-%d %H:%M:%S}"
        if key in invalid:
            res.append("gap")
            shown.append(None)
        else:
            res.append("ok")
            shown.append(next(good).split("|"))
    if next(good, None) is not None or r.stderr.count("invalid date") != len(invalid):
        raise RuntimeError(f"unexpected output from date in {zone}")
    # second pass for the "ok" ones: does a nearby instant display the same local time?
    probes, owners = [], []
    for i, (t, sh) in enumerate(zip(times, shown)):
        if res[i] == "ok":
            s, e = sh
            for d in STEPS:
                probes.append(f"@{int(e) + d}")
                owners.append(i)
    if probes:
        with tempfile.NamedTemporaryFile("w", suffix=".txt") as f:
            f.write("\n".join(probes) + "\n")
            f.flush()
            out2 = subprocess.run(["date", "-f", f.name, "+%Y-%m-%d %H:%M:%S"], capture_output=True, text=True, env=env).stdout.splitlines()
        for i, shown_t in zip(owners, out2):
            if shown_t == f"{times[i]:%Y-%m-%d %H:%M:%S}":
                res[i] = "ambiguous"
    return res


def main():
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 40
    seed = int(sys.argv[2]) if len(sys.argv) > 2 else 20261129
    rng = random.Random(seed)
    # glibc date only knows the zone files installed on this machine (Debian ships the legacy link names
    # separately), and an unknown TZ silently means UTC: keep only zones that exist in both places
    zones = sorted(z for z in available_timezones() if not z.startswith(("posix/", "right/")) and z != "localtime"
                   and os.path.exists(f"/usr/share/zoneinfo/{z}"))
    skipped = len(available_timezones()) - len(zones)
    tally = Counter()
    kinds = Counter()
    bad = []
    for z in zones:
        tz = ZoneInfo(z)
        times = []
        for year in rng.sample(range(1995, 2036), 6):
            for instant, before, after in transitions(tz, year)[:4]:
                local = (instant + before).replace(tzinfo=None)  # the wall clock just before the change
                for off in (-3600, -1800, -60, -1, 0, 1, 60, 1800, 3600, 7200, 86400):
                    times.append(local + dt.timedelta(seconds=off))
        times += [dt.datetime(1990, 1, 1) + dt.timedelta(minutes=rng.randrange(0, 50 * 365 * 24 * 60)) for _ in range(n)]
        times = sorted(set(times))
        gl = glibc(z, times)
        for t, g in zip(times, gl):
            m = inspect(t, tz).kind
            p = pep495(t, tz)
            kinds[m] += 1
            tally["cases"] += 1
            tally["mine == pep495"] += m == p
            tally["mine == glibc"] += m == g
            tally["pep495 == glibc"] += p == g
            tally["all three"] += m == p == g
            # resolution policies against PEP 495: fold=0 / fold=1 pick the first / second reading,
            # and in a gap fold=0 uses the offset from before the change ("forward"), fold=1 the one after ("backward")
            if m != "ok":
                pol = (("first", "forward"), ("second", "backward"))
                for fold, (amb, gp) in enumerate(pol):
                    want = t.replace(tzinfo=tz, fold=fold).astimezone(UTC)
                    got = resolve(t, tz, gap=gp, ambiguous=amb)
                    tally["resolve cases"] += 1
                    tally["resolve == pep495"] += want == got
                    if want != got:
                        bad.append((z, f"{t:%Y-%m-%d %H:%M:%S}", f"resolve {m} fold={fold}", str(got), str(want)))
            if not (m == p == g):
                bad.append((z, f"{t:%Y-%m-%d %H:%M:%S}", m, p, g))
    print(f"{len(zones)} zones present in both zoneinfo and the system's zone files ({skipped} others skipped), {tally['cases']} local times (seed {seed}): {kinds['ok']} ok, {kinds['gap']} nonexistent, {kinds['ambiguous']} ambiguous (by this tool)")
    for k in ("mine == pep495", "mine == glibc", "pep495 == glibc", "all three"):
        print(f"  {k:<16}{tally[k]} / {tally['cases']}")
    print(f"  resolve(), first/forward and second/backward, against fold=0/fold=1: {tally['resolve == pep495']} / {tally['resolve cases']}")
    c = Counter((m, p, g) for _, _, m, p, g in bad)
    for (m, p, g), k in c.most_common(6):
        print(f"  differ x{k}: mine={m} pep495={p} glibc={g}")
    for row in bad[:6]:
        print("  e.g.", row)


if __name__ == "__main__":
    main()
