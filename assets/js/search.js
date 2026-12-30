// サイト内検索 (DESIGN.md §22)。ページの題名の一覧を読み、ブラウザの中で探す。
(function () {
    "use strict";

    var LIMIT = 20;
    var box = document.querySelector(".search-page input[name=q]");
    var status = document.getElementById("search-status");
    var results = document.getElementById("search-results");
    var loading = null;

    // 全角と半角、大文字と小文字、ヶとケ (霞ヶ浦、霞ケ浦) を区別しない
    function fold(s) {
        return s.normalize("NFKC").toLowerCase().replace(/ヶ/g, "ケ").replace(/ヵ/g, "カ");
    }

    // [{name, items: [{url, title, key, head}]}]
    function load() {
        loading = loading || fetch(results.dataset.index).then(function (r) {
            if (!r.ok) throw new Error(r.status);
            return r.json();
        }).then(function (groups) {
            return groups.map(function (g) {
                return {name: g.name, items: g.items.map(function (i) {
                    var key = fold(i[1]);
                    return {url: i[0], title: i[1], key: key, head: key.split(" - ")[0]};
                })};
            });
        });
        return loading;
    }

    // 小さいほど上。探す言葉がページの名前そのもの、名前の終わり (東京都新宿区)、
    // 名前の初め、名前の中、説明の中、の順
    function score(item, words) {
        var total = 0;
        for (var n = 0; n < words.length; n++) {
            var w = words[n];
            if (/^\d{5,6}$/.test(w) && item.url.split("/").indexOf(w.slice(0, 5)) >= 0) continue;
            if (item.key.indexOf(w) < 0) return -1;
            var at = item.head.indexOf(w);
            total += item.head === w ? 0
                : at >= 0 && at + w.length === item.head.length ? 1
                : at === 0 ? 2 : at > 0 ? 3 : 4;
        }
        return total;
    }

    function show(list, hits, from) {
        hits.slice(from, from + LIMIT).forEach(function (h) {
            var li = document.createElement("li");
            var a = document.createElement("a");
            a.href = h.item.url;
            a.textContent = h.item.title;
            li.appendChild(a);
            list.appendChild(li);
        });
    }

    function search(q) {
        var words = fold(q).split(/\s+/).filter(Boolean);
        document.title = (q ? q + " - " : "") + "サイト内検索 - 統計メモ帳";
        if (!words.length) {
            results.textContent = "";
            status.textContent = "市区町村、都道府県、国、統計の名前で、このサイトのページを探せます。";
            return;
        }
        status.textContent = "探しています…";
        load().then(function (groups) {
            if (q !== current()) return;
            var total = 0;
            results.textContent = "";
            groups.forEach(function (g) {
                var hits = [];
                g.items.forEach(function (item, n) {
                    var s = score(item, words);
                    if (s >= 0) hits.push({item: item, s: s, n: n});
                });
                if (!hits.length) return;
                total += hits.length;
                hits.sort(function (a, b) {
                    return a.s - b.s || a.item.head.length - b.item.head.length || a.n - b.n;
                });
                var h = document.createElement("h3");
                h.textContent = g.name + " (" + hits.length.toLocaleString() + "件)";
                var list = document.createElement("ul");
                list.className = "search-list";
                results.appendChild(h);
                results.appendChild(list);
                show(list, hits, 0);
                if (hits.length > LIMIT) {
                    var more = document.createElement("button");
                    more.type = "button";
                    more.textContent = "続きを表示";
                    more.addEventListener("click", function () {
                        show(list, hits, list.children.length);
                        if (list.children.length >= hits.length) more.remove();
                    });
                    results.appendChild(more);
                }
            });
            status.textContent = total
                ? "「" + q + "」のページが " + total.toLocaleString() + " 件あります。"
                : "「" + q + "」のページは見つかりませんでした。短い言葉にするか、言葉を減らしてみてください。";
        }).catch(function () {
            loading = null;
            status.textContent = "検索の一覧を読めませんでした。ページを開き直してください。";
        });
    }

    function current() {
        var q = location.hash.slice(1) || new URLSearchParams(location.search).get("q") || "";
        try {
            return (location.hash ? decodeURIComponent(q) : q).trim();
        } catch (e) {
            return q.trim();
        }
    }

    function run() {
        box.value = current();
        search(box.value);
    }

    window.addEventListener("hashchange", run);
    run();
    if (!box.value) box.focus();
})();
