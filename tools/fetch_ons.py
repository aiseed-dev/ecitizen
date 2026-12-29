#!/usr/bin/env python3
"""UK 統計局(ONS)「National population projections: 2024-based」の
Principal projection (機械可読 Excel 一式) をダウンロードし、
data/raw/ons/ に展開し (git 管理外。あれば取り直さない)、サイトに要る数字だけを
data/legacy/Europe/projection_uk.csv にまとめる (コミットする)。

出典: https://www.ons.gov.uk/peoplepopulationandcommunity/populationandmigration/
      populationprojections/datasets/z1zippedpopulationprojectionsdatafilesuk

usage: python tools/fetch_ons.py
"""
import io
import sys
import zipfile
import urllib.request
from pathlib import Path

import openpyxl

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from citizenlib.eurostat import (  # noqa: E402
    COUNTRY_PROJECTION_YEARS, PROJECTION_AGE_LABELS, write_table,
)

OUT_DIR = ROOT / "data" / "raw" / "ons"
URL = ("https://www.ons.gov.uk/file?uri=/peoplepopulationandcommunity/populationandmigration/"
       "populationprojections/datasets/z1zippedpopulationprojectionsdatafilesuk/2024based/uk1.zip")
USER_AGENT = "Mozilla/5.0 (eCitizenStatic build; https://github.com/aiseed-dev/ecitizen)"
# Principal projection (基準シナリオ) のみ使用。他は感度分析用のため取得しない。
KEEP_FILE = "uk_ppp_machine_readable.xlsx"


def download() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    dest = OUT_DIR / KEEP_FILE
    if dest.exists():
        print(f"{dest} は既に存在します (再取得するには削除してから実行)")
        return
    req = urllib.request.Request(URL, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=120) as resp:
        data = resp.read()
    with zipfile.ZipFile(io.BytesIO(data)) as zf:
        with zf.open(KEEP_FILE) as src, open(dest, "wb") as dst:
            dst.write(src.read())
    print(f"{dest} を取得しました")


_ONS_SEX = {"T": "Persons", "M": "Males", "F": "Females"}


def parse_projection(sex: str) -> list:
    """UK は Eurostat(EUROPOP2023) 対象外のため ONS 2024-based Principal projection
    (5歳階級・年次データ) から 2025・2030・...・2050 を抜き出す。90-94/95-99/
    100-104/105以上 を合算して「90歳以上」に正規化 (DATA_CONTRACT §2.4)。
    """
    path = OUT_DIR / KEEP_FILE
    wb = openpyxl.load_workbook(path, data_only=True, read_only=True)
    ws = wb["Population_in_age_groups"]
    header = next(ws.iter_rows(min_row=1, max_row=1, values_only=True))
    col_for = [header.index(str(y)) for y in COUNTRY_PROJECTION_YEARS]

    by_age = {}
    for row in ws.iter_rows(min_row=2, values_only=True):
        if row[0] != _ONS_SEX[sex]:
            continue
        age_label = row[1]
        by_age[age_label] = [row[c] for c in col_for]
    wb.close()

    all_ages = list(by_age.keys())
    rows = [{"series": "総数",
             "population": [sum(by_age[a][yi] for a in all_ages) for yi in range(len(COUNTRY_PROJECTION_YEARS))]}]

    for label in PROJECTION_AGE_LABELS[1:-1]:  # "総数"と"90歳以上"を除く18区分
        lo = int(label.split("～")[0].replace("歳", ""))
        key = f"{lo} - {lo + 4}"
        rows.append({"series": label, "population": list(by_age[key])})

    old90 = ["90 - 94", "95 - 99", "100 - 104", "105 and over"]
    rows.append({"series": "90歳以上",
                "population": [sum(by_age[k][yi] for k in old90) for yi in range(len(COUNTRY_PROJECTION_YEARS))]})
    return rows


def main() -> None:
    download()
    write_table("projection_uk.csv", PROJECTION_AGE_LABELS, COUNTRY_PROJECTION_YEARS,
                {("UK", s): parse_projection(s) for s in _ONS_SEX})


if __name__ == "__main__":
    main()
