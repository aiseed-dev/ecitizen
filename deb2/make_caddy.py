#!/usr/bin/env python3
"""Write the Caddy site of ecitizen.jp from public/ (run generate.py first).

usage: python3 deb2/make_caddy.py [--listen ADDR --root DIR --tls LINE --log FILE] > deb2/ecitizen.jp.caddy

public/_redirects is in the format of Cloudflare Pages: a trailing * matches the rest.
"""
import argparse
import re
from pathlib import Path

PUBLIC = Path(__file__).resolve().parent.parent / "public"


def redirects(text: str) -> list[str]:
    """One block per target, in the order of the file (inside route, the first match wins)."""
    groups: dict[tuple[str, str], list[str]] = {}
    splats = []
    for line in text.splitlines():
        if not line.strip() or line.startswith("#"):
            continue
        src, dst, code = line.split()
        if code == "200":
            continue  # the explorer, written by hand below
        if dst.endswith("sid=:splat"):
            continue  # written by hand below: only the 10-digit numbers exist there
        if dst.endswith("/:splat"):  # one part of a path, in any case, into the new address
            name = f"s{len(splats) // 2}"
            splats += [f"@{name} path_regexp {name} ^(?i:{re.escape(src[:-1])})([^/]+)/?$",
                       f"redir @{name} {dst.removesuffix(':splat')}{{re.{name}.1}} {code}"]
            continue
        paths = groups.setdefault((dst, code), [])
        paths += [src] if src.endswith("*") else [src.rstrip("/"), src.rstrip("/") + "/"]
    out = []
    for n, ((dst, code), paths) in enumerate(groups.items()):
        # the path matcher ignores case, so one spelling of each is enough
        paths = list({p.lower(): p for p in reversed(paths)}.values())[::-1]
        out += [f"@r{n} path {' '.join(paths)}", f"redir @r{n} {dst} {code}"]
    return splats + out


def sections() -> list[str]:
    """Folders that are not one city, table or year: /Population/City, /Lc/Mame, ..."""
    found = set()
    for d in PUBLIC.rglob("*"):
        if d.is_dir():
            rel = d.relative_to(PUBLIC).as_posix()
            if not re.search(r"(^|/)(_?[A-Z]?\d+|_?[A-Z]\d.*|[A-Z]{1,2}|css|js|images|media|Statdb)(/|$)", rel):
                found.add("/" + rel)
    return sorted(found, key=lambda p: (-p.count("/"), -len(p), p))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--listen", default="ecitizen.jp, www.ecitizen.jp")
    ap.add_argument("--root", default="/srv/ecitizen/www")
    ap.add_argument("--tls", default="tls /etc/caddy/certs/ecitizen.jp.pem /etc/caddy/certs/ecitizen.jp.key")
    ap.add_argument("--log", default="/var/log/caddy/ecitizen-access.log")
    a = ap.parse_args()

    # The explorer keeps its place after a #, so the old addresses go to the same list there
    explorer = [
        '@stats path_regexp stats ^/(?i:statdb/stats(?:index|titlelist))/([0-9]{8})/?$',
        'redir @stats /Statdb/#/stats/1/{re.stats.1} 302',
        '@area path_regexp area ^/(?i:statdb/sastats(?:index|titlelist))/([0-9]{8})/?$',
        'redir @area /Statdb/#/stats/2/{re.area.1} 302',
        '@latest path /Statdb/LatestInfo /Statdb/LatestInfoSets/*',
        'redir @latest /Statdb/#/latest 302',
        "@statdb {",
        "\tpath /Statdb /Statdb/*",
        "\tnot path_regexp ^/Statdb/$",
        "\tnot path /Statdb/data/*",
        "\tnot file {path}",
        "}",
        "redir @statdb /Statdb/ 302",
    ] if (PUBLIC / "Statdb" / "index.html").exists() else []
    route = [
        "@hidden path /_redirects /_headers",
        "error @hidden 404",
        '@table path_regexp table ^/(?i:statdb/stats(?:data|meta))/([0-9]{10})/?$',
        'redir @table https://www.e-stat.go.jp/dbview?sid={re.table.1} 302',
        *explorer,
        "# the Excel files of the old site, and the CSV files of 2026-12-29",
        '@xls path_regexp xls ^/(?i:download/population|population/csv)/([0-9A-Za-z]+)\\.(?:xls|csv)$',
        "redir @xls /Population/Xlsx/{re.xls.1}.xlsx 301",
        "# the old site had the order of the 2015 ranking in the query",
        *(line for order in ("inc", "rate", "code") for line in (
            f"@{order} {{",
            "\tpath_regexp " + order + " ^/(?i:population/population2015)(/[0-9]{2})?/?$",
            f"\tquery order={order}",
            "}",
            f"redir @{order} /Population/Population2015{{re.{order}.1}}/{order}/ 301")),
        *redirects((PUBLIC / "_redirects").read_text(encoding="utf-8")),
        "# the old site did not care about case, and links to /population/ and /ssds itself",
        "map {path} {canon} {",
        *(f"\t~(?i)^{re.escape(p)}(/.*)?$ {p}${{1}}" for p in sections()),
        '\tdefault ""',
        "}",
        "@case {",
        "\tnot file {path} {path}/index.html",
        "\tvars_regexp {canon} .",
        "\tfile {canon} {canon}/index.html",
        "}",
        "redir @case {canon} 301",
        "# the old site took /Sac/1 for /Sac/01, and showed the front page for any other number",
        "@sac1 path_regexp sac1 ^/(?i:sac)/([1-9])/?$",
        "redir @sac1 /sac/0{re.sac1.1} 301",
        "@sac {",
        "\tpath /sac/*",
        "\tnot file {path} {path}/index.html",
        "}",
        "redir @sac /sac 301",
        "# indicators that e-Stat no longer has",
        "@gone {",
        "\tpath /Ssds/Indicators/*",
        "\tnot file {path} {path}/index.html",
        "}",
        "redir @gone /Ssds 302",
        "# the page at the address without a slash, as the old site has it, and without a redirect",
        "try_files {path} {path}/index.html",
        "file_server",
    ]
    lines = [
        "# ecitizen.jp on deb2 (/etc/caddy/sites/ecitizen.jp.caddy), written by deb2/make_caddy.py: static files.",
        '# Cloudflare is in front; the certificate is self-signed (SSL/TLS mode "Full").',
        f"{a.listen} {{",
        *([f"\t{a.tls}"] if a.tls else []),
        f"\troot * {a.root}",
        "\tencode zstd gzip",
        "\theader -Server",
        *([f"\tlog {{\n\t\toutput file {a.log} {{\n\t\t\troll_size 20mb\n\t\t\troll_keep 5\n\t\t}}\n\t}}"] if a.log else []),
        '\theader ?Cache-Control "no-cache"',
        "\t@assets path /css/* /js/* /images/* /media/* /favicon.ico /Lg/Map/data/* /Statdb/data/* /Statdb/canvaskit/* /Population/CityData/* /Population/CityList/* /Population/PrefData/* /Population/CountryData/*",
        '\theader @assets Cache-Control "public, max-age=86400"',
        "\troute {",
        *("\t\t" + r for r in route),
        "\t}",
        "\thandle_errors {",
        "\t\trewrite * /404.html",
        "\t\tfile_server",
        "\t}",
        "}",
    ]
    print("\n".join(lines))


if __name__ == "__main__":
    main()
