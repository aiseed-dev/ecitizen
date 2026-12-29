#!/usr/bin/env python3
"""令和7年(2025年)国勢調査の結果を e-Stat API から取り、data/legacy/Census2025/ に置く。

出力 (確定した統計なので git で管理する。サイトのビルドはこの CSV だけを読む):
  age2025.csv      男女・5歳階級別人口 (2025年、不詳補完値)   表 0004066183
  age2020.csv      同 (2020年、不詳補完値の遡及集計)          表 0004031835
  summary2025.csv  2020年の人口(組替)、増減、面積、人口密度   表 0004065882
行は全国、都道府県、市区町村 (東京都の特別区を含む。政令市の区と、合併前の旧市町村は除く)。

usage: python tools/fetch_census2025.py [--use-raw]
"""
import argparse
import csv
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from citizenlib.estat import EstatClient  # noqa: E402

RAW = ROOT / "data" / "raw" / "census2025"
OUT = ROOT / "data" / "legacy" / "Census2025"
AGES = [f"{n:02d}" for n in range(23)]  # 総数、0～4歳 … 100歳以上、年齢「不詳」
AGE_TABLES = {"age2025": "0004066183", "age2020": "0004031835"}
SUMMARY_TABLE = "0004065882"
AREA_LEVELS = {"1", "2", "4", "6"}  # 全国、都道府県、市と特別区、町村


def aslist(v):
    return v if isinstance(v, list) else [v]


def fetch(table: str, use_raw: bool, **params) -> dict:
    """1つの表を最後のページまで取り、{class: {code: item}} と values を返す。"""
    path = RAW / f"{table}.json"
    if use_raw:
        return json.loads(path.read_text(encoding="utf-8"))
    client = EstatClient.from_secrets()
    values, start = [], 1
    while start:
        body = client.get_stats_data(table, startPosition=start, **params)["STATISTICAL_DATA"]
        values += aslist(body["DATA_INF"]["VALUE"])
        start = body["RESULT_INF"].get("NEXT_KEY")
    total = int(body["RESULT_INF"]["TOTAL_NUMBER"])
    if len(values) != total:
        raise SystemExit(f"{table}: {len(values)} 件しか取れていません (全部で {total} 件)")
    data = {"open": body["TABLE_INF"].get("OPEN_DATE"), "values": values, "classes": {
        o["@id"]: {c["@code"]: c for c in aslist(o["CLASS"])}
        for o in aslist(body["CLASS_INF"]["CLASS_OBJ"])}}
    RAW.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    return data


def write_csv(name: str, header: list, rows: list) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    with (OUT / f"{name}.csv").open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(header)
        w.writerows(rows)
    print(f"{name}.csv {len(rows)} 行")


def areas_of(data: dict) -> dict:
    return {c: a["@name"] for c, a in data["classes"]["area"].items()
            if a["@level"] in AREA_LEVELS}


def number(v: str) -> str:
    """「-」(該当なし) は 0 人。ほかの記号は、見落とさないように止める。"""
    if v == "-":
        return "0"
    float(v)
    return v


def save_age(name: str, data: dict) -> None:
    ages = data["classes"]["cat03"]
    cells = {(v["@area"], v["@cat02"], v["@cat03"]): number(v["$"]) for v in data["values"]}
    rows = [[code, area, sex] + [cells[code, sex, a] for a in AGES]
            for code, area in areas_of(data).items() for sex in ("0", "1", "2")]
    write_csv(name, ["code", "name", "sex"] + [ages[a]["@name"] for a in AGES], rows)


def save_summary(data: dict) -> None:
    tabs = data["classes"]["tab"]
    cells = {(v["@area"], v["@tab"]): v["$"] for v in data["values"]}
    rows = [[code, area] + [cells.get((code, t), "") for t in tabs]
            for code, area in areas_of(data).items()]
    write_csv("summary2025", ["code", "name"] + [t["@name"] for t in tabs.values()], rows)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--use-raw", action="store_true", help="API を呼ばず data/raw/census2025/ から作る")
    args = ap.parse_args()
    with ThreadPoolExecutor(3) as ex:
        ages = {n: ex.submit(fetch, t, args.use_raw, cdCat01="0", cdCat03=",".join(AGES))
                for n, t in AGE_TABLES.items()}
        summary = ex.submit(fetch, SUMMARY_TABLE, args.use_raw)
        for name, job in ages.items():
            save_age(name, job.result())
        save_summary(summary.result())


if __name__ == "__main__":
    main()
