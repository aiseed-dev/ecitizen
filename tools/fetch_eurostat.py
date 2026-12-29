#!/usr/bin/env python3
"""Eurostat から Country(海外)ページ用の census/projection を1回限り取得し、
data/raw/eurostat/ にキャッシュし (git 管理外)、サイトに要る数字だけを
data/legacy/Europe/ の population.csv と projection.csv にまとめる (コミットする)。

- census: demo_pjangroup (男女，年齢(5歳階級)別人口。年次実績値、appId不要)
- projection: proj_23np (EUROPOP2023、1歳刻み。基準シナリオ BSL のみ取得)

男女計(T)・男(M)・女(F)を1回のリクエストにまとめて取得する
(CountryPyramid 用。sex 次元を複数指定可能)。

出典:
  https://ec.europa.eu/eurostat/databrowser/view/demo_pjangroup
  https://ec.europa.eu/eurostat/databrowser/view/proj_23np

usage: python tools/fetch_eurostat.py [--use-raw]
"""
import argparse
import json
import re
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from citizenlib.eurostat import (  # noqa: E402
    CENSUS_AGE_LABELS, COUNTRY_PROJECTION_YEARS, GEO_CODES, PROJECTION_AGE_LABELS, write_table,
)
from citizenlib.population import COUNTRY_CENSUS_YEARS  # noqa: E402

OUT_DIR = ROOT / "data" / "raw" / "eurostat"
API_BASE = "https://ec.europa.eu/eurostat/api/dissemination/statistics/1.0/data"
USER_AGENT = "Mozilla/5.0 (eCitizenStatic build; https://github.com/aiseed-dev/ecitizen)"
SEXES = ["T", "M", "F"]


def _get(dataset: str, params: dict, geos: list) -> dict:
    query = (urllib.parse.urlencode(params)
            + "".join(f"&geo={g}" for g in geos)
            + "".join(f"&sex={s}" for s in SEXES))
    url = f"{API_BASE}/{dataset}?{query}"
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=60) as resp:
        body = json.loads(resp.read().decode("utf-8"))
    if body.get("error"):
        raise RuntimeError(f"Eurostat API エラー ({dataset}): {body['error']}")
    return body


def fetch_census() -> None:
    """demo_pjangroup: 年ごとに32地域分(EU集計込み)×男女計/男/女を一括取得。"""
    geos = list(GEO_CODES.values())
    by_year = {}
    for year in COUNTRY_CENSUS_YEARS:
        body = _get("demo_pjangroup", {"format": "JSON", "lang": "EN", "time": year}, geos)
        by_year[year] = body
        print(f"census {year}年 取得完了")
        time.sleep(0.3)
    (OUT_DIR / "census.json").write_text(json.dumps(by_year), encoding="utf-8")


def fetch_projection() -> None:
    """proj_23np: 年ごとに一括取得 (UK は EUROPOP2023 対象外なので自動的に除外される)。"""
    geos = [g for code, g in GEO_CODES.items() if code != "UK"]
    by_year = {}
    for year in COUNTRY_PROJECTION_YEARS:
        body = _get("proj_23np", {"format": "JSON", "lang": "EN", "projection": "BSL", "time": year}, geos)
        by_year[year] = body
        print(f"projection {year}年 取得完了")
        time.sleep(0.3)
    (OUT_DIR / "projection.json").write_text(json.dumps(by_year), encoding="utf-8")


# demo_pjangroup の age コード (CENSUS_AGE_LABELS の順)
CENSUS_AGE_CODES = [
    "TOTAL", "Y_LT5", "Y5-9", "Y10-14", "Y15-19", "Y20-24", "Y25-29", "Y30-34",
    "Y35-39", "Y40-44", "Y45-49", "Y50-54", "Y55-59", "Y60-64", "Y65-69",
    "Y70-74", "Y75-79", "Y80-84", "Y_GE85", "UNK",
]


