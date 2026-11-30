import datetime as dt

import pytest

from localtime_audit.cli import excel_serial, main, parse_local

EX = __import__("pathlib").Path(__file__).resolve().parents[1] / "examples"


@pytest.mark.parametrize("serial,want", [
    ("1", "1900-01-01 00:00:00"), ("59", "1900-02-28 00:00:00"), ("61", "1900-03-01 00:00:00"),
    ("1462", "1904-01-01 00:00:00"), ("45000", "2023-03-15 00:00:00"), ("46089.5", "2026-03-08 12:00:00"),
    ("26360.6", "1972-03-02 14:24:00"), ("46089.999999999", "2026-03-08 23:59:59"),
])
def test_excel_1900(serial, want):
    assert f"{excel_serial(serial):%Y-%m-%d %H:%M:%S}" == want


def test_excel_1904():
    with pytest.raises(ValueError, match="after 9999"):
        excel_serial("2957004", "excel-1904")
    assert excel_serial("0", "excel-1904") == dt.datetime(1904, 1, 1)
    assert excel_serial("1462", "excel-1904") == dt.datetime(1908, 1, 2)
    assert excel_serial("44627.75", "excel-1904") == excel_serial(str(44627 + 1462) + ".75")


def test_excel_fraction_is_exact():
    assert excel_serial("0.5", "excel-1904") == dt.datetime(1904, 1, 1, 12)
    assert excel_serial("46089.0000005787") == dt.datetime(2026, 3, 8, 0, 0, 0, 50000)


@pytest.mark.parametrize("bad", ["60", "0", "0.5", "-1", "1e5", "abc", "46089,5", "3000000", "2958466"])
def test_excel_refused(bad):
    with pytest.raises(ValueError):
        excel_serial(bad)


def test_format_list_first_that_fits():
    fmts = ["%d.%m.%Y %H:%M", "%Y-%m-%d %H:%M"]
    assert parse_local("29.03.2026 02:30", fmts) == dt.datetime(2026, 3, 29, 2, 30)
    assert parse_local("2026-03-29 02:30", fmts) == dt.datetime(2026, 3, 29, 2, 30)
    with pytest.raises(ValueError, match="matches none"):
        parse_local("03/29/2026", fmts)


def test_format_list_refuses_when_formats_disagree():
    with pytest.raises(ValueError, match="reads differently"):
        parse_local("03/04/2026 02:30", ["%d/%m/%Y %H:%M", "%m/%d/%Y %H:%M"])
    # same reading under both: fine
    assert parse_local("04/04/2026 02:30", ["%d/%m/%Y %H:%M", "%m/%d/%Y %H:%M"]) == dt.datetime(2026, 4, 4, 2, 30)


def test_format_list_with_excel():
    assert parse_local("46089.5", ["%Y-%m-%d", "excel"]) == dt.datetime(2026, 3, 8, 12)
    assert parse_local("2026-03-08", ["%Y-%m-%d", "excel"]) == dt.datetime(2026, 3, 8)


def test_tz_column_example(capsys):
    assert main(["check", str(EX / "shifts.csv"), "--column", "starts_at", "--tz-column", "site_tz", "--tz", "Europe/Berlin"]) == 1
    assert capsys.readouterr().out == (EX / "shifts.out.txt").read_text()


def test_tz_column_without_fallback(tmp_path, capsys):
    f = tmp_path / "x.csv"
    f.write_text("at,zone\n2026-06-01 12:00,UTC\n2026-06-01 12:00,\n")
    assert main(["check", str(f), "--column", "at", "--tz-column", "zone"]) == 1
    out = capsys.readouterr().out
    assert "row 3: no time zone in column 'zone' and no --tz fallback" in out and "1 ok" in out


def test_tz_column_by_index_and_errors(tmp_path, capsys):
    f = tmp_path / "x.csv"
    f.write_text("at,zone\n2026-03-29 02:30,Europe/Berlin\n")
    assert main(["check", str(f), "--column", "0", "--tz-column", "1"]) == 1
    assert "does not exist in Europe/Berlin" in capsys.readouterr().out
    assert main(["check", str(f), "--column", "at"]) == 2
    assert "give --tz" in capsys.readouterr().err
    assert main(["check", str(f), "--column", "at", "--tz-column", "nope"]) == 2


def test_serials_example(capsys):
    assert main(["check", str(EX / "serials.csv"), "--column", "exported", "--tz", "America/New_York", "--format", "excel"]) == 1
    assert capsys.readouterr().out == (EX / "serials.out.txt").read_text()


def test_resolve_accepts_format_list(capsys):
    assert main(["resolve", "46089.104166667", "--tz", "America/New_York", "--format", "excel"]) == 0
    assert "gap" in capsys.readouterr().out
