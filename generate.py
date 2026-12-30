#!/usr/bin/env python3
"""描画層ドライバ (DESIGN.md §3)。data/ から public/ を生成する。

usage:
  python generate.py --clean                 # 全 1,741 市町村
  python generate.py --codes 01100 13104     # 指定市町村のみ (開発用)
  python generate.py --limit 20              # 先頭 N 件のみ (開発用)
"""
import argparse
import datetime
import hashlib
import html as html_lib
import json
import re
import shutil
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, StrictUndefined

from citizenlib import masters, rankings
from citizenlib.charts import (
    SOURCE_NOTE_EUROSTAT, SOURCE_NOTE_IPSS, age4_stack_svg, city_pyramid_svg, city_stack_svg,
    cpi_line_svg,
)
from citizenlib.eurostat import COUNTRY_PROJECTION_YEARS as EUROSTAT_PROJECTION_YEARS
from citizenlib.filters import FILTERS, f1
from citizenlib.population import (
    CENSUS_YEARS, CHART_PROJECTION_YEARS, COUNTRY_CENSUS_YEARS, PROJECTION_YEARS, age4_series,
    countrydata_series, stacked_series,
)
from citizenlib.xlsx import write_tables

ROOT = Path(__file__).resolve().parent
DEFAULT_SOURCE = ROOT / "data" / "legacy"
PUBLIC = ROOT / "public"
DATA_CITY = ROOT / "data" / "population" / "city"
DATA_PREF = ROOT / "data" / "population" / "pref"
DATA_COUNTRY = ROOT / "data" / "population" / "country"
DATA_PYRAMID = ROOT / "data" / "population" / "pyramid" / "city"
DATA_PREF_PYRAMID = ROOT / "data" / "population" / "pyramid" / "pref"
DATA_COUNTRY_PYRAMID = ROOT / "data" / "population" / "pyramid" / "country"
DATA_RANKINGS = ROOT / "data" / "rankings"
STATDB_WEB = ROOT / "statdb_app" / "build" / "web" / "index.html"

# city ページ指数表の行定義 (pct=True は f1 書式)
INDEX_ROWS = [
    {"label": "年少人口", "key": "young", "pct": False},
    {"label": "年少人口割合(%)", "key": "young_pct", "pct": True},
    {"label": "生産年齢人口", "key": "working", "pct": False},
    {"label": "生産年齢人口割合(%)", "key": "working_pct", "pct": True},
    {"label": "老年人口", "key": "old", "pct": False},
    {"label": "老年人口割合(%)", "key": "old_pct", "pct": True},
    {"label": "後期老年人口", "key": "old_old", "pct": False},
    {"label": "後期老年人口割合(%)", "key": "old_old_pct", "pct": True},
    {"label": "年少人口指数", "key": "young_index", "pct": True},
    {"label": "老年人口指数", "key": "old_index", "pct": True},
    {"label": "従属人口指数", "key": "dependency_index", "pct": True},
    {"label": "老年化指数", "key": "aging_index", "pct": True},
]

REDIRECTS = """\
# 旧 X-12-ARIMA 記事はアーカイブへ (DESIGN.md §19)
/x-12-arima/win-x-12* /x-12-arima/archive/win-x-12/ 301
/x-12-arima/gdp* /x-12-arima/archive/gdp/ 301
/x-12-arima/x-12-arima-examples* /x-12-arima/archive/x-12-arima-examples/ 301
/x-12-arima/x-12-arima* /x-12-arima/archive/x-12-arima/ 301
# 旧 Living 配下は統合CPIページへ
/Living/CpiJapan* /Living/Cpi/ 301
/Living/CpiTokyoKubu* /Living/Cpi/ 301
/Living/CpiForSelectedAreas* /Living/Cpi/ 301
# 旧 Aging2015/Young2015 (e-Stat直叩き) は2025年版へ
/Population/Aging2015* /Population/Aging2025/ 301
/Population/Young2015* /Population/Young2025/ 301
/population/Aging2015* /Population/Aging2025/ 301
/population/Young2015* /Population/Young2025/ 301
# The short pages at /Lg and /Lc are not carried over
/Lg /Lg/Map 301
/Lg/ /Lg/Map 301
/lg /Lg/Map 301
/lg/ /Lg/Map 301
/Lc /Lc/Mame/ 301
/Lc/ /Lc/Mame/ 301
# The migration pages showed only zeros on the old site, and are not carried over
/Population/Migration* /Population/ 301
/Population/YoungMigration* /Population/ 301
/Population/Population2015Pre* /Population/Population2015/popu/ 301
/fertility-rate-and-gdp* /gdp/fertility-rate-and-gdp/ 301
# 旧サイトの RedirectToActionPermanent (市町村合併)
/Population/City/03305 /Population/City/03216 301
/Population/City/04423 /Population/City/04216 301
/Population/City/09367 /Population/City/09203 301
/Population/CityPyramid/03305 /Population/CityPyramid/03216 301
/Population/CityPyramid/04423 /Population/CityPyramid/04216 301
/Population/CityPyramid/09367 /Population/CityPyramid/09203 301
# 那珂川市 (2018-10-01 市制施行) の新しいコード
/Population/City/40231 /Population/City/40305 302
/Population/CityPyramid/40231 /Population/CityPyramid/40305 302
# 3D グラフは廃止 (K10)
/Population/City3d/* /Population/City/:splat 301
/Population/Prefecture3D/* /Population/Prefecture/:splat 301
/Population/Country3D/* /Population/Country/:splat 301
/Population2010/Census2010 /Population/Census2010 301
"""

HEADERS = """\
# 人口系データは確定済みのため長期キャッシュ
/Lg/Map/data/*
  Cache-Control: public, max-age=86400
/Population/CityData/*
  Cache-Control: public, max-age=86400
/Population/CityList/*
  Cache-Control: public, max-age=86400
/Population/PrefData/*
  Cache-Control: public, max-age=86400
/Population/CountryData/*
  Cache-Control: public, max-age=86400
# Statdb カタログ (スナップショット。再取得までは不変)
/Statdb/data/*
  Cache-Control: public, max-age=86400
/css/*
  Cache-Control: public, max-age=86400
/js/*
  Cache-Control: public, max-age=86400
/images/*
  Cache-Control: public, max-age=604800
"""

# ワーカープロセス内で初期化されるグローバル
_env = None
_ctx_common = None


