"""国立社会保障・人口問題研究所(IPSS)「日本の地域別将来推計人口(令和5(2023)年推計)」。

data/legacy/Projection2023/population.csv を読む (作るのは tools/fetch_ipss.py)。
1行 = 地域 × 男女 (1 男、2 女) × 年。男女計は男と女の和 (元の表でも同じ値)。
2020年は「国勢調査による実績値」(推計ではない)。
福島県浜通り13市町村は、市町村ごとの推計が無い。
"""
import csv
from pathlib import Path

from . import masters

PROJECTION_YEARS = [2020, 2025, 2030, 2035, 2040, 2045, 2050]
AGES = [f"{a}～{a + 4}歳" for a in range(0, 95, 5)] + ["95歳以上"]
_SERIES = ["総数"] + AGES[:18] + ["90歳以上", "年齢不詳"]  # Ages3 の21行


class IpssData:
    def __init__(self, source_root: Path):
        self._table = {}
        path = Path(source_root) / "Projection2023" / "population.csv"
        with path.open(encoding="utf-8", newline="") as f:
            for r in csv.DictReader(f):
                v = [int(r[a]) for a in AGES]
                # 90～94歳と95歳以上を「90歳以上」に合わせる。推計に年齢不詳は無いので 0
                self._table[r["code"], r["sex"], int(r["year"])] = (
                    [sum(v)] + v[:18] + [v[18] + v[19], 0])

    def _model(self, codes: list) -> dict:
        """{total, male, female: 21行×7列}。codes が複数なら合計。"""
        def block(sexes: str) -> list:
            years = [[sum(x) for x in zip(*(self._table[c, s, y] for c in codes for s in sexes))]
                     for y in PROJECTION_YEARS]
            return [{"series": name, "population": [y[i] for y in years]}
                    for i, name in enumerate(_SERIES)]
        return {"total": block("12"), "male": block("1"), "female": block("2")}

    def city(self, code: str) -> dict | None:
        """市区町村コード(5桁)。推計が無ければ None (福島県浜通り13市町村)。

        CITY_DIC (2016-10-10時点) 以降の市制施行等によるコード変更は
        masters.IPSS_CODE_TRANS で吸収する。
        """
        code = masters.IPSS_CODE_TRANS.get(code, code)
        return self._model([code]) if (code, "1", PROJECTION_YEARS[0]) in self._table else None

    def prefecture(self, pref: str) -> dict:
        """都道府県計。福島県は浜通りの推計も含む。"""
        return self._model([pref + "000"])

    def japan(self) -> dict:
        """全国計 (47都道府県の合算)。Country/JP に使う。

        IPSSの全国推計(日本の将来推計人口)とは別物だが、市町村・都道府県ページ
        との完全整合(合算=全国)を優先して都道府県合算を採用する。
        """
        return self._model([p + "000" for p in masters.PREF_CODE])
