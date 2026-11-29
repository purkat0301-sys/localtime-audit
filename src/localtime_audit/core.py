"""Classify and resolve local wall-clock times against the IANA time zone database.

The classification does not use PEP 495 `fold`: it asks the zone for its UTC offset at many UTC
instants around the local time and counts which instants really display that local time.
"""
from __future__ import annotations

import datetime as dt
from dataclasses import dataclass
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

UTC = dt.timezone.utc
_STEP = dt.timedelta(hours=3)
_SPAN = 16  # samples on each side: +-48 hours


class ZoneError(ValueError):
    """Unknown time zone name."""


class AmbiguousTimeError(ValueError):
    """The local time happens twice and the policy is 'error'."""


class NonexistentTimeError(ValueError):
    """The local time does not exist and the policy is 'error'."""


def zone(name: str) -> ZoneInfo:
    try:
        return ZoneInfo(name)
    except (ZoneInfoNotFoundError, ValueError, OSError) as e:
        raise ZoneError(f"unknown time zone {name!r}") from e


def _offset(tz: ZoneInfo, instant: dt.datetime) -> dt.timedelta:
    return instant.astimezone(tz).utcoffset()


def _as_utc(naive: dt.datetime) -> dt.datetime:
    return naive.replace(tzinfo=UTC)


@dataclass(frozen=True)
class Info:
    kind: str  # "ok" | "gap" | "ambiguous"
    instants: tuple  # UTC instants that display this local time (0, 1 or 2+)
    before: dt.timedelta | None = None  # offset before a gap
    after: dt.timedelta | None = None  # offset after a gap


def inspect(naive: dt.datetime, tz: ZoneInfo) -> Info:
    """Which UTC instants display `naive` in `tz`?  0 = gap, 1 = ok, 2 or more = ambiguous."""
    if naive.tzinfo is not None:
        raise ValueError("expected a naive datetime")
    base = _as_utc(naive)
    samples = [base + _STEP * k for k in range(-_SPAN, _SPAN + 1)]
    offsets = {_offset(tz, s) for s in samples}
    found = sorted({base - o for o in offsets if _offset(tz, base - o) == o})
    if len(found) == 1:
        return Info("ok", tuple(found))
    if len(found) > 1:
        return Info("ambiguous", tuple(found))
    # a gap: find the pair of neighbouring samples whose local clocks jump over `naive`
    prev = None
    for s in samples:
        local = s.replace(tzinfo=None) + _offset(tz, s)
        if prev is not None and prev[1] < naive <= local and prev[2] != _offset(tz, s):
            return Info("gap", (), prev[2], _offset(tz, s))
        prev = (s, local, _offset(tz, s))
    # a jump larger than the sampling step may hide inside; fall back to the extreme offsets
    return Info("gap", (), min(offsets), max(offsets))


def classify(naive: dt.datetime, tz: ZoneInfo) -> str:
    return inspect(naive, tz).kind


def resolve(naive: dt.datetime, tz: ZoneInfo, gap: str = "forward", ambiguous: str = "first") -> dt.datetime:
    """The UTC instant for a local time.

    gap:       "forward" (add the length of the gap), "backward" (subtract it), "error"
    ambiguous: "first" (earlier instant, before the clocks go back), "second", "error"
    """
    info = inspect(naive, tz)
    if info.kind == "ok":
        return info.instants[0]
    if info.kind == "ambiguous":
        if ambiguous == "first":
            return info.instants[0]
        if ambiguous == "second":
            return info.instants[-1]
        raise AmbiguousTimeError(f"{naive.isoformat(sep=' ')} happens twice in {tz.key}")
    if gap == "forward":
        return _as_utc(naive) - info.before
    if gap == "backward":
        return _as_utc(naive) - info.after
    raise NonexistentTimeError(f"{naive.isoformat(sep=' ')} does not exist in {tz.key}")


def transitions(tz: ZoneInfo, year: int) -> list[tuple[dt.datetime, dt.timedelta, dt.timedelta]]:
    """(UTC instant, offset before, offset after) for every offset change in `year`."""
    out = []
    t = dt.datetime(year, 1, 1, tzinfo=UTC) - dt.timedelta(hours=6)
    end = dt.datetime(year + 1, 1, 1, tzinfo=UTC)
    step = dt.timedelta(hours=6)
    prev = _offset(tz, t)
    while t < end:
        nxt = t + step
        cur = _offset(tz, nxt)
        if cur != prev:
            lo, hi = t, nxt  # bisect to the second: offset(lo) == prev, offset(hi) == cur
            while hi - lo > dt.timedelta(seconds=1):
                mid = lo + (hi - lo) / 2
                mid = mid.replace(microsecond=0)
                if mid <= lo:
                    break
                if _offset(tz, mid) == prev:
                    lo = mid
                else:
                    hi = mid
            if hi.year == year:
                out.append((hi, prev, cur))
            prev = cur
        t = nxt
    return out


def describe(tr: tuple[dt.datetime, dt.timedelta, dt.timedelta], tz: ZoneInfo) -> str:
    instant, before, after = tr
    local_before = (instant + before).replace(tzinfo=None)
    local_after = (instant + after).replace(tzinfo=None)
    a, b = f"{local_before:%Y-%m-%d %H:%M:%S}", f"{local_after:%Y-%m-%d %H:%M:%S}"
    one = dt.timedelta(seconds=1)
    if after > before:
        return f"{a} -> {b}: local times {a} to {local_after - one:%Y-%m-%d %H:%M:%S} do not exist"
    if after < before:
        return f"{a} -> {b}: local times {b} to {local_before - one:%Y-%m-%d %H:%M:%S} happen twice"
    return f"{local_before:%Y-%m-%d %H:%M:%S}: offset name change only"