def make_env() -> Environment:
    env = Environment(loader=FileSystemLoader(ROOT / "templates"),
                      autoescape=True, undefined=StrictUndefined)
    env.filters.update(FILTERS)
    return env


def load_config(path: Path) -> dict:
    defaults = {"ga4_id": "", "adsense": False, "adsense_client": "",
                "adsense_slot_banner": "", "adsense_slot_rect": ""}
    if path.exists():
        defaults.update(json.loads(path.read_text(encoding="utf-8")))
    # 広告は休止中 (2026-12-30、DESIGN.md K6)。"adsense": true で戻る。ads.txt は休止中も置く
    defaults["adsense"] = bool(defaults["adsense"] and defaults["adsense_client"])
    # The menu and the home page link to the explorer only when it is built
    defaults["statdb"] = STATDB_WEB.exists()
    # CSS、JS、画像はキャッシュされるので、中身が変わったら URL も変える
    digest = hashlib.sha256()
    for d in ("css", "js", "images"):
        for p in sorted((ROOT / "assets" / d).iterdir()):
            digest.update(p.read_bytes())
    defaults["asset_hash"] = digest.hexdigest()[:8]
    return defaults


def write_text(rel: str, text: str) -> None:
    path = PUBLIC / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def compact_json(obj) -> str:
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":"))


def _init_worker(config: dict, build_year: int, cityinfo: dict) -> None:
    global _env, _ctx_common
    _env = make_env()
    _ctx_common = {
        "config": config,
        "build_year": build_year,
        "nav_active": "population",
        "prefs": masters.PREF_CODE,
        "countries": masters.COUNTRY_CODE,
        "ages2": masters.AGES2,
        "ages3": masters.AGES3,
        "index_rows": INDEX_ROWS,
        "_cityinfo": cityinfo,
    }


def population_xlsx(model: dict, census_years: list, proj_years: list) -> None:
    """ページの2つの表 (実績と将来推計) を xlsx にする。旧サイトの xls の代わり。"""
    japan = model.get("is_jp", True)  # 市町村と都道府県のモデルには無い
    if japan:
        notes = ("出典: 国勢調査 (総務省) を加工。2020年と2025年は不詳補完値",
                 "出典: 日本の地域別将来推計人口 (令和5(2023)年推計) (国立社会保障・人口問題研究所) を加工")
    else:
        notes = ("出典: Eurostat「Population on 1 January」(demo_pjangroup) を加工",
                 "出典: ONS「National population projections: 2024-based」を加工" if model["code"] == "UK"
                 else "出典: Eurostat「EUROPOP2023」(基準シナリオ) を加工")
    n = len(census_years)
    tables = []
    for sheet, caption, rows, years, index, note in (
            ("実績", "人口の推移", model["census"], census_years, model["index"][:n], notes[0]),
            ("将来推計", "将来推計人口", model["projection"], proj_years, model["index"][n:], notes[1])):
        if not rows:
            continue
        lines = [(r["series"], r["population"], False) for r in rows]
        for row in INDEX_ROWS:
            values = [e[row["key"]] for e in index]
            if row["pct"]:  # ページと同じ丸め方
                values = [None if v is None else float(f1(v)) for v in values]
            lines.append((row["label"], values, row["pct"]))
        assert all(len(v) == len(years) for _, v, _ in lines), model["code"]
        tables.append({"sheet": sheet, "caption": caption, "years": years, "rows": lines, "note": note})
    write_tables(PUBLIC / "Population" / "Xlsx" / f"{model['code']}.xlsx",
                 model.get("pref_name", "") + model["name"], tables)


def drop_empty_years(series: list, years: list) -> tuple:
    """年齢別の数字が無い年をグラフから外す (Eurostat に総数しか無い年)。"""
    n = len(years)
    data = [(list(s["data"]) + [None] * n)[:n] for s in series]  # 年齢不詳は実績の年だけ
    keep = [i for i in range(n) if any(d[i] for d in data)]
    return ([dict(s, data=[d[i] for i in keep]) for s, d in zip(series, data)],
            [years[i] for i in keep])


def _build_city(code: str) -> str:
    """1 市町村分: City + CityPyramid の HTML と CityData JSON を生成 (ワーカープロセスで実行)。"""
    model = json.loads((DATA_CITY / f"{code}.json").read_text(encoding="utf-8"))
    series = stacked_series(model)
    write_text(f"Population/CityData/{code}.json", compact_json(series))

    # グラフは fukushima でも常に15点に揃える。
    # stacked_series 側も None で同じ数にしている (citizenlib/population.py 参照)
    chart_years = CENSUS_YEARS + CHART_PROJECTION_YEARS

    ctx = dict(_ctx_common)
    ctx.update({
        "m": model,
        "census_years": CENSUS_YEARS,
        "page_title": f"{model['pref_name']}{model['name']} - 市町村別の5歳年齢階級別人口の推移",
        "chart_svg": city_stack_svg(model["name"], series, chart_years),
        "pref_cities": masters.cities_of_pref(model["pref"]),
        "info": ctx["_cityinfo"].get(code),
    })
    population_xlsx(model, CENSUS_YEARS, PROJECTION_YEARS)
    html = _env.get_template("population/city.html").render(ctx)
    write_text(f"Population/City/{code}/index.html", html)

    pyramid = json.loads((DATA_PYRAMID / f"{code}.json").read_text(encoding="utf-8"))
    svgs = [(y["year"], y["kind"],
             city_pyramid_svg(model["name"], y["year"], y["male"], y["female"], pyramid["max_value"]))
            for y in pyramid["years"]]
    ctx = dict(_ctx_common)
    ctx.update({
        "m": model,
        "pyramid": pyramid,
        "svgs": svgs,
        "census_years": CENSUS_YEARS,
        "page_title": f"{model['pref_name']}{model['name']} - 市町村別の男女別5歳年齢階級別人口 人口ピラミッド",
        "pref_cities": masters.cities_of_pref(model["pref"]),
    })
    html = _env.get_template("population/city_pyramid.html").render(ctx)
    write_text(f"Population/CityPyramid/{code}/index.html", html)
    return code


