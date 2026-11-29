from pathlib import Path

from localtime_audit.cli import main, parse_local

import datetime as dt


def test_parse_local():
    assert parse_local("2026-03-08 02:30") == dt.datetime(2026, 3, 8, 2, 30)
    assert parse_local("2026-03-08T02:30:15.5") == dt.datetime(2026, 3, 8, 2, 30, 15)
    assert parse_local("2026-03-08") == dt.datetime(2026, 3, 8)
    assert parse_local("2026-03-08T02:30:00Z") is None
    assert parse_local("2026-03-08 02:30:00+05:00") is None
    assert parse_local("") is None
    assert parse_local("08/03/2026 02:30", "%d/%m/%Y %H:%M") == dt.datetime(2026, 3, 8, 2, 30)


def test_check(tmp_path, capsys):
    f = tmp_path / "x.csv"
    f.write_text("id,at\n1,2026-03-08 01:59:59\n2,2026-03-08 02:30:00\n3,2026-11-01 01:30:00\n4,2026-11-02T00:00:00Z\n5,nonsense\n6,\n")
    assert main(["check", str(f), "--column", "at", "--tz", "America/New_York"]) == 1
    out = capsys.readouterr().out
    assert "row 3: 2026-03-08 02:30:00: does not exist" in out and "03:30:00" in out
    assert "row 4: 2026-11-01 01:30:00: happens twice" in out and "-0400 and -0500" in out
    assert "row 6: not an ISO local timestamp" in out
    assert "6 row(s): 1 ok, 1 nonexistent, 1 ambiguous, 2 skipped (empty or carries an offset), 1 unreadable" in out


def test_check_clean_file_exits_zero(tmp_path, capsys):
    f = tmp_path / "x.csv"
    f.write_text("at\n2026-06-01 12:00:00\n")
    assert main(["check", str(f), "--column", "0", "--tz", "Europe/Berlin"]) == 0


def test_check_errors(tmp_path, capsys):
    f = tmp_path / "x.csv"
    f.write_text("at\n2026-06-01 12:00:00\n")
    assert main(["check", str(f), "--column", "nope", "--tz", "UTC"]) == 2
    assert main(["check", str(f), "--column", "at", "--tz", "Mars/Base"]) == 2
    assert "unknown time zone" in capsys.readouterr().err


def test_resolve(capsys):
    assert main(["resolve", "2026-03-08 02:30", "--tz", "America/New_York"]) == 0
    out = capsys.readouterr().out
    assert "gap" in out and "2026-03-08 03:30:00-04:00" in out and "UTC 2026-03-08 07:30:00" in out
    assert main(["resolve", "2026-03-08 02:30", "--tz", "America/New_York", "--gap", "error"]) == 1
    assert main(["resolve", "2026-11-01 01:30", "--tz", "America/New_York", "--ambiguous", "second"]) == 0
    assert "-05:00" in capsys.readouterr().out


def test_transitions(capsys):
    assert main(["transitions", "Europe/Berlin", "2026"]) == 0
    out = capsys.readouterr().out
    assert "do not exist" in out and "happen twice" in out
    assert main(["transitions", "Asia/Shanghai", "2026"]) == 0
    assert "no offset change" in capsys.readouterr().out
