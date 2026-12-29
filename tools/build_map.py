#!/usr/bin/env python3
"""市町村マップ検索 (/Lg/Map) の地図データを data/map/ に作る (git で管理する。境界が変わったときだけ動かす)。

国土交通省「国土数値情報 行政区域データ」(N03、CC BY 4.0) の全国の zip を読み、
形を簡単にして、SVG の path を持つ JSON にする。隣どうしの境界は coverage_simplify で一緒に簡単にする。

入力: data/raw/n03/N03-20260101_GML.zip (766 MB、git 管理外)
      https://nlftp.mlit.go.jp/ksj/gml/datalist/KsjTmplt-N03-2026.html
出力: data/map/japan.json (都道府県)、data/map/01.json 〜 47.json (市町村)

usage: python tools/build_map.py   (shapely 2.1 以降と pyshp が要る)
"""
import json
import math
import sys
import tempfile
import zipfile
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import shapefile
import shapely
from shapely.geometry import shape

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from citizenlib.masters import CITY_DIC, IPSS_CODE_TRANS, PREF_CODE  # noqa: E402

SRC = ROOT / "data" / "raw" / "n03" / "N03-20260101_GML.zip"
OUT = ROOT / "data" / "map"
SIZE = 10000  # the longer side of each map, in units of the SVG

# What the map shows first, as lon/lat (west, south, east, north), where far islands would make the rest too small
FIRST_VIEW = {
    "japan": (128.3, 30.9, 148.95, 45.75),
    "13": (138.92, 35.48, 139.93, 35.91),
    "46": (129.95, 30.95, 131.25, 32.35),
    "47": (127.55, 26.02, 128.40, 26.92),
}
# Okinawa goes into a box in the sea at the upper left of the map of Japan: west and south of the box, its east and north
OKINAWA_FROM, OKINAWA_TO, OKINAWA_BOX = (122.7, 23.9), (128.6, 41.2), (131.5, 28.0)
MAIN_ISLAND = {"13421": (142.20, 27.075)}  # 小笠原村: 父島, where the village office is; 硫黄島 is a little larger
SITE_CODE = {v: k for k, v in IPSS_CODE_TRANS.items()}  # code of today -> code in the site


def mercator(lon, lat):
    return math.radians(lon), math.log(math.tan(math.pi / 4 + math.radians(lat) / 2))


def project(xy):
    rad = np.radians(xy)
    return np.column_stack([rad[:, 0], np.log(np.tan(math.pi / 4 + rad[:, 1] / 2))])


def read_pref(pref: str, base: str, rows: range):
    """{code: (name, polygon)} of one prefecture, with the wards of large cities put together."""
    r = shapefile.Reader(base, encoding="utf-8")
    by_name = {v: k for k, v in CITY_DIC.items() if k.startswith(pref)}
    parts, names = defaultdict(list), {}
    for n in rows:
        a = r.record(n).as_dict()
        code, city, ward = a["N03_007"] or "", a["N03_004"] or "", a["N03_005"] or ""
        if a["N03_001"] != PREF_CODE[pref]:
            continue
        if ward:  # 札幌市中央区 -> 札幌市
            code = by_name[city]
        code = SITE_CODE.get(code, code)
        if not code or code.endswith("000"):
            code, city = "", "所属未定地"
        # 1 cm: neighbours differ by a hair in the source, and their edges must match
        parts[code].append(shapely.set_precision(shape(r.shape(n).__geo_interface__), 1e-7))
        names[code] = city
    return names, parts


def union(shapes: list):
    """Put shapes together. The quick way needs edges that match exactly, and a few places do not have them."""
    try:
        return shapely.coverage_union_all(shapes)
    except shapely.errors.GEOSException:
        return shapely.union_all(shapely.make_valid(shapes))


def path(geom, x0, y1, k):
    """The outline as a path of whole numbers, each point relative to the one before."""
    d = []
    for poly in shapely.get_parts(geom):
        for ring in [poly.exterior, *poly.interiors]:
            pts = []
            for x, y in ring.coords[:-1]:
                p = (round((x - x0) * k), round((y1 - y) * k))
                if not pts or p != pts[-1]:
                    pts.append(p)
            if len(pts) < 3:
                continue
            px, py = pts[0]
            s = f"M{px} {py}l"
            rel = []
            for x, y in pts[1:]:
                rel.append(f"{x - px} {y - py}")
                px, py = x, y
            d.append(s + " ".join(rel).replace(" -", "-") + "z")
    return "".join(d)


