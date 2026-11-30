"""Spreadsheet serial dates: this tool against LibreOffice Calc.

Ground truth: LibreOffice (an independent implementation, run headless) formats each serial with
TEXT(value; "YYYY-MM-DD HH:MM:SS"), once with the 1900 date system (null date 1899-12-30) and once
with the 1904 system (null date 1904-01-01). Serials are random, 61 to 73050 (1900-03-01 to
2099-12-31) with 0 to 9 decimals; serials below 61 are left out because LibreOffice, unlike Excel,
does not count the nonexistent 1900-02-29 (the unit tests cover that range).

This tool reads the serial as an exact decimal; LibreOffice uses binary floating point. Where the
exact value is a whole second, LibreOffice can land a hair below it and show the second before;
those cases are counted separately (they are checked to be exactly that, nothing else).

usage: python eval/excel_eval.py [N] [seed]      (needs `soffice` on PATH)
"""
from __future__ import annotations

import csv
import datetime as dt
import random
import subprocess
import sys
import tempfile
from pathlib import Path

from localtime_audit.cli import excel_serial

FODS = """<?xml version="1.0" encoding="UTF-8"?>
<office:document xmlns:office="urn:oasis:names:tc:opendocument:xmlns:office:1.0"
 xmlns:table="urn:oasis:names:tc:opendocument:xmlns:table:1.0"
 xmlns:text="urn:oasis:names:tc:opendocument:xmlns:text:1.0"
 xmlns:of="urn:oasis:names:tc:opendocument:xmlns:of:1.2"
 office:version="1.2" office:mimetype="application/vnd.oasis.opendocument.spreadsheet">
<office:body><office:spreadsheet>
<table:calculation-settings><table:null-date table:date-value="{null}"/></table:calculation-settings>
<table:table table:name="s">
{rows}
</table:table></office:spreadsheet></office:body></office:document>
"""


def row(i: int, v: str) -> str:
    return (f'<table:table-row><table:table-cell office:value-type="string"><text:p>{v}</text:p></table:table-cell>'
            f'<table:table-cell office:value-type="float" office:value="{v}"/>'
            f'<table:table-cell table:formula="of:=TEXT([.B{i}];&quot;YYYY-MM-DD HH:MM:SS&quot;)"/></table:table-row>')


def libreoffice(values: list[str], null: str, work: Path) -> list[str]:
    src = work / f"s{null[:4]}.fods"
    src.write_text(FODS.format(null=null, rows="\n".join(row(i, v) for i, v in enumerate(values, 1))), encoding="utf-8")
    subprocess.run(["soffice", "--headless", f"-env:UserInstallation=file://{work}/profile", "--convert-to", "csv", "--outdir", str(work), str(src)],
                   check=True, capture_output=True, timeout=600)
    with open(src.with_suffix(".csv"), encoding="utf-8") as f:
        return [r[2] for r in csv.reader(f)]


def main(n: int, seed: int) -> int:
    rng = random.Random(seed)
    values = []
    for _ in range(n):
        d = rng.choice([0, 0, 1, 2, 3, 4, 5, 6, 7, 8, 9])
        whole = rng.randint(61, 73050)
        values.append(f"{whole}" if d == 0 else f"{whole}.{rng.randrange(10 ** d):0{d}d}")
    wrong = 0
    with tempfile.TemporaryDirectory() as tmp:
        for system, null in (("excel", "1899-12-30"), ("excel-1904", "1904-01-01")):
            ref = libreoffice(values, null, Path(tmp))
            mine = [f"{excel_serial(v, system):%Y-%m-%d %H:%M:%S}" for v in values]
            exact = [excel_serial(v, system) for v in values]
            bad, float_edge = [], 0
            for v, m, r, x in zip(values, mine, ref, exact):
                if m == r:
                    continue
                # LibreOffice computes in binary floating point and truncates to the second: a serial whose exact
                # decimal value is a whole second (26360.6 = 14:24:00) can come out one second early
                if x.microsecond == 0 and r == f"{x - dt.timedelta(seconds=1):%Y-%m-%d %H:%M:%S}":
                    float_edge += 1
                else:
                    bad.append((v, m, r))
            wrong += len(bad)
            print(f"{system:10}  serials {len(values)}  agree with LibreOffice {len(values) - len(bad) - float_edge}  "
                  f"LibreOffice one second early on an exact whole second {float_edge}  other disagreements {len(bad)}")
            for b in bad[:10]:
                print("   serial %s: mine %s, LibreOffice %s" % b)
    return 1 if wrong else 0


if __name__ == "__main__":
    sys.exit(main(int(sys.argv[1]) if len(sys.argv) > 1 else 20000, int(sys.argv[2]) if len(sys.argv) > 2 else 1))