def _build_pref(pref: str) -> str:
    model = json.loads((DATA_PREF / f"{pref}.json").read_text(encoding="utf-8"))
    series = stacked_series(model)
    write_text(f"Population/PrefData/{pref}.json", compact_json(series))
    chart_years = CENSUS_YEARS + CHART_PROJECTION_YEARS

    ctx = dict(_ctx_common)
    ctx.update({
        "m": model,
        "census_years": CENSUS_YEARS,
        "page_title": f"{model['name']} - 都道府県別の5歳年齢階級別人口の推移",
        "chart_svg": city_stack_svg(model["name"], series, chart_years),
    })
    population_xlsx(model, CENSUS_YEARS, PROJECTION_YEARS)
    html = _env.get_template("population/prefecture.html").render(ctx)
    write_text(f"Population/Prefecture/{pref}/index.html", html)

    pyramid = json.loads((DATA_PREF_PYRAMID / f"{pref}.json").read_text(encoding="utf-8"))
    svgs = [(y["year"], y["kind"],
             city_pyramid_svg(model["name"], y["year"], y["male"], y["female"], pyramid["max_value"]))
            for y in pyramid["years"]]
    ctx = dict(_ctx_common)
    ctx.update({
        "m": model,
        "pyramid": pyramid,
        "svgs": svgs,
        "census_years": CENSUS_YEARS,
        "page_title": f"{model['name']} - 都道府県別の男女別5歳年齢階級別人口 人口ピラミッド",
    })
    html = _env.get_template("population/pref_pyramid.html").render(ctx)
    write_text(f"Population/PrefPyramid/{pref}/index.html", html)
    return pref


def _build_country(code: str) -> str:
    model = json.loads((DATA_COUNTRY / f"{code}.json").read_text(encoding="utf-8"))
    series = countrydata_series(model)
    write_text(f"Population/CountryData/{code}.json", compact_json(series))

    if model["is_jp"]:
        # 2026-07-06: JP も IPSS 令和5年推計 (47都道府県合算) へ更新。
        # City/Pref と同じく、グラフは2025年までが census、2030年からが projection。
        census_years = CENSUS_YEARS
        proj_years = PROJECTION_YEARS
        source_note = SOURCE_NOTE_IPSS
        chart_years = CENSUS_YEARS + CHART_PROJECTION_YEARS
    else:
        # Eurostat(EUROPOP2023)/ONS(UKのみ) へ切替。census は1980-2020で、
        # census 最終年(2020)と projection 開始年(2025)は重複しないため丸ごと連結する。
        census_years = COUNTRY_CENSUS_YEARS
        proj_years = EUROSTAT_PROJECTION_YEARS
        source_note = SOURCE_NOTE_EUROSTAT
        chart_years = census_years + proj_years

    population_xlsx(model, census_years, proj_years)
    if not model["is_jp"]:
        series, chart_years = drop_empty_years(series, chart_years)

    ctx = dict(_ctx_common)
    ctx.update({
        "m": model,
        "census_years": census_years,
        "proj_years": proj_years,
        "page_title": f"{model['name']} - 各国の5歳年齢階級別人口の推移",
        "chart_svg": city_stack_svg(model["name"], series, chart_years, source_note=source_note),
    })
    html = _env.get_template("population/country.html").render(ctx)
    write_text(f"Population/Country/{code}/index.html", html)

    pyramid = json.loads((DATA_COUNTRY_PYRAMID / f"{code}.json").read_text(encoding="utf-8"))
    svgs = [(y["year"], y["kind"],
             city_pyramid_svg(model["name"], y["year"], y["male"], y["female"], pyramid["max_value"]))
            for y in pyramid["years"]]
    ctx = dict(_ctx_common)
    ctx.update({
        "m": model,
        "pyramid": pyramid,
        "svgs": svgs,
        "census_years": census_years,
        "proj_years": proj_years,
        # 2020年の年齢別が無い国 (イギリス) は、実績のある最後の年
        "default_year": max(y["year"] for y in pyramid["years"] if y["kind"] == "census"),
        "page_title": f"{model['name']} - 各国の男女別5歳年齢階級別人口 人口ピラミッド",
    })
    html = _env.get_template("population/country_pyramid.html").render(ctx)
    write_text(f"Population/CountryPyramid/{code}/index.html", html)
    return code


