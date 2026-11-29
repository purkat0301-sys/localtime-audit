import datetime as dt

import pytest

from localtime_audit import AmbiguousTimeError, NonexistentTimeError, ZoneError, classify, inspect, resolve, transitions, zone

D = dt.datetime
UTC = dt.timezone.utc


@pytest.mark.parametrize(
    "name,t,kind",
    [
        ("America/New_York", D(2026, 3, 8, 2, 30), "gap"),
        ("America/New_York", D(2026, 3, 8, 1, 59, 59), "ok"),
        ("America/New_York", D(2026, 3, 8, 3, 0), "ok"),
        ("America/New_York", D(2026, 11, 1, 1, 30), "ambiguous"),
        ("America/New_York", D(2026, 11, 1, 0, 59, 59), "ok"),
        ("America/New_York", D(2026, 11, 1, 2, 0), "ok"),
        ("Europe/Berlin", D(2026, 3, 29, 2, 30), "gap"),
        ("Europe/Berlin", D(2026, 10, 25, 2, 30), "ambiguous"),
        ("Australia/Lord_Howe", D(2026, 10, 4, 2, 15), "gap"),  # a 30 minute change
        ("Australia/Lord_Howe", D(2026, 4, 5, 1, 45), "ambiguous"),
        ("Pacific/Apia", D(2011, 12, 30, 12, 0), "gap"),  # a whole day skipped
        ("Pacific/Apia", D(2011, 12, 31, 0, 0), "ok"),
        ("Asia/Shanghai", D(2026, 6, 1, 12, 0), "ok"),
        ("Asia/Shanghai", D(1988, 4, 17, 2, 30), "gap"),  # China had DST until 1991
        ("UTC", D(2026, 3, 8, 2, 30), "ok"),
    ],
)
def test_classify(name, t, kind):
    assert classify(t, zone(name)) == kind


def test_inspect_instants():
    ny = zone("America/New_York")
    i = inspect(D(2026, 11, 1, 1, 30), ny)
    assert i.instants == (D(2026, 11, 1, 5, 30, tzinfo=UTC), D(2026, 11, 1, 6, 30, tzinfo=UTC))
    g = inspect(D(2026, 3, 8, 2, 30), ny)
    assert g.instants == () and g.before == dt.timedelta(hours=-5) and g.after == dt.timedelta(hours=-4)


def test_resolve_ok_and_fold():
    ny = zone("America/New_York")
    assert resolve(D(2026, 6, 1, 12), ny) == D(2026, 6, 1, 16, tzinfo=UTC)
    amb = D(2026, 11, 1, 1, 30)
    assert resolve(amb, ny, ambiguous="first") == D(2026, 11, 1, 5, 30, tzinfo=UTC)
    assert resolve(amb, ny, ambiguous="second") == D(2026, 11, 1, 6, 30, tzinfo=UTC)
    with pytest.raises(AmbiguousTimeError):
        resolve(amb, ny, ambiguous="error")


def test_resolve_gap():
    ny = zone("America/New_York")
    g = D(2026, 3, 8, 2, 30)
    assert resolve(g, ny, gap="forward").astimezone(ny).replace(tzinfo=None) == D(2026, 3, 8, 3, 30)
    assert resolve(g, ny, gap="backward").astimezone(ny).replace(tzinfo=None) == D(2026, 3, 8, 1, 30)
    with pytest.raises(NonexistentTimeError):
        resolve(g, ny, gap="error")


def test_whole_day_gap_forward():
    ap = zone("Pacific/Apia")
    assert resolve(D(2011, 12, 30, 12), ap).astimezone(ap).replace(tzinfo=None) == D(2011, 12, 31, 12)


def test_naive_only():
    with pytest.raises(ValueError):
        inspect(D(2026, 1, 1, tzinfo=UTC), zone("UTC"))


def test_unknown_zone():
    with pytest.raises(ZoneError):
        zone("Mars/Olympus")
    with pytest.raises(ZoneError):
        zone("../etc/passwd")


def test_transitions():
    trs = transitions(zone("Europe/Berlin"), 2026)
    assert [(t.isoformat(), b, a) for t, b, a in trs] == [
        ("2026-03-29T01:00:00+00:00", dt.timedelta(hours=1), dt.timedelta(hours=2)),
        ("2026-10-25T01:00:00+00:00", dt.timedelta(hours=2), dt.timedelta(hours=1)),
    ]
    assert transitions(zone("Asia/Shanghai"), 2026) == []
    assert len(transitions(zone("Pacific/Apia"), 2011)) == 3