def layer(key: str, geoms: list, tolerance: float, island: float) -> dict:
    """Simplify the shapes together and lay them on a grid of SIZE."""
    west, south, east, north = shapely.total_bounds(geoms)
    first = FIRST_VIEW.get(key)
    if first:  # the grid follows the part shown first, so that it is as fine as the other maps
        (vw, vs), (ve, vn) = mercator(*first[:2]), mercator(*first[2:])
    else:
        vw, vs, ve, vn = west, south, east, north
    k = SIZE / max(ve - vw, vn - vs)
    # the largest part always stays, so that a town of small islands does not vanish
    kept = []
    for g in geoms:
        parts = sorted(shapely.get_parts(g), key=lambda p: -p.area)
        kept.append(shapely.multipolygons([p for i, p in enumerate(parts) if i == 0 or p.area * k * k >= island]))
    paths = []
    for g in shapely.coverage_simplify(kept, tolerance / k):
        big = max(shapely.get_parts(g), key=lambda p: p.area)
        spot = shapely.maximum_inscribed_circle(big, tolerance=max(big.area ** 0.5 / 50, 1e-9)).coords[0] if big.area else big.centroid.coords[0]
        paths.append((path(g, west, north, k),
                      [round((spot[0] - west) * k), round((north - spot[1]) * k)]))
    r = [round((vw - west) * k), round((north - vn) * k), round((ve - vw) * k), round((vn - vs) * k)]
    return {"grid": [west, north, k], "size": [math.ceil((east - west) * k), math.ceil((north - south) * k)],
            "view": r, "paths": paths}


def build_pref(pref: str, base: str, rows: range):
    names, parts = read_pref(pref, base, rows)
    codes = sorted(names, key=lambda c: (c == "", c))
    shapes = [shapely.transform(union(parts[c]), project) for c in codes]
    lay = layer(pref, shapes, 8, 60)
    paths = lay.pop("paths")
    west, north, k = lay["grid"]
    for i, c in enumerate(codes):
        if c in MAIN_ISLAND:
            x, y = mercator(*MAIN_ISLAND[c])
            paths[i] = (paths[i][0], [round((x - west) * k), round((north - y) * k)])
    known = {c for c in CITY_DIC if c.startswith(pref)}
    assert known <= set(codes), (pref, known - set(codes))
    data = dict(name=PREF_CODE[pref], **lay,
                cities=[{"code": c, "name": names[c], "page": c in known, "at": at, "d": d}
                        for c, (d, at) in zip(codes, paths)])
    (OUT / f"{pref}.json").write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    extra = [f"{c} {names[c]}" for c in codes if c not in known]
    return pref, union(shapes), len(codes), extra, (OUT / f"{pref}.json").stat().st_size


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=SRC.parent) as tmp:
        with zipfile.ZipFile(SRC) as z:
            for ext in ("shp", "shx", "dbf"):
                z.extract(f"{SRC.stem[:12]}.{ext}", tmp)
        base = f"{tmp}/{SRC.stem[:12]}"
        where: dict[str, list[int]] = {}
        for n, a in enumerate(shapefile.Reader(base, encoding="utf-8").iterRecords(fields=["N03_001"])):
            where.setdefault(a["N03_001"], []).append(n)
        rows = [range(where[name][0], where[name][-1] + 1) for name in PREF_CODE.values()]
        with ProcessPoolExecutor(max_workers=12) as ex:
            rows = list(ex.map(build_pref, PREF_CODE, [base] * 47, rows))
    for pref, _, n, extra, size in rows:
        print(pref, PREF_CODE[pref], n, f"{size // 1024} KB", " / ".join(extra))
    shapes = [r[1] for r in rows]
    (x0, y0), (x1, y1), (x2, y2) = mercator(*OKINAWA_FROM), mercator(*OKINAWA_TO), mercator(*OKINAWA_BOX)
    shapes[46] = shapely.transform(shapes[46], lambda xy: xy + [x1 - x0, y1 - y0])
    lay = layer("japan", shapes, 7, 60)
    paths = lay.pop("paths")
    west, north, k = lay["grid"]
    box = [round(v * k) for v in (x1 - west, north - (y1 + y2 - y0), x2 - x0, y2 - y0)]
    data = dict(name="日本", **lay, box=box, prefs=[{"code": r[0], "name": PREF_CODE[r[0]], "at": at, "d": d}
                                          for r, (d, at) in zip(rows, paths)])
    out = OUT / "japan.json"
    out.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print("japan", f"{out.stat().st_size // 1024} KB")


if __name__ == "__main__":
    main()