def build_rankings(ctx_common: dict) -> None:
    """ランキング系ページ (地域別データなし、非並列で十分高速)。"""
    env = make_env()

    national = json.loads((DATA_RANKINGS / "ranking2050_national.json").read_text(encoding="utf-8"))
    html = env.get_template("population/ranking2050.html").render(
        dict(ctx_common, ranking=national, page_title="2050年市町村将来推計人口ランキング"))
    write_text("Population/Ranking/index.html", html)

    for pref in masters.PREF_CODE:
        r = json.loads((DATA_RANKINGS / "ranking2050_pref" / f"{pref}.json").read_text(encoding="utf-8"))
        html = env.get_template("population/ranking2050_pref.html").render(
            dict(ctx_common, r=r, page_title=f"2050年{r['pref_name']}の市町村将来推計人口ランキング"))
        write_text(f"Population/Ranking/{pref}/index.html", html)

    area = json.loads((DATA_RANKINGS / "cityarea.json").read_text(encoding="utf-8"))
    html = env.get_template("population/cityarea.html").render(
        dict(ctx_common, rows=area, page_title="市区町村の面積ランキング"))
    write_text("Population/ListOfCitiesByArea/index.html", html)

    tfr = json.loads((DATA_RANKINGS / "citytfr.json").read_text(encoding="utf-8"))
    html = env.get_template("population/citytfr.html").render(
        dict(ctx_common, rows=tfr, page_title="市区町村の合計特殊出生率ランキング"))
    write_text("Population/ListOfCitiesByTfr/index.html", html)

    # IPSS 令和5年推計 (2020→2050) を使って再計算 (data/rankings/*.json 参照。旧ファイル名の
    # "2045" は据え置きだが、中身は2050年までの推計値)
    aging = json.loads((DATA_RANKINGS / "city_aging_2045.json").read_text(encoding="utf-8"))
    html = env.get_template("population/city_generation_ranking.html").render(dict(
        ctx_common, rows=aging, field="old", page_title="今後高齢者が増加する市町村ランキング",
        page_h2="今後高齢者が増加する市町村のランキング",
        page_lead="国立社会保障・人口問題研究所の『日本の地域別将来推計人口(令和5(2023)年推計)』を使って、"
                  "2020年から2050年の30年間で65歳以上の人口が増加する市区町村のランキングを作成してみました。"
                  "首都圏では高齢者がまだ急増すると推計される市区町村が多い一方、地方では高齢者の人口が減少すると"
                  "推計されている市町村も多く、数からいえば減少する市町村が多くなっています。"
                  "今後は、75歳以上の後期高齢者の人口が急増します"
                  "(参照 <a href=\"/Population/CityOldOld2045/\">今後高齢者が増加する市町村のランキング</a>)。"))
    write_text("Population/CityAging2045/index.html", html)

    oldold = json.loads((DATA_RANKINGS / "city_oldold_2045.json").read_text(encoding="utf-8"))
    html = env.get_template("population/city_generation_ranking.html").render(dict(
        ctx_common, rows=oldold, field="old_old", page_title="今後後期高齢者が増加する市町村ランキング",
        page_h2="今後後期高齢者(75歳以上)が増加する市町村のランキング",
        page_lead="国立社会保障・人口問題研究所の『日本の地域別将来推計人口(令和5(2023)年推計)』を使って、"
                  "2020年から2050年の30年間で75歳以上の人口が増加する市区町村のランキングを作成してみました。"))
    write_text("Population/CityOldOld2045/index.html", html)

    # 高齢化率/年少人口割合ランキング (旧Aging2015/Young2015の後継)
    for year in rankings.PCT_RANKING_YEARS:
        for name, title, vlabel, rlabel, what in (
            ("aging", "高齢化率", "老年人口(65歳以上)", "高齢化率(%)", "高齢化率(65歳以上人口の割合)"),
            ("young", "年少人口割合", "年少人口(15歳未満)", "年少人口割合(%)", "年少人口(15歳未満)割合"),
        ):
            rows = json.loads((DATA_RANKINGS / f"{name}{year}.json").read_text(encoding="utf-8"))
            h2 = f"{year}年市町村別{title}ランキング"
            html = env.get_template("population/pct_ranking.html").render(dict(
                ctx_common, rows=rows, year=year, page_h2=h2, page_title=h2,
                page_lead=f"{year}年国勢調査による市区町村別の{what}のランキングです。"
                          "市町村名をクリックすると年齢階級別人口の推移が表示されます。",
                old_url=f"/Population/{name.capitalize()}2020/",
                value_label=vlabel, rate_label=rlabel))
            write_text(f"Population/{name.capitalize()}{year}/index.html", html)

    # 人口ランキング (人口順/増減数順/増減率順/コード順 × 全国+47都道府県)
    scopes = [None] + [p for p in masters.PREF_CODE]
    for year in rankings.POPULATION_YEARS:
        cityinfo = json.loads((ROOT / "data" / f"cityinfo{year}.json").read_text(encoding="utf-8"))
        for pref in scopes:
            for order in rankings.POPULATION_ORDERS:
                rows = rankings.build_population_ranking(cityinfo, year, order, pref)
                title = f"{year}年市区町村別人口ランキング" + (f" - {masters.PREF_CODE[pref]}" if pref else "")
                html = env.get_template("population/population_ranking.html").render(dict(
                    ctx_common, rows=rows, year=year, order=order, pref=pref,
                    orders={k: v[0] for k, v in rankings.POPULATION_ORDERS.items()},
                    page_title=title))
                rel = f"Population/Population{year}/{(pref + '/') if pref else ''}{order}/index.html"
                write_text(rel, html)
        print(f"{year}年人口ランキング {len(scopes) * len(rankings.POPULATION_ORDERS)} 件")

    # Census2010 (2010年国勢調査人口と2008年推計の比較。1ページ完結)
    census2010_rows = json.loads((DATA_RANKINGS / "census2010.json").read_text(encoding="utf-8"))
    html = env.get_template("population/census2010.html").render(dict(
        ctx_common, rows=census2010_rows, page_title="2010年国勢調査人口と将来推計人口の比較"))
    write_text("Population/Census2010/index.html", html)


def build_home(ctx_common: dict) -> None:
    """サイトトップと人口トップ (DESIGN.md §6 Phase 4)。

    旧HomeController.Index / PopulationController.Index の移植。
    JP/EU の4区分チャートはビルド時SVG (K8、旧 CountryBy4AgeGroup)。
    """
    env = make_env()

    charts = {}
    for code, note in (("JP", SOURCE_NOTE_IPSS), ("EU", SOURCE_NOTE_EUROSTAT)):
        model = json.loads((DATA_COUNTRY / f"{code}.json").read_text(encoding="utf-8"))
        if model["is_jp"]:
            chart_years = CENSUS_YEARS + CHART_PROJECTION_YEARS
            title = "日本の年齢階級別人口の推移"
        else:
            chart_years = COUNTRY_CENSUS_YEARS + list(EUROSTAT_PROJECTION_YEARS)
            title = "EUの年齢階級別人口の推移"
        groups, chart_years = drop_empty_years(age4_series(model), chart_years)
        charts[code] = age4_stack_svg(title, groups, chart_years,
                                      note, id_prefix=f"h{code}_")

    ctx = dict(ctx_common, chart_jp=charts["JP"], chart_eu=charts["EU"],
               countries=masters.COUNTRY_CODE)
    write_text("index.html", env.get_template("home.html").render(
        dict(ctx, nav_active="", page_title="統計メモ帳 - 日本と世界の統計データをグラフで")))
    write_text("Population/index.html", env.get_template("population/index.html").render(
        dict(ctx, nav_active="population",
             tokyo_cities=masters.cities_of_pref("13"),
             kyoto_cities=masters.cities_of_pref("26"),
             page_title="人口を可視化してみました - 統計メモ帳")))
    print("トップ + 人口トップ")


