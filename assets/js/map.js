// 市町村マップ検索 (/Lg/Map)。/Lg/Map/data/*.json (tools/build_map.py が作る) を SVG で描く。外の地図は使わない。
// The address keeps the place: #13 is Tokyo, #13101 is Chiyoda.
(function () {
    "use strict";
    var NS = "http://www.w3.org/2000/svg";
    var $ = function (id) { return document.getElementById(id); };
    var svg = $("map"), info = $("map-info"), selPref = $("map-pref"), selCity = $("map-city");
    var cache = {}, data = null, items = [], paths = [], labels = [], view = null, chosen = -1, drag = null, moved = false;

    function load(key) {
        cache[key] = cache[key] || fetch("/Lg/Map/data/" + key + ".json").then(function (r) {
            if (!r.ok) throw new Error(r.status);
            return r.json();
        });
        return cache[key];
    }

    function el(name, attrs, parent) {
        var e = document.createElementNS(NS, name);
        for (var k in attrs) e.setAttribute(k, attrs[k]);
        parent.appendChild(e);
        return e;
    }

    function draw(d) {
        data = d;
        items = d.prefs || d.cities;
        chosen = -1;
        svg.textContent = "";
        var g = el("g", { "class": "map-areas" }, svg), t = el("g", { "class": "map-labels" }, svg);
        paths = items.map(function (it, i) {
            var p = el("path", { d: it.d, "data-i": i }, g);
            if (!d.prefs && !it.page) p.setAttribute("class", "nopage");
            el("title", {}, p).textContent = it.name;
            return p;
        });
        labels = items.map(function (it) {
            var x = el("text", { x: it.at[0], y: it.at[1] }, t);
            x.textContent = d.prefs ? it.name.replace(/[都府県]$/, "") : it.name;
            return x;
        });
        if (d.box) el("rect", { x: d.box[0], y: d.box[1], width: d.box[2], height: d.box[3], "class": "map-box" }, svg);
        $("map-back").hidden = !!d.prefs;
        setView(pad(d.view, 0.03));
    }

    function pad(v, by) { return [v[0] - v[2] * by, v[1] - v[3] * by, v[2] * (1 + 2 * by), v[3] * (1 + 2 * by)]; }
    // units of the map in one pixel of the screen
    function unit() { return Math.max(view[2] / svg.clientWidth, view[3] / svg.clientHeight); }

    function setView(v) {
        view = v;
        svg.setAttribute("viewBox", v.map(Math.round).join(" "));
        var u = unit(), size = (data.prefs ? 10.5 : 12) * u, taken = [];
        svg.classList.toggle("zoomed", v[2] < data.view[2] * 0.95);
        // names only where they fit: inside the area, or with nothing written there yet
        items.forEach(function (it, i) {
            var t = labels[i], w = t.textContent.length * size, h = size * 0.95;
            var b = it.box || (it.box = paths[i].getBBox());
            var r = [it.at[0] - w / 2, it.at[1] - h / 2, it.at[0] + w / 2, it.at[1] + h / 2];
            var fits = i === chosen || ((data.prefs || w < b.width * 1.15) && !taken.some(function (o) {
                return r[0] < o[2] && r[2] > o[0] && r[1] < o[3] && r[3] > o[1];
            }));
            t.style.display = fits ? "" : "none";
            t.style.fontSize = size + "px";
            if (fits) taken.push(r);
        });
    }

    function zoom(by, x, y) {
        if (!view) return;
        var w = view[2] * by;
        if (w < 200 || w > data.size[0] * 3 + data.view[2]) return;
        if (x === undefined) { x = view[0] + view[2] / 2; y = view[1] + view[3] / 2; }
        setView([x - (x - view[0]) * by, y - (y - view[1]) * by, w, view[3] * by]);
    }

    function point(e) {
        var p = svg.createSVGPoint();
        p.x = e.clientX; p.y = e.clientY;
        return p.matrixTransform(svg.getScreenCTM().inverse());
    }

    function degrees(x, y) {
        var g = data.grid, rad = 180 / Math.PI;
        return [(2 * Math.atan(Math.exp(g[1] - y / g[2])) - Math.PI / 2) * rad, (g[0] + x / g[2]) * rad];
    }

    function say(name, links, at) {
        info.textContent = "";
        var b = document.createElement("strong");
        b.textContent = name;
        info.appendChild(b);
        links.forEach(function (l) {
            var a = document.createElement("a");
            a.href = l[1];
            a.textContent = l[0];
            info.appendChild(a);
        });
        if (at) {
            var s = document.createElement("span");
            s.textContent = "緯度 " + at[0].toFixed(4) + "　経度 " + at[1].toFixed(4);
            info.appendChild(s);
        }
    }

    // at: where the map was pressed; without it the map moves to the place
    function choose(i, at) {
        if (chosen >= 0) paths[chosen].classList.remove("chosen");
        chosen = i;
        var c = items[i], p = paths[i];
        p.classList.add("chosen");
        p.parentNode.appendChild(p); // on top, so that its edge is seen all around
        selCity.value = c.code;
        say(data.name + c.name, c.page ? [["人口のグラフ", "/Population/City/" + c.code], ["人口ピラミッド", "/Population/CityPyramid/" + c.code]] : [],
            at || degrees(c.at[0], c.at[1]));
        if (at) { setView(view); return; }
        var b = p.getBBox(), w = Math.max(b.width, b.height, data.view[2] / 12) * 2.2;
        w = Math.min(w, Math.max(data.view[2], b.width * 1.2));
        if (w > data.view[2] * 1.5) { // islands far apart: show the main one
            w = data.view[2] / 2;
            b = { x: c.at[0], y: c.at[1], width: 0, height: 0 };
        }
        setView([b.x + b.width / 2 - w / 2, b.y + b.height / 2 - w / 2, w, w]);
    }

    function show() {
        var m = location.hash.match(/^#(\d{2})(\d{3})?$/), pref = m ? m[1] : "", code = m && m[2] ? m[1] + m[2] : "";
        load(pref || "japan").then(function (d) {
            if (data !== d) draw(d);
            selPref.value = pref;
            selCity.disabled = !pref;
            if (!pref) {
                selCity.innerHTML = '<option value="">　　　</option>';
                say("都道府県を選んでください", []);
                return;
            }
            selCity.textContent = "";
            [{ code: "", name: "選んでください" }].concat(d.cities.filter(function (c) { return c.code; })).forEach(function (c) {
                selCity.add(new Option(c.name, c.code));
            });
            var i = d.cities.findIndex(function (c) { return code && c.code === code; });
            if (i >= 0) { choose(i); return; }
            say(d.name, [["人口のグラフ", "/Population/Prefecture/" + pref], ["人口ピラミッド", "/Population/PrefPyramid/" + pref]]);
        }).catch(function () {
            delete cache[pref || "japan"];
            say("地図を読み込めませんでした。ページを開き直してください", []);
        });
    }

    svg.addEventListener("click", function (e) {
        var i = e.target.getAttribute && e.target.getAttribute("data-i");
        if (moved || i === null) return;
        i = +i;
        if (data.prefs) { location.hash = items[i].code; return; }
        var p = point(e);
        choose(i, degrees(p.x, p.y));
        if (items[i].code) history.replaceState(null, "", "#" + items[i].code);
    });
    svg.addEventListener("pointerdown", function (e) {
        moved = false;
        if (e.pointerType !== "mouse" && !svg.classList.contains("zoomed")) return; // the page scrolls
        drag = { x: e.clientX, y: e.clientY, view: view, id: e.pointerId };
    });
    svg.addEventListener("pointermove", function (e) {
        if (!drag || e.pointerId !== drag.id) return;
        var dx = e.clientX - drag.x, dy = e.clientY - drag.y;
        if (!moved && Math.abs(dx) + Math.abs(dy) < 6) return;
        if (!moved) { moved = true; svg.setPointerCapture(drag.id); }
        var u = unit(), v = drag.view;
        view = [v[0] - dx * u, v[1] - dy * u, v[2], v[3]];
        svg.setAttribute("viewBox", view.map(Math.round).join(" "));
    });
    ["pointerup", "pointercancel"].forEach(function (n) {
        svg.addEventListener(n, function () { drag = null; });
    });
    svg.addEventListener("wheel", function (e) {
        if (!e.ctrlKey && !e.metaKey) return; // the page scrolls
        e.preventDefault();
        var p = point(e);
        zoom(e.deltaY < 0 ? 0.8 : 1.25, p.x, p.y);
    }, { passive: false });
    $("map-in").addEventListener("click", function () { zoom(0.6); });
    $("map-out").addEventListener("click", function () { zoom(1 / 0.6); });
    $("map-reset").addEventListener("click", function () { if (data) setView(pad(data.view, 0.03)); });
    $("map-back").addEventListener("click", function () { location.hash = ""; });
    selPref.addEventListener("change", function () { location.hash = this.value; });
    selCity.addEventListener("change", function () { location.hash = this.value || selPref.value; });
    window.addEventListener("hashchange", show);
    window.addEventListener("resize", function () { if (view) setView(view); });
    show();
})();
