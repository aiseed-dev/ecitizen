# 実装状況 (フェーズ別)

移行プロジェクトの進捗チェックリスト。設計は [DESIGN.md](DESIGN.md)。

- [x] Phase 0: 基盤 (レイアウト・自前 CSS・マスター抽出・アセット)
- [x] Phase 1: `/Population/City/{code}` 1,741 市町村 + `CityData/{code}.json` + `CityList/{pref}.json`
- [x] Phase 2: Prefecture (47) / Country (33) / CityPyramid (1,741) /
      Ranking2045 (全国+都道府県別) / ListOfCitiesByArea / ListOfCitiesByTfr /
      CityAging2045 / CityOldOld2045
- [x] Population2020統合(K11): City/Pref の census に2020年実績値を追加、
      projection を IPSS令和5年推計(2020-2050)に全面更新 (DESIGN.md §13)
- [x] Country(海外)データ更新(K12): census を Eurostat、projection を
      EUROPOP2023(UKのみONS 2024年基準)に全面更新 (DESIGN.md §14)
- [x] PrefPyramid (47件、都道府県版人口ピラミッド)
- [x] CountryPyramid (33件、JP含む。Eurostat/ONSから男女別データを追加取得。DESIGN.md §15.2)
- [x] Population2015 ランキング (人口順/増減数順/増減率順/コード順 × 全国+47都道府県 = 192ページ)
- [x] Census2010 (2010年国勢調査人口と2008年推計の比較。DESIGN.md §16。
      旧Population2010Controllerの他ルートはPhase2既存機能の重複ルート、
      またはe-Stat直叩き系のためPhase3へ整理・移動)
      (City3d/Country3d/Prefecture3d は廃止・移植しない。K10)
- [x] Phase 3 (一部): Ssds 都道府県ランキング (社会・人口統計体系26表、
      5,356項目×47都道府県。トップ+分野別カタログ26+県別1,222+項目別5,356ページ。
      DESIGN.md §21)
- [ ] Phase 3 (残り): Lg (市町村の統計) / Aging2015 / Young2015 / Migration 系
- [x] 市町村マップ検索 `/Lg/Map` (2026-12-29。国土数値情報 N03 → `data/map/` → SVG。
      Google マップは使わない)
- [x] Statdb Web 版をサイトに入れた (2026-12-29。`/Statdb/`、カタログ `/Statdb/data/`、
      AI 向けの案内 `/llms.txt`)。カタログは 2026-12-29 取得、298統計・235,281表
- [ ] Phase 4 (残り): Statdb のネイティブ版 (**Flutter に決定 K13、Web + PC + スマホの
      マルチプラットフォーム展開。仕様書 = DESIGN.md §17**。
      未決 D6: 統計表実データの扱い / D7: ネイティブ版の配布方法。
      データ契約 = DATA_CONTRACT.md §2.9)
- [x] 季節調整セクション刷新 (X-13ARIMA-SEATS 中心・Linux中心の新3ページ、
      旧X-12-ARIMA記事4本は /x-12-arima/archive/ へ301+バナー。DESIGN.md §19)
- [x] ホーム (/) と人口トップ (/Population/)。JP/EUの4区分チャートは
      ビルド時SVG (旧CountryBy4AgeGroupの置き換え)
- [x] 静的コンテンツ: /about/ /privacy/ /gdp/ /gdp/fertility-rate-and-gdp/
      /io/ /excel-vba/ (旧Razorから本文抽出して移植。/Search は廃止APIのため
      移植せず、自前の検索 /search/ で代替。DESIGN.md §22)
- [x] Phase 5 (一部): 404.html、sitemap.xml (全ページ自動生成)
- [x] 配信先を Cloudflare Pages から deb2 (自前のサーバー、Caddy) に変更し、
      旧 URL の転送ごと配置 (2026-12-28。DEPLOY.md)
- [x] 令和7年(2025年)国勢調査 (2026-12-29): 市町村・都道府県・日本のページ、人口ピラミッド、
      基本情報、ランキング (Population2025 / Aging2025 / Young2025)。2020年も同じ方法の
      不詳補完値に揃えた。福島県浜通りの13市町村にも2020年と2025年を追加 (DATA_CONTRACT §2.1)
- [x] データのダウンロードを xlsx に変更 (2026-12-29。officework で作る。DATA_CONTRACT §3.4.1)
- [x] Phase 5 (残り): 本番切替 (2026-12-29 に DNS を deb2 に向けた。ページ、転送、広告を本番で確認)
- [x] AdSense の画面で、ecitizen.jp の自動広告をオフにした (DESIGN.md K6。2026-12-29 に消えたことを確認)
- [x] 広告を休止した (2026-12-30、DESIGN.md K6)
- [x] 統計APIエクスプローラに BIZ UDPゴシックを入れ、Google のフォントを読まないようにした
      (2026-12-30、DESIGN.md K9)
- [x] 検索欄を Google から自前の検索に替えた (2026-12-30、DESIGN.md §22)