def build_static_pages(ctx_common: dict, source: Path) -> None:
    """静的コンテンツ (About/Privacy/Gdp/Io/ExcelVba) と 404 (DESIGN.md §6 Phase 4/5)。

    本文は旧 Razor から抽出済みの素の HTML (templates/static/)。
    参照している旧 /images/ アセットもコピーする。
    旧 /Search (Google AFS の廃止API) の代わりは /search/ (build_search)。
    /contacts/ は廃止 (K2)。Pages は 410 を返せないため 404 に落ちる。
    """
    env = make_env()
    static_dir = ROOT / "templates" / "static"
    titles = json.loads((static_dir / "_titles.json").read_text(encoding="utf-8"))
    media_refs = set()
    for slug, title in titles.items():
        body = (static_dir / (slug.replace("/", "__") + ".html")).read_text(encoding="utf-8")
        body = env.from_string(body).render(config=ctx_common["config"])
        media_refs.update(re.findall(r'(?:src|href)="(/images/[^"]+)"', body))
        html = env.get_template("static_page.html").render(
            dict(ctx_common, nav_active="", body=body, page_title=title))
        write_text(f"{slug}/index.html", html)

    wwwroot = source / "wwwroot"
    for ref in sorted(media_refs):
        src = wwwroot / ref.lstrip("/")
        if src.exists():
            dst = PUBLIC / ref.lstrip("/")
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dst)

    write_text("404.html", env.get_template("404.html").render(
        dict(ctx_common, nav_active="", page_title="ページが見つかりません - 統計メモ帳")))
    print(f"静的ページ {len(titles)} + 404 / 画像 {len(media_refs)} 枚")


def page_address(rel: str) -> str:
    """public/ の下のフォルダー → ページの URL。"""
    # The old site, and the links in the pages, have no slash below these sections
    bare = rel.count("/") and rel.split("/")[0] in ("Population", "Ssds", "Lc", "Lg", "sac")
    return "/" if rel == "." else f"/{rel}" if bare else f"/{rel}/"


def build_sitemap() -> None:
    """sitemap.xml (Phase 5)。public/ 内の index.html から生成する。"""
    urls = []
    for p in sorted(PUBLIC.rglob("index.html")):
        rel = p.parent.relative_to(PUBLIC).as_posix()
        urls.append(f"  <url><loc>https://ecitizen.jp{page_address(rel)}</loc></url>")
    body = ('<?xml version="1.0" encoding="UTF-8"?>\n'
            '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
            + "\n".join(urls) + "\n</urlset>\n")
    write_text("sitemap.xml", body)
    print(f"sitemap.xml {len(urls)} URL")


# 検索の結果の見出しと、その見出しに入れるページの URL の初め。上から順に当てる
SEARCH_GROUPS = [
    ("人口", ("Population",)),
    ("都道府県ランキング", ("Ssds",)),
    ("e-Stat の統計", ("Statdb",)),
    ("そのほか", ("",)),
]


def build_search(ctx_common: dict) -> None:
    """サイト内検索 (DESIGN.md §22): 題名の一覧 /search/index.json と、探すページ /search/。"""
    order = ["Population", "Population/City", "Population/CityPyramid", "Population/Prefecture",
             "Population/PrefPyramid", "Population/Country", "Population/CountryPyramid"]
    groups = {name: [] for name, _ in SEARCH_GROUPS}
    for p in sorted(PUBLIC.rglob("index.html")):
        rel = p.parent.relative_to(PUBLIC).as_posix()
        # 同じ題名で並べ方だけが違うランキングは、人口順だけ
        if rel in ("Statdb", "search") or re.search(r"/(inc|rate|code)$", rel):
            continue
        m = re.search(r"<title>(.*?)</title>", p.read_text(encoding="utf-8"), re.S)
        title = html_lib.unescape(m[1].strip()).removesuffix(" - 統計メモ帳")
        title = re.sub(" の都道府県ランキング$", " - 都道府県ランキング", title)
        name = next(n for n, tops in SEARCH_GROUPS if rel.startswith(tops))
        section = rel if rel == "Population" else rel.rpartition("/")[0]
        rank = order.index(section) if section in order else len(order)
        groups[name].append((rank, page_address(rel), title))
    if ctx_common["config"]["statdb"]:
        groups["e-Stat の統計"].append((0, "/Statdb/", "統計データAPI エクスプローラ"))
        catalog = ROOT / "data" / "statdb" / "catalog.json"
        for s in json.loads(catalog.read_text(encoding="utf-8"))["stats"] if catalog.exists() else []:
            area = " (小地域・地域メッシュ)" if s["kind"] == 2 else ""
            groups["e-Stat の統計"].append(
                (1, f"/Statdb/#/stats/{s['kind']}/{s['id']}", f"{s['name']} - {s['gov_org']}{area}"))
    data = compact_json([{"name": n, "items": [i[1:] for i in sorted(v, key=lambda i: i[0])]}
                         for n, v in groups.items()])
    write_text("search/index.json", data)
    write_text("search/index.html", make_env().get_template("search.html").render(
        dict(ctx_common, nav_active="", page_title="サイト内検索 - 統計メモ帳",
             index_hash=hashlib.sha256(data.encode()).hexdigest()[:8])))
    print(f"検索 {sum(len(v) for v in groups.values())} 件 / {len(data.encode()) // 1024} KB")


_SAC_TYPES = ["都道府県", "政令指定都市", "中核市", "特例市", "市", "町", "村", "特別区", "区"]


def _check_digit(code: str) -> str:
    """全国地方公共団体コードの検査数字 (JIS X 0401/0402、モジュラス11)。"""
    s = sum(int(d) * w for d, w in zip(code, (6, 5, 4, 3, 2)))
    cd = 11 - s % 11
    return str(cd % 10 if cd >= 10 else cd)


def build_sac(ctx_common: dict, source: Path) -> None:
    """市区町村コード表 (旧 SacController。DESIGN.md §22)。

    旧 App_Data/NAreaCode/StandardAreaCodeList.json の現在有効なコード
    (2016-10-10 時点。CITY_DIC と同じ基準日) から生成する。
    """
    env = make_env()
    ctx = dict(ctx_common, nav_active="sac")
    entries = json.loads(
        (source / "App_Data" / "NAreaCode" / "StandardAreaCodeList.json")
        .read_text(encoding="utf-8-sig"))
    asof = "2016-10-10"
    valid = [e for e in entries
             if e["施行年月日"][:10] <= asof < e["廃止年月日"][:10]]

    write_text("sac/index.html", env.get_template("sac.html").render(
        dict(ctx, pref_name=None, rows=[],
             page_title="市区町村コード表 - 統計メモ帳")))
    for pref, pname in masters.PREF_CODE.items():
        rows = []
        for e in sorted((x for x in valid
                         if f"{x['id']:05d}".startswith(pref) and x["種別"] != 0),
                        key=lambda x: x["id"]):
            code = f"{e['id']:05d}"
            rows.append({
                "code": code, "code6": code + _check_digit(code),
                "name": e["名称"], "kana": e.get("ふりがな", ""),
                "type": _SAC_TYPES[e["種別"]],
                "is_ward": e["種別"] == 8,
            })
        write_text(f"sac/{pref}/index.html", env.get_template("sac.html").render(
            dict(ctx, pref_name=pname, rows=rows,
                 page_title=f"{pname}の市区町村コード表 - 統計メモ帳")))
    print("sac 1+47 ページ")