def _flat_index(body: dict, **selectors) -> int:
    ids = body["id"]
    sizes = body["size"]
    idx = 0
    for dim_i, key in enumerate(ids):
        cat_index = body["dimension"][key]["category"]["index"]
        idx = idx * sizes[dim_i] + cat_index[selectors[key]]
    return idx


def parse_census(geo: str, sex: str) -> list:
    """DATA_CONTRACT §2.4 の census (Ages2, 20行×9列, 1980-2020)。

    Eurostat に値が無い所は None。85歳以上だけ無い年は Y_GE80 - Y80-84 で補う (EU 2015・2020)。
    80～84歳も無い年は、80歳以上の値を「85歳以上」の行に入れる (キプロス 1985・1990、
    イタリア 1980。ページに注記する)。
    """
    by_year = json.loads((OUT_DIR / "census.json").read_text(encoding="utf-8"))
    rows = [{"series": label, "population": []} for label in CENSUS_AGE_LABELS]
    for year in sorted(by_year, key=int):
        body = by_year[year]
        v = {}
        for code in CENSUS_AGE_CODES + ["Y_GE80"]:
            idx = _flat_index(body, freq="A", unit="NR", sex=sex, age=code, geo=geo, time=year)
            v[code] = body["value"].get(str(idx))
        if v["Y_GE85"] is None and v["Y_GE80"] is not None:
            v["Y_GE85"] = v["Y_GE80"] - (v["Y80-84"] or 0)
        for row, code in zip(rows, CENSUS_AGE_CODES):
            row["population"].append(None if v[code] is None else int(v[code]))
    return rows


def _one_year_age_index(code: str) -> int | None:
    """proj_23np の1歳刻みコード ("Y_LT1","Y1".."Y99","Y_GE100") → 年齢(0-100)。"""
    if code == "Y_LT1":
        return 0
    if code == "Y_GE100":
        return 100
    m = re.fullmatch(r"Y(\d+)", code)
    return int(m.group(1)) if m else None


def parse_projection(geo: str, sex: str) -> list:
    """DATA_CONTRACT §2.4 の projection (20行×6列, 2025-2050)。

    proj_23np は1歳刻みのため5歳階級に合算する (0～4歳, ..., 85～89歳, 90歳以上)。
    """
    by_year = json.loads((OUT_DIR / "projection.json").read_text(encoding="utf-8"))
    years = sorted(by_year, key=int)
    rows = [{"series": label, "population": [0] * len(years)} for label in PROJECTION_AGE_LABELS]

    for yi, year in enumerate(years):
        body = by_year[year]
        age_index = body["dimension"]["age"]["category"]["index"]
        total_idx = _flat_index(body, freq="A", projection="BSL", sex=sex, age="TOTAL",
                                unit="PER", geo=geo, time=year)
        rows[0]["population"][yi] = int(body["value"].get(str(total_idx), 0))
        for code in age_index:
            age = _one_year_age_index(code)
            if age is None:
                continue
            bucket = 19 if age >= 90 else (age // 5 + 1)  # 90+ は行19、他は0-4→行1 ...
            idx = _flat_index(body, freq="A", projection="BSL", sex=sex, age=code,
                              unit="PER", geo=geo, time=year)
            v = body["value"].get(str(idx))
            if v is not None:
                rows[bucket]["population"][yi] += int(v)
    return rows


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--use-raw", action="store_true", help="API を呼ばず data/raw/eurostat/ から作る")
    args = ap.parse_args()
    if not args.use_raw:
        OUT_DIR.mkdir(parents=True, exist_ok=True)
        fetch_census()
        fetch_projection()
    geos = list(GEO_CODES.values())
    write_table("population.csv", CENSUS_AGE_LABELS, COUNTRY_CENSUS_YEARS,
                {(g, s): parse_census(g, s) for g in geos for s in SEXES})
    write_table("projection.csv", PROJECTION_AGE_LABELS, COUNTRY_PROJECTION_YEARS,
                {(g, s): parse_projection(g, s) for g in geos if g != "UK" for s in SEXES})


if __name__ == "__main__":
    main()
