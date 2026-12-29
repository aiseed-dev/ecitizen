"""令和7年(2025年)国勢調査の結果 (data/legacy/Census2025/、取得は tools/fetch_census2025.py)。

年齢別の人口は「不詳補完値」(年齢不詳の人を各年齢に振り分けた値)。2020年も、2025年と
同じ方法で計算し直した遡及集計を使う。IPSS の推計の表にある2020年の値とは、総数は同じで、
年齢別が少し違う。
"""
import csv
from pathlib import Path

from . import masters
from .rankings import assign_rank

YEARS = (2020, 2025)
SEX = {"total": "0", "male": "1", "female": "2"}
JAPAN = "00000"


class Census2025:
    def __init__(self, source_root: Path):
        self.dir = Path(source_root) / "Census2025"
        self._age = {y: {(r["code"], r["sex"]): self._ages3(list(r.values())[3:])
                         for r in self._read(f"age{y}.csv")} for y in YEARS}

    def _read(self, name: str) -> list:
        with (self.dir / name).open(encoding="utf-8", newline="") as f:
            return list(csv.DictReader(f))

    @staticmethod
    def _ages3(values: list) -> list:
        """23行 (… 85～89, 90～94, 95～99, 100歳以上, 不詳) → Ages3 の21行 (90歳以上は1行)。"""
        v = [int(x) for x in values]
        assert len(v) == 23 and sum(v[1:]) == v[0], v
        return v[:19] + [sum(v[19:22]), v[22]]

    @staticmethod
    def area_code(code: str) -> str:
        """サイトのコード (JP、都道府県2桁、市町村5桁) → 表の地域コード。"""
        if code == "JP":
            return JAPAN
        return code + "000" if len(code) == 2 else masters.IPSS_CODE_TRANS.get(code, code)

    def append(self, census: list, code: str, block: str) -> list:
        """census (21行×8列, 1980-2015) に、2020年と2025年の列を足す。"""
        assert len(census) == 21 and len(census[0]["population"]) == 8, code
        key = (self.area_code(code), SEX[block])
        for i, row in enumerate(census):
            row["population"] = list(row["population"]) + [self._age[y][key][i] for y in YEARS]
        return census

    def cityinfo(self) -> list:
        """市町村の基本情報とランキングの元: 人口、2020年の人口 (2025年の境界に組替)、面積、順位。"""
        table = {r["code"]: r for r in self._read("summary2025.csv")}
        num = lambda v: 0 if v == "-" else float(v)  # noqa: E731  「-」は双葉町の2020年 (0人)
        rows = []
        for code, name in masters.CITY_DIC.items():
            r = table[self.area_code(code)]
            popu = self._age[2025][self.area_code(code), "0"][0]
            before = int(num(r["2020年（令和2年）の人口（組替）"]))
            if before:
                assert popu - before == int(r["5年間の人口増減数"]), code
            rows.append({"code": code, "name": name, "popu2025": popu, "popu2020": before,
                         "area": num(r["面積（参考）"]), "density": num(r["人口密度"])})
        for y in YEARS:
            rows.sort(key=lambda r: -r[f"popu{y}"])
            assign_rank(rows, key=lambda r: r[f"popu{y}"])
            for r in rows:
                r[f"order{y}"] = r.pop("order")
        return sorted(rows, key=lambda r: r["code"])
