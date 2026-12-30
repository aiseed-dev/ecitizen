# ライセンス構成 (NOTICE)

このリポジトリはプログラムとデータでライセンスが異なる。

## プログラム — AGPL-3.0-or-later

Copyright (C) 2011-2026 ecitizen.jp

ビルドスクリプト (`build_data.py`, `generate.py`, `citizenlib/`, `tools/`)、
テンプレート (`templates/`)、CSS/JS (`assets/css/`, `assets/js/`)、
Statdb アプリ (`statdb_app/`, `statdb_flet/`) は
GNU Affero General Public License v3.0 またはそれ以降 ([LICENSE](LICENSE))。

## データ — CC BY 4.0 (AGPL の対象外)

Copyright (C) aiseed.dev

このリポジトリに同梱する加工済みデータは
[Creative Commons Attribution 4.0 International (CC BY 4.0)](https://creativecommons.org/licenses/by/4.0/deed.ja)。
クレジットは「aiseed.dev (統計メモ帳)」を表示すること。
あわせて、元データの出典 (総務省統計局等、下表) も明記すること。

| パス | 内容 | 元データの出典 |
|------|------|---------------|
| `data/legacy/App_Data/` | 国勢調査 1980-2015・将来推計・面積・TFR 等の加工済み統計データ | 政府統計の総合窓口 (e-Stat)・総務省統計局。政府標準利用規約 (CC BY 4.0 互換) |
| `data/legacy/Census2025/` | 令和7年国勢調査の年齢別人口 (2020年・2025年の不詳補完値)、人口増減、面積 | 「令和7年国勢調査」(総務省統計局) を e-Stat の API 機能で取得して加工。政府標準利用規約 (CC BY 4.0 互換) |
| `data/legacy/wwwroot/` | 旧サイトの図版・アイコン | aiseed.dev 自作 |
| `data/masters/` | 市町村名・廃置分合等のマスター | e-Stat 統計LOD + 自作 |
| `data/map/` | 市町村マップ検索の境界 (形を簡単にし、小さな島を省いた物) | 「国土数値情報(行政区域データ)」(国土交通省) 2026年1月1日時点を加工して作成 (CC BY 4.0) |
| `data/statdb/` (git 管理外) | 統計表のカタログ | 政府統計の総合窓口 (e-Stat) の API 機能で取得。カタログの内容は国が保証するものではない |
| `data/legacy/Projection2023/` | 市町村別・都道府県別の将来推計人口 (男女・5歳階級、2020年～2050年) | 「日本の地域別将来推計人口(令和5(2023)年推計)」(国立社会保障・人口問題研究所) (https://www.ipss.go.jp/pp-shicyoson/j/shicyoson23/t-page.asp) (2026年12月28日に利用) を加工して作成。公共データ利用規約 (第1.0版) |
| `data/legacy/Europe/population.csv`、`projection.csv` | ヨーロッパの国の人口 1980-2020 と将来推計 | Eurostat の demo_pjangroup と proj_23np (EUROPOP2023) を加工 (CC BY 4.0) |
| `data/legacy/Europe/projection_uk.csv` | 英国の将来推計人口 | ONS「National population projections: 2024-based」を加工。Contains public sector information licensed under the Open Government Licence v3.0 |
| `data/raw/` (git 管理外) | 取得したままの表の控え | 各出典の条件のまま |

生成サイト (ecitizen.jp) 上の統計データの利用も同条件
(CC BY 4.0 + 各ページ記載の出典明記)。

## フォント

フォントはリポジトリに同梱しない。チャート生成 (matplotlib) と
テストは、ビルド環境にインストールされたモリサワ BIZ UDゴシック
(SIL OFL 1.1。Debian/Ubuntu は fonts-morisawa-bizud-gothic) を使う。
配信サイトのページはフォントを配信しない (システムフォント方針)。
Statdb アプリ (`/Statdb/`) だけは、BIZ UDPゴシック Regular を入れて配る
(Copyright 2022 The BIZ UDGothic Project Authors
(https://github.com/googlefonts/morisawa-biz-ud-gothic)、SIL OFL 1.1
https://scripts.sil.org/OFL )。