def build_lc(ctx_common: dict) -> None:
    """市町村の豆知識 (旧 LcController.Mame。DESIGN.md §22)。本文は旧Razorから抽出済み。"""
    env = make_env()
    ctx = dict(ctx_common, nav_active="lc")
    mame_dir = ROOT / "templates" / "lc" / "mame"
    mame_list = json.loads((mame_dir / "_index.json").read_text(encoding="utf-8-sig"))
    write_text("Lc/Mame/index.html", env.get_template("lc/mame.html").render(
        dict(ctx, mame_list=mame_list, body=None, q_title=None, current=None,
             page_title="市町村の豆知識 - 統計メモ帳")))
    for m in mame_list:
        body = (mame_dir / f"{m['id']}.html").read_text(encoding="utf-8")
        write_text(f"Lc/Mame/{m['id']}/index.html",
                   env.get_template("lc/mame.html").render(dict(
                       ctx, mame_list=mame_list, body=body, q_title=m["title"],
                       current=m["id"], page_title=f"{m['title']} - 市町村の豆知識")))
    print(f"Lc/Mame 1+{len(mame_list)} ページ")


def build_lg(ctx_common: dict) -> None:
    """市町村マップ検索。地図のデータは tools/build_map.py が作り、git で管理する。"""
    write_text("Lg/Map/index.html", make_env().get_template("lg/map.html").render(
        dict(ctx_common, nav_active="lg", page_title="市町村マップ検索 - 統計メモ帳")))
    shutil.copytree(ROOT / "data" / "map", PUBLIC / "Lg" / "Map" / "data", dirs_exist_ok=True)
    print("Lg/Map 1 ページ")


def build_living(ctx_common: dict) -> None:
    """消費者物価指数 (旧 LivingController。DESIGN.md §22)。data/cpi.json が無ければスキップ。"""
    path = ROOT / "data" / "cpi.json"
    if not path.exists():
        print("CPI データなし (tools/fetch_cpi.py 未実行) — スキップ")
        return
    env = make_env()
    cpi = json.loads(path.read_text(encoding="utf-8"))
    series, d = cpi["series"], cpi["data"]
    months = sorted(d["japan"]["index"][series[0]])
    charts = [
        cpi_line_svg("全国の消費者物価指数の推移 (2020年=100)",
                     {s_: d["japan"]["index"][s_] for s_ in series}, "指数", "ci_"),
        cpi_line_svg("全国の消費者物価指数の前年同月比",
                     {s_: d["japan"]["yoy"][s_] for s_ in series}, "%", "cy_"),
        cpi_line_svg("東京都区部の消費者物価指数の前年同月比",
                     {s_: d["tokyo"]["yoy"][s_] for s_ in series}, "%", "ct_"),
    ]
    recent = [{"month": m,
               "values": [d["japan"]["yoy"][s_].get(m, "-") for s_ in series]
                         + [d["tokyo"]["yoy"][series[0]].get(m, "-")]}
              for m in months[-13:]][::-1]
    write_text("Living/Cpi/index.html", env.get_template("living/cpi.html").render(
        dict(ctx_common, nav_active="living", charts=charts, series=series,
             recent=recent, latest=months[-1],
             page_title="消費者物価指数 (CPI) の推移 - 統計メモ帳")))
    print("Living/Cpi 1 ページ")


def build_x12arima(ctx_common: dict, source: Path) -> None:
    """季節調整 (X-13ARIMA-SEATS) セクション (DESIGN.md §19)。

    新3ページ + 旧X-12-ARIMA記事のアーカイブ4ページ。旧記事の画像
    (wwwroot の /images/x12arima/ と参照されている /media/{id}/) もコピーする。
    """
    env = make_env()
    ctx = dict(ctx_common, nav_active="x12arima")

    pages = [
        ("x12arima/index.html", "x-12-arima/index.html",
         "季節調整法 X-13ARIMA-SEATS について"),
        ("x12arima/x13_install.html", "x-12-arima/x-13arima-seats/index.html",
         "X-13ARIMA-SEATS のインストール (Linux)"),
        ("x12arima/x13_usage.html", "x-12-arima/x-13arima-seats-usage/index.html",
         "X-13ARIMA-SEATS の使い方"),
    ]
    for tpl, rel, title in pages:
        write_text(rel, env.get_template(tpl).render(dict(ctx, page_title=title)))

    archive_dir = ROOT / "templates" / "x12arima" / "archive"
    titles = json.loads((archive_dir / "_titles.json").read_text(encoding="utf-8"))
    media_refs = set()
    for slug, title in titles.items():
        body = (archive_dir / f"{slug}.html").read_text(encoding="utf-8")
        media_refs.update(re.findall(r'(?:src|href)="(/(?:media|images)/[^"]+)"', body))
        html = env.get_template("x12arima/archive_page.html").render(
            dict(ctx, body=body, page_title=f"{title} (アーカイブ)"))
        write_text(f"x-12-arima/archive/{slug}/index.html", html)

    wwwroot = source / "wwwroot"
    n_img = 0
    for ref in sorted(media_refs):
        src = wwwroot / ref.lstrip("/")
        if not src.exists():
            print(f"警告: 旧画像なし {ref}")
            continue
        dst = PUBLIC / ref.lstrip("/")
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dst)
        n_img += 1
    print(f"x-12-arima {len(pages)}+{len(titles)} ページ / 旧画像 {n_img} 枚")


def _ssdsnum(v):
    """Ssds の値 (e-Stat 文字列) の表示: 整数はカンマ区切り、小数・記号はそのまま。"""
    if v is None:
        return "-"
    s = str(v)
    try:
        f = float(s)
    except ValueError:
        return s  # "-", "...", "X" 等の欠損記号
    if "." in s:
        i, d = s.split(".", 1)
        sign = "-" if i.startswith("-") else ""  # int("-0") は符号を失う
        return f"{sign}{abs(int(i or 0)):,}.{d}"
    return f"{int(f):,}"


