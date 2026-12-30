# 配置の手順 (deb2)

ecitizen.jp は、自前のサーバー **deb2** の Caddy が `public/` の中身を
そのまま配る。前に Cloudflare が入る (DNS とキャッシュ)。

2026-12-28 までの手順は Cloudflare Pages (`deploy.py`、cf-publish) だった。
いまは使わない。前の手順書は `git show 25e86b4c:docs/DEPLOY.md` で読める。

| 物 | deb2 での場所 | 元 |
|----|---------------|----|
| ページ | `/srv/ecitizen/www/` (所有者 dev) | `public/` |
| Caddy のサイト | `/etc/caddy/sites/ecitizen.jp.caddy` | `deb2/ecitizen.jp.caddy` |
| 証明書 (自己署名) | `/etc/caddy/certs/ecitizen.jp.{pem,key}` | — |
| アクセスの記録 | `/var/log/caddy/ecitizen-access.log` | — |

deb2 の Caddy はほかのサイトも配っている。ecitizen の分だけを触る。

## 1. ビルド

```bash
python build_data.py         # data/ を更新した時だけ
python generate.py --clean   # public/ を作る
```

- `public/Statdb/` には `statdb_app/build/web` (Flutter Web 版) と
  `data/statdb/` (カタログ) が入る。どちらも git 管理外なので、
  新しい PC では [MANUAL.md](MANUAL.md) §2 と §5.2 で先に作る
- 広告と GA4 の番号は `config.json` (git 管理外、MANUAL.md §8)。
  広告は休止中 (2026-12-30 から。`"adsense": true` で戻る)

## 2. ページを置く

```bash
rsync -a --delete --dry-run --stats public/ deb2:/srv/ecitizen/www/   # 変わる数を見る
rsync -a --delete public/ deb2:/srv/ecitizen/www/
```

ページだけなら Caddy の再読み込みは要らない。

## 3. Caddy のサイトを替える

`public/_redirects` かページの置き場所 (フォルダー) が変わった時だけ。

```bash
python3 deb2/make_caddy.py > deb2/ecitizen.jp.caddy   # ビルドの後に
git diff deb2/ecitizen.jp.caddy                       # 変わっていなければここまで
scp deb2/ecitizen.jp.caddy deb2:/tmp/
```

deb2 で (前のファイルを残し、検査が通ってから読み込む):

```bash
sudo cp -p /etc/caddy/sites/ecitizen.jp.caddy /root/ecitizen.jp.caddy.bak
sudo install -m 644 /tmp/ecitizen.jp.caddy /etc/caddy/sites/ecitizen.jp.caddy
sudo -u caddy caddy validate --config /etc/caddy/Caddyfile
sudo systemctl reload caddy
```

`validate` が通らなければ、reload せずに前のファイルへ戻す。

## 4. 確かめる

DNS を通さず deb2 を直に見る (`DEB2` は deb2 の IP アドレス。証明書が
自己署名なので `-k` が要る):

```bash
curl -skI --resolve ecitizen.jp:443:$DEB2 https://ecitizen.jp/ | head -1
curl -sk --resolve ecitizen.jp:443:$DEB2 https://ecitizen.jp/Statdb/data/catalog.json | head -c 40
curl -skI --resolve ecitizen.jp:443:$DEB2 https://ecitizen.jp/x-12-arima/win-x-12/ | grep -i location
```

ブラウザーで見る所: `/`、`/Population/City/01100/`、`/Lg/Map`、`/Statdb/`。

`/contacts/` の 404 は正しい (お問い合わせフォームは廃止、K2)。

## 5. Cloudflare と DNS

設定の画面は運営者が触る。

- SSL/TLS は「フル」(証明書が自己署名のため。「フル (厳密)」では開けない)
- 「常に HTTPS を使用」(Always Use HTTPS) を**オン**。deb2 は 80 番を開けて
  いないので、オフのままだと `http://ecitizen.jp/` で来た人が開けない
- `ecitizen.jp` と `www` の A レコードを deb2 の外側の IP アドレスに向け、
  プロキシ (オレンジの雲) は入れておく
- `/Statdb/data/*`、`/css/*`、画像、人口の JSON は 1 日のキャッシュ、
  ほかは `no-cache` を Caddy が付ける。急いで替えたい時は
  Cloudflare の画面でキャッシュを消す
