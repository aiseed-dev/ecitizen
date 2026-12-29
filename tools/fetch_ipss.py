#!/usr/bin/env python3
"""IPSS「日本の地域別将来推計人口(令和5(2023)年推計)」の都道府県別 Excel を
data/raw/ipss/ に取り (git 管理外。ある物は取り直さない)、サイトに要る数字だけを
data/legacy/Projection2023/population.csv にまとめる (コミットする)。

出典: https://www.ipss.go.jp/pp-shicyoson/j/shicyoson23/3kekka/Municipalities.asp

元の表は 1 シート = 1 自治体 (名前は "{コード}_{名称}"。先頭は都道府県計)。
列は 0-7=男女計 (ラベル+7年)、9-16=男、18-25=女。政令指定都市の区は入れない。

usage: python tools/fetch_ipss.py [--force]
"""
import argparse
import csv
import sys
import time
import urllib.request
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import openpyxl

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from citizenlib.ipss import AGES, PROJECTION_YEARS  # noqa: E402
from citizenlib.masters import CITY_DIC, IPSS_CODE_TRANS, PREF_CODE  # noqa: E402

RAW_DIR = ROOT / "data" / "raw" / "ipss"
OUT = ROOT / "data" / "legacy" / "Projection2023" / "population.csv"
BASE_URL = "https://www.ipss.go.jp/pp-shicyoson/j/shicyoson23/3kekka/Municipalities/{pref}.xlsx"
USER_AGENT = "Mozilla/5.0 (eCitizenStatic build; https://github.com/aiseed-dev/ecitizen)"
BLOCKS = {"0": 0, "1": 9, "2": 18}  # 男女計、男、女のラベルの列
LABELS = ["総数"] + AGES[:-1] + ["95歳～"]


def download(force: bool) -> None:
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    for pref in PREF_CODE:
        dest = RAW_DIR / f"{pref}.xlsx"
        if dest.exists() and not force:
            continue
        req = urllib.request.Request(BASE_URL.format(pref=pref), headers={"User-Agent": USER_AGENT})
        with urllib.request.urlopen(req, timeout=30) as resp:
            dest.write_bytes(resp.read())
        print(f"{pref}.xlsx 取得完了")
        time.sleep(0.3)  # 常識的なアクセス間隔


def rows_of(pref: str) -> list:
    wanted = {IPSS_CODE_TRANS.get(c, c) for c in CITY_DIC} | {pref + "000"}
    wb = openpyxl.load_workbook(RAW_DIR / f"{pref}.xlsx", data_only=True, read_only=True)
    out = []
    for sheet in wb.sheetnames:
        code, name = sheet.split("_", 1)
        code = code.zfill(5)
        if code not in wanted:
            continue
        cells = {}
        for row in wb[sheet].iter_rows(values_only=True):
            for sex, col in BLOCKS.items():
                if row[col] is not None:
                    cells[sex, str(row[col]).strip()] = row[col + 1:col + 8]
        for i, year in enumerate(PROJECTION_YEARS):
            v = {s: [cells[s, a][i] for a in LABELS] for s in BLOCKS}
            assert all(type(x) is int for s in v for x in v[s]), (code, year)
            assert all(sum(v[s][1:]) == v[s][0] for s in v), (code, year)
            assert [a + b for a, b in zip(v["1"], v["2"])] == v["0"], (code, year)
            out += [[code, name, s, year] + v[s][1:] for s in ("1", "2")]
    wb.close()
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--force", action="store_true", help="既にある Excel も取り直す")
    args = ap.parse_args()
    download(args.force)
    with ProcessPoolExecutor(8) as ex:
        rows = [r for part in ex.map(rows_of, PREF_CODE) for r in part]
    OUT.parent.mkdir(parents=True, exist_ok=True)
    with OUT.open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["code", "name", "sex", "year"] + AGES)
        w.writerows(rows)
    print(f"{OUT.relative_to(ROOT)} {len(rows)} 行、{len({r[0] for r in rows})} 地域")


if __name__ == "__main__":
    main()