def build_ssds(ctx_common: dict) -> None:
    """Ssds 都道府県ランキング (DESIGN.md §21)。data/ssds/ が無ければスキップ。"""
    ssds_dir = ROOT / "data" / "ssds"
    if not (ssds_dir / "majors.json").exists():
        print("Ssds データなし (tools/fetch_ssds.py 未実行) — スキップ")
        return
    env = make_env()
    env.filters["ssdsnum"] = _ssdsnum
    majors = json.loads((ssds_dir / "majors.json").read_text(encoding="utf-8"))
    major_names = majors["major_names"]
    ctx = dict(ctx_common, nav_active="ssds", major_names=major_names)

    write_text("Ssds/index.html", env.get_template("ssds/index.html").render(
        dict(ctx, page_title="統計指標で都道府県ランキングを作ってみた - 統計メモ帳")))

    kinds = [("indicator", "IndicatorCat", "社会生活統計指標", "Pref"),
             ("basic", "BasicCat", "基礎データ", "PrefBasic")]
    for kind, cat_base, kind_label, pref_base in kinds:
        for m, mname in major_names.items():
            items = majors["groups"].get(f"{kind}_{m}", [])
            write_text(f"Ssds/{cat_base}/{m}/index.html",
                       env.get_template("ssds/cat.html").render(dict(
                           ctx, items=items, major=m, major_name=mname,
                           kind_label=kind_label,
                           page_title=f"{kind_label} {m} {mname} の項目一覧 - 都道府県ランキング")))
            for pref, pname in masters.PREF_CODE.items():
                rows = json.loads((ssds_dir / "pref" / f"{pref}_{kind}_{m}.json")
                                  .read_text(encoding="utf-8"))
                html = env.get_template("ssds/pref.html").render(dict(
                    ctx, rows=rows, pref=pref, pref_name=pname, major=m,
                    major_name=mname, kind_label=kind_label, base=pref_base,
                    page_title=f"{pname}の{kind_label} ({m} {mname}) - 都道府県ランキング"))
                write_text(f"Ssds/{pref_base}/{pref}/{m}/index.html", html)
                if m == "A":  # 分野省略時の旧URL互換 (A にフォールバック)
                    write_text(f"Ssds/{pref_base}/{pref}/index.html", html)

    n = 0
    for f in sorted((ssds_dir / "items").glob("*.json")):
        item = json.loads(f.read_text(encoding="utf-8"))
        if not item["years"]:
            continue
        slug = item["code"].replace("#", "_")
        write_text(f"Ssds/Indicators/{slug}/index.html",
                   env.get_template("ssds/indicator.html").render(dict(
                       ctx, item=item, major_name=major_names[item["major"]],
                       page_title=f"{item['name']} の都道府県ランキング - 統計メモ帳")))
        n += 1
    print(f"Ssds: カタログ26 + 県別{47 * len(kinds) * len(major_names)} + 項目{n}")


def copy_statdb_data() -> None:
    """Statdb アプリとカタログのスナップショットを配信物に含める (DESIGN.md §17.5)。

    - statdb_app/build/web (Flutter Web 版、`flutter build web --base-href
      /Statdb/` の成果物) → public/Statdb/
    - data/statdb/ (カタログ JSON) → public/Statdb/data/
      Flet/Flutter アプリ (Web・ネイティブとも) がデータソースとして fetch する

    どちらも無ければスキップ (未ビルドの開発環境でもサイト生成可能にするため)。
    """
    web_build = STATDB_WEB.parent
    if STATDB_WEB.exists():
        # .last_build_id 等の隠しファイルは配信不要 (cf-publish もアップロード
        # しない仕様のため、コピーするとファイル数の集計がズレる)
        shutil.copytree(web_build, PUBLIC / "Statdb", dirs_exist_ok=True,
                        ignore=lambda d, names: [n for n in names
                                                 if n.startswith(".")])
        print("Statdb Web アプリを配置")
    else:
        print("Statdb Web アプリ未ビルド (flutter build web) — スキップ")
    src = ROOT / "data" / "statdb"
    if not (src / "catalog.json").exists():
        print("Statdb データなし (tools/fetch_statdb.py 未実行) — スキップ")
        return
    dst = PUBLIC / "Statdb" / "data"
    shutil.copytree(src, dst, dirs_exist_ok=True)
    n = sum(1 for p in dst.rglob("*") if p.is_file())
    print(f"Statdb データ {n} ファイル")


