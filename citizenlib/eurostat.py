"""Country(海外)ページの人口: 実績は Eurostat、将来推計は Eurostat (英国だけ ONS)。

data/legacy/Europe/ の 3 つの CSV を読む:
  population.csv     Eurostat demo_pjangroup  (tools/fetch_eurostat.py)
  projection.csv     Eurostat proj_23np       (同上。英国は対象外)
  projection_uk.csv  ONS 2024-based Principal projection (tools/fetch_ons.py)
1行 = 国 × 男女 (T 計、M 男、F 女) × 年。空の所は、元の表に数字が無い。

出力は DATA_CONTRACT §2.4 の census(Ages2, 20行)/projection(20行) と同じ shape。
"""
import csv
from functools import cache
from pathlib import Path

from . import masters

DATA_DIR = Path(__file__).resolve().parent.parent / "data" / "legacy" / "Europe"
KEYS = ["geo", "sex", "year"]

# countrycode.json のコード -> Eurostat/ONS の geo コード ("EU" だけ集計コードに読み替え)
GEO_CODES = {c: ("EU27_2020" if c == "EU" else c)
             for c in masters.COUNTRY_CODE if c != "JP"}

# Ages2 準拠の20区分 (総数を含む)
CENSUS_AGE_LABELS = [
    "総数", "0～4歳", "5～9歳", "10～14歳", "15～19歳", "20～24歳", "25～29歳",
    "30～34歳", "35～39歳", "40～44歳", "45～49歳", "50～54歳", "55～59歳",
    "60～64歳", "65～69歳", "70～74歳", "75～79歳", "80～84歳", "85歳以上", "年齢不詳",
]

# projection (5歳階級・90歳以上まで分離、19区分+総数=20行。旧仕様のまま)
PROJECTION_AGE_LABELS = [
    "総数", "0～4歳", "5～9歳", "10～14歳", "15～19歳", "20～24歳", "25～29歳",
    "30～34歳", "35～39歳", "40～44歳", "45～49歳", "50～54歳", "55～59歳",
    "60～64歳", "65～69歳", "70～74歳", "75～79歳", "80～84歳", "85～89歳", "90歳以上",
]

# Country(海外)の将来推計は2020年の基準値が存在しない(EUROPOP2023は2022年始まり、
# ONS 2024年基準は2024年始まり)ため、City/Pref/JP とは別に5年刻み6点で統一する。
COUNTRY_PROJECTION_YEARS = [2025, 2030, 2035, 2040, 2045, 2050]


@cache
def _table(name: str) -> dict:
    """{(国, 男女): 年の順の行}"""
    table = {}
    with (DATA_DIR / name).open(encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f):
            table.setdefault((r["geo"], r["sex"]), []).append(r)
    return table


def _series(name: str, geo: str, sex: str, labels: list) -> list:
    years = _table(name)[geo, sex]
    return [{"series": a, "population": [int(r[a]) if r[a] else None for r in years]} for a in labels]


def load_census(geo: str, sex: str = "T") -> list:
    """20行×9列 (1980-2020)。元の表に値が無い所は None。

    80～84歳と85歳以上に分かれていない年は、80歳以上の値が「85歳以上」の行にある
    (キプロス 1985・1990、イタリア 1980。ページに注記する)。
    """
    return _series("population.csv", geo, sex, CENSUS_AGE_LABELS)


def load_projection(geo: str, sex: str = "T") -> list:
    """20行×6列 (2025-2050)。"""
    name = "projection_uk.csv" if geo == "UK" else "projection.csv"
    return _series(name, geo, sex, PROJECTION_AGE_LABELS)


def write_table(name: str, labels: list, years: list, tables: dict) -> None:
    """{(国, 男女): 20行の series} を CSV に書く (tools/ から使う)。"""
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    with (DATA_DIR / name).open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(KEYS + labels)
        for (geo, sex), rows in tables.items():
            assert [r["series"] for r in rows] == labels, geo
            for i, year in enumerate(years):
                w.writerow([geo, sex, year] + [r["population"][i] for r in rows])
    print(f"{name} {len(tables) * len(years)} 行")
