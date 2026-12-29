"""data/masters/*.json のローダ。抽出元は旧 PopulationClass.cs (tools/extract_masters.py)。"""
import json
from pathlib import Path

MASTERS_DIR = Path(__file__).resolve().parent.parent / "data" / "masters"


def _load(name: str, default=None):
    path = MASTERS_DIR / name
    if not path.exists() and default is not None:
        return default
    return json.loads(path.read_text(encoding="utf-8"))


PREF_CODE: dict = _load("prefcode.json")            # {"01": "北海道", ...} 47件
CITY_DIC: dict = _load("citydic20161010.json")      # {"01100": "札幌市", ...} 1741件
CITY_DIC.update({
    "28221": "丹波篠山市",  # 篠山市から 2019-05-01 に改称
    "40305": "那珂川市",    # 那珂川町から 2018-10-01 に市制施行 (コードは 40231 に変わった)
})
AGES2: list = _load("ages2.json")                   # 総数〜年齢不詳 20件 (日本以外の国用)
AGES3: list = _load("ages3.json")                   # 総数〜年齢不詳 21件
CODETRANS_PD: dict = _load("codetrans20151001.json")  # pd(国勢調査)用コード変換
COUNTRY_CODE: dict = _load("countrycode.json")        # 33カ国 (JP含む)

# 旧サイトの RedirectToActionPermanent (PopulationController.City)
CITY_REDIRECTS = {
    "03305": "03216",  # 滝沢村 → 滝沢市
    "04423": "04216",  # 富谷町 → 富谷市
    "09367": "09203",  # 岩舟町 → 栃木市
}

# IPSS「日本の地域別将来推計人口(令和5年推計)」(2023年12月時点の市町村)との
# コード差異。CITY_DIC は2016-10-10時点のため、それ以降の市制施行等で
# コードが変わった市町村のみ対象 (citizenlib/ipss.py で参照)。
IPSS_CODE_TRANS = {
    "40305": "40231",  # 那珂川町 → 那珂川市 (2018-10-01 市制施行)
}

# 旧 Utils.ChangeCodeAfter2010 (Models/Utils.cs)。ListOfCitiesByTfr のリンク先解決用
# (TFR統計は2010年以前のコードのままだが、City ページへのリンクは合併後コードにする)
# 2026-07-06: e-Stat LOD の廃置分合データ (citizenlib/municipal.py) との突合で
# 旧C#の誤りを発見・修正: 東出雲町(32304)の編入先は松江市(32201)。
# 旧値の出雲市(32203)は斐川町(32401)の編入先と取り違えていた
CHANGE_CODE_AFTER_2010 = {
    "03422": "03209", "09321": "09203", "11226": "11203", "11445": "11246",
    "12402": "12239", "17344": "17212", "23304": "23238", "23481": "23213",
    "23482": "23213", "23483": "23213", "32304": "32201", "32401": "32203",
    "43201": "43100",
}


def cities_of_pref(pref: str) -> dict:
    """都道府県コード(2桁)配下の市町村 (定義順=コード順)。"""
    return {k: v for k, v in CITY_DIC.items() if k.startswith(pref)}