def copy_assets(source: Path) -> None:
    shutil.copytree(ROOT / "assets" / "css", PUBLIC / "css", dirs_exist_ok=True)
    shutil.copytree(ROOT / "assets" / "js", PUBLIC / "js", dirs_exist_ok=True)
    # フォントは配信しない (Web フォント不使用。閲覧側も生成側も
    # システムフォントを使う — リポジトリにフォントは同梱しない)
    (PUBLIC / "images").mkdir(parents=True, exist_ok=True)
    # サイドバーの紹介の画像 (DESIGN.md K6)
    shutil.copytree(ROOT / "assets" / "images", PUBLIC / "images", dirs_exist_ok=True)
    wwwroot = source / "wwwroot"
    for name in ("icon36x36.png", "excel.svg"):
        shutil.copy2(wwwroot / "images" / name, PUBLIC / "images" / name)
    for name in ("favicon.ico", "robots.txt"):
        shutil.copy2(wwwroot / name, PUBLIC / name)
    # For AI: where the catalog of e-Stat and the population JSON are
    shutil.copy2(ROOT / "assets" / "llms.txt", PUBLIC / "llms.txt")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--source", type=Path, default=DEFAULT_SOURCE)
    ap.add_argument("--clean", action="store_true")
    ap.add_argument("--limit", type=int)
    ap.add_argument("--codes", nargs="*")
    ap.add_argument("--build-year", type=int, default=datetime.date.today().year)
    ap.add_argument("--jobs", type=int, default=None)
    ap.add_argument("--config", type=Path, default=ROOT / "config.json")
    args = ap.parse_args()

    if args.clean and PUBLIC.exists():
        shutil.rmtree(PUBLIC)
    PUBLIC.mkdir(exist_ok=True)

    config = load_config(args.config)
    cityinfo = {c["code"]: c for c in json.loads(
        (ROOT / "data" / "cityinfo2025.json").read_text(encoding="utf-8"))}

    codes = args.codes or list(masters.CITY_DIC)
    if args.limit:
        codes = codes[:args.limit]

    # CityList JSON (47 都道府県)
    for pref in masters.PREF_CODE:
        cities = [{"code": k, "name": v} for k, v in masters.cities_of_pref(pref).items()]
        write_text(f"Population/CityList/{pref}.json", compact_json(cities))

    # 市町村ページ (City + CityPyramid) + CityData JSON (チャート描画が重いので並列)
    with ProcessPoolExecutor(max_workers=args.jobs,
                             initializer=_init_worker,
                             initargs=(config, args.build_year, cityinfo)) as ex:
        done = 0
        for _ in ex.map(_build_city, codes, chunksize=16):
            done += 1
            if done % 200 == 0:
                print(f"  市町村 {done}/{len(codes)}")

    # 都道府県 + 国 (件数が少ないため同じプールを使い回す)
    with ProcessPoolExecutor(max_workers=args.jobs,
                             initializer=_init_worker,
                             initargs=(config, args.build_year, cityinfo)) as ex:
        list(ex.map(_build_pref, masters.PREF_CODE))
        list(ex.map(_build_country, masters.COUNTRY_CODE))
    print(f"都道府県 {len(masters.PREF_CODE)} 件 / 国 {len(masters.COUNTRY_CODE)} 件")

    # ランキング系 (地図・チャートなし、非並列で十分高速)
    build_rankings({
        "config": config, "build_year": args.build_year, "nav_active": "population",
        "prefs": masters.PREF_CODE,
    })

    copy_assets(args.source)
    copy_statdb_data()
    build_home({
        "config": config, "build_year": args.build_year,
        "prefs": masters.PREF_CODE,
    })
    build_ssds({
        "config": config, "build_year": args.build_year,
        "prefs": masters.PREF_CODE,
    })
    build_sac({
        "config": config, "build_year": args.build_year,
        "prefs": masters.PREF_CODE,
    }, args.source)
    build_lc({
        "config": config, "build_year": args.build_year,
        "prefs": masters.PREF_CODE,
    })
    build_lg({
        "config": config, "build_year": args.build_year,
        "prefs": masters.PREF_CODE,
    })
    build_living({
        "config": config, "build_year": args.build_year,
        "prefs": masters.PREF_CODE,
    })
    build_x12arima({
        "config": config, "build_year": args.build_year,
        "prefs": masters.PREF_CODE,
    }, args.source)
    build_static_pages({
        "config": config, "build_year": args.build_year,
        "prefs": masters.PREF_CODE,
    }, args.source)
    population_redirects = "".join(
        f"/Population/Population{y}/{(p + '/') if p else ''} "
        f"/Population/Population{y}/{(p + '/') if p else ''}popu/ 301\n"
        for y in rankings.POPULATION_YEARS for p in [None] + list(masters.PREF_CODE)
    )
    # Statdb: 旧 StatsData/StatsMeta は e-Stat の統計表表示画面へ (D6 推奨案)。
    # それ以外の /Statdb/* は SPA フォールバック (実ファイルがあればそちらが優先
    # されるのが Cloudflare Pages の仕様のため、/Statdb/data/* はこの影響を受けない)
    # Without the explorer, its other addresses go to the table search of e-Stat.
    statdb_redirects = (
        "/Statdb/StatsData/* https://www.e-stat.go.jp/dbview?sid=:splat 302\n"
        "/Statdb/StatsMeta/* https://www.e-stat.go.jp/dbview?sid=:splat 302\n"
    )
    if (PUBLIC / "Statdb" / "index.html").exists():
        statdb_redirects += (
            "/Statdb/* /Statdb/index.html 200\n"
            "/statdb/* /Statdb/index.html 200\n"
        )
    else:
        statdb_redirects += "/Statdb* https://www.e-stat.go.jp/stat-search/database 302\n"
    build_sitemap()
    build_search({
        "config": config, "build_year": args.build_year,
        "prefs": masters.PREF_CODE,
    })
    write_text("_redirects", REDIRECTS + population_redirects + statdb_redirects)
    write_text("_headers", HEADERS)
    if config["adsense_client"]:  # 広告を売ってよい相手 (AdSense の決まった書き方)
        write_text("ads.txt", f"google.com, {config['adsense_client'].removeprefix('ca-')}, "
                              "DIRECT, f08c47fec0942fa0\n")

    # スモークチェック (DESIGN.md §10)
    n_html = len(list(PUBLIC.glob("Population/City/*/index.html")))
    n_json = len(list(PUBLIC.glob("Population/CityData/*.json")))
    n_list = len(list(PUBLIC.glob("Population/CityList/*.json")))
    n_pyramid = len(list(PUBLIC.glob("Population/CityPyramid/*/index.html")))
    n_pref = len(list(PUBLIC.glob("Population/Prefecture/*/index.html")))
    n_pref_pyramid = len(list(PUBLIC.glob("Population/PrefPyramid/*/index.html")))
    n_country = len(list(PUBLIC.glob("Population/Country/*/index.html")))
    assert (PUBLIC / "Population" / "Census2010" / "index.html").exists()
    n_files = sum(1 for p in PUBLIC.rglob("*") if p.is_file())
    if codes == list(masters.CITY_DIC):
        assert n_html == len(codes), f"HTML {n_html} != {len(codes)}"
        assert n_json == len(codes), f"JSON {n_json} != {len(codes)}"
        assert n_pyramid == len(codes), f"CityPyramid {n_pyramid} != {len(codes)}"
        assert n_pref == 47 and n_country == 33 and n_pref_pyramid == 47
    else:
        # 部分ビルド (--codes/--limit): 既存のフルビルド出力が残っていてよいので
        # 総数でなく、指定分が生成されたことだけ確認する
        for c in codes:
            assert (PUBLIC / "Population" / "City" / c / "index.html").exists(), c
    assert n_list == 47
    print(f"HTML {n_html} / CityData {n_json} / CityList {n_list} / "
          f"CityPyramid {n_pyramid} / Prefecture {n_pref} / PrefPyramid {n_pref_pyramid} / "
          f"Country {n_country} / 総ファイル数 {n_files}")


if __name__ == "__main__":
    main()
