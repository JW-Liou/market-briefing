"""Build the stock search page: one static docs/stock.html plus the report data it reads.

stock.html renders a stock in the browser from data/market.json (written by fetch_market.py),
data/mentions-index.json (searchable codes) and data/m/<code>.json (everything our reports said
about that code, loaded only when the stock is opened)."""
import json
import re
import shutil
from pathlib import Path

from build_site import (DISCLAIMER, EDITION_LABEL, SITE_TITLE, _page, _tpe, e, search_form)

TW_CODE = re.compile(r"^\d{4,6}[A-Z]?$")
SAFE_CODE = re.compile(r"^[A-Z0-9][A-Z0-9.\-]{0,11}$")  # also the file name under data/m/
MARKET_LABEL = {"TW": "台股", "US": "美股"}


def _market_of(code: str, market: str = "") -> str:
    return MARKET_LABEL.get(market) or ("台股" if TW_CODE.match(code) else "美股")


def _edition(report: dict) -> str:
    return f'{_tpe(report["generated_at"]).strftime("%m/%d")} {EDITION_LABEL.get(report["edition"], "")}'


def collect_mentions(reports: list, predictions: list) -> dict:
    """Everything the reports said about each code: {code: {n, m, news, notes, preds}}, lists newest first."""
    out = {}

    def entry(code, name="", market=""):
        code = str(code).strip().upper()
        if not SAFE_CODE.match(code):  # not a ticker: keep it out of the index and the file system
            return {"n": "", "m": "", "news": [], "notes": [], "preds": []}
        item = out.setdefault(code, {"n": "", "m": _market_of(code, market), "news": [], "notes": [], "preds": []})
        if name and not item["n"]:
            item["n"] = name
        return item

    for r in sorted(reports, key=lambda r: _tpe(r["generated_at"]), reverse=True):
        label = _edition(r)
        for n in sorted(r.get("news") or [], key=lambda n: _tpe(n["time"]), reverse=True):
            news = {"t": n["time"], "ts": _tpe(n["time"]).strftime("%m/%d %H:%M"), "title": n["title"],
                    "why": n["why"], "src": n["source"], "url": n["url"], "impact": n["impact"],
                    "imp": n["importance"], "rid": r["id"], "ed": label}
            seen = set()
            for t in n.get("tickers") or []:
                item = entry(t["code"], t.get("name", ""), t.get("market", ""))
                if id(item) not in seen:
                    seen.add(id(item))
                    item["news"].append(news)
        for s in r.get("stocks") or []:
            entry(s["code"], s.get("name", ""), s.get("market", ""))["notes"].append(
                {"rid": r["id"], "ed": label, "note": s.get("note", "")})

    for p in sorted(predictions, key=lambda p: str(p.get("report_id", "")), reverse=True):
        entry(p["target"])["preds"].append({
            "rid": p.get("report_id", ""), "dir": p.get("direction", ""), "hz": p.get("horizon", ""),
            "reason": p.get("reason", ""), "status": p.get("status", "pending"), "note": p.get("note", "")})
    return out


def build_stock_data(reports: list, predictions: list, market, out_dir: Path) -> None:
    """Write <out_dir>/stock.html, a small search index <out_dir>/data/mentions-index.json
    ({code: [name, market, mention count]}) and one <out_dir>/data/m/<code>.json per mentioned code,
    so a phone downloads only the stock it opens."""
    out_dir = Path(out_dir)
    mentions = collect_mentions(reports, predictions)
    names = {s["c"]: s.get("n", "") for s in (market or {}).get("stocks", []) if isinstance(s, dict) and "c" in s}
    for code, item in mentions.items():
        if not item["n"]:
            item["n"] = names.get(code, "")
    data_dir = out_dir / "data"
    per_code = data_dir / "m"
    shutil.rmtree(per_code, ignore_errors=True)  # codes no longer mentioned must not keep a page
    per_code.mkdir(parents=True)
    index = {}
    for code, item in mentions.items():
        index[code] = [item["n"], item["m"], len(item["news"]) + len(item["notes"]) + len(item["preds"])]
        (per_code / f"{code}.json").write_text(
            json.dumps(item, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    (data_dir / "mentions-index.json").write_text(
        json.dumps(index, ensure_ascii=False, separators=(",", ":"), sort_keys=True), encoding="utf-8")
    (data_dir / "mentions.json").unlink(missing_ok=True)  # replaced by the split files
    (out_dir / "stock.html").write_text(render_stock_page(), encoding="utf-8")


def render_stock_page() -> str:
    body = (
        f'<header class="top"><div class="brand"><a href="index.html">{e(SITE_TITLE)}</a> · 個股查詢</div></header>\n'
        f'{search_form("stock.html")}\n<ul id="sug" class="sug" hidden></ul>\n'
        '<main id="main"><div class="card empty">載入中…</div></main>\n'
        '<noscript><div class="card empty">個股頁需要啟用 JavaScript。</div></noscript>\n'
        f'<footer><a href="index.html">最新一期</a> · <a href="archive/index.html">歷史報告</a><br>{e(DISCLAIMER)}</footer>\n'
        f"<script>\n{STOCK_JS}</script>"
    )
    return _page(f"個股查詢｜{SITE_TITLE}", body)


# All data is written with textContent and URLs are checked to be http(s): never build HTML from data.
STOCK_JS = r"""
(function () {
"use strict";
var IMPACT = {bullish: "利多", bearish: "利空", neutral: "中性"};
var DIR = {up: "看漲", down: "看跌"};
var HZ = {"1d": "1 日", "1w": "1 週"};
var STATUS = {pending: "待驗證", correct: "對", wrong: "錯", unclear: "不明"};
var SITE = document.title.split("｜").pop();
var main = document.getElementById("main");
var input = document.getElementById("q");
var form = input.form;
var sug = document.getElementById("sug");
var mindex = {}, market = null, byCode = {}, index = [];

function el(tag, cls, text) {
  var x = document.createElement(tag);
  if (cls) x.className = cls;
  if (text !== undefined && text !== null) x.textContent = String(text);
  return x;
}
function add(parent) {
  for (var i = 1; i < arguments.length; i++) if (arguments[i]) parent.appendChild(arguments[i]);
  return parent;
}
function safe(url) { return /^https?:\/\//i.test(url || "") ? url : null; }
function extLink(url, text) {
  var a = el("a", null, text);
  var u = safe(url);
  if (u) { a.href = u; a.target = "_blank"; a.rel = "noopener"; }
  return a;
}
function stockHref(code) { return "stock.html?code=" + encodeURIComponent(code); }
function getJSON(url) {
  return fetch(url, {cache: "no-cache"}).then(function (r) {
    if (!r.ok) throw new Error(url + " " + r.status);
    return r.json();
  });
}
function fmt(n, digits) {
  return Number(n).toLocaleString("en-US", {minimumFractionDigits: digits, maximumFractionDigits: digits});
}
function mmdd(iso) { return iso ? iso.slice(5, 7) + "/" + iso.slice(8, 10) : "不明"; }
function hot(code) { return mindex[code] ? mindex[code][2] : 0; }
function section(title, children) {
  var s = el("section");
  add(s, el("h2", null, title));
  children.forEach(function (c) { add(s, c); });
  return s;
}

function buildIndex() {
  ((market && market.stocks) || []).forEach(function (s) { byCode[s.c] = s; });
  Object.keys(mindex).forEach(function (c) {
    if (!byCode[c]) byCode[c] = {c: c, n: mindex[c][0], m: mindex[c][1], i: ""};
  });
  index = Object.keys(byCode).map(function (c) { return byCode[c]; });
}
function isExact(s, q) {
  var Q = q.toUpperCase();
  return s.c.toUpperCase() === Q || (s.n || "").toUpperCase() === Q;
}
function search(q) {
  q = q.trim();
  if (!q) return [];
  var Q = q.toUpperCase();
  var hits = index.filter(function (s) {
    return s.c.toUpperCase().indexOf(Q) === 0 || (s.n || "").toUpperCase().indexOf(Q) >= 0;
  });
  hits.sort(function (a, b) {
    var ea = isExact(a, q) ? 0 : 1, eb = isExact(b, q) ? 0 : 1;
    if (ea !== eb) return ea - eb;
    var ha = hot(a.c) ? 0 : 1, hb = hot(b.c) ? 0 : 1;
    if (ha !== hb) return ha - hb;
    return a.c < b.c ? -1 : a.c > b.c ? 1 : 0;
  });
  return hits;
}
function hitList(cls, hits) {
  var ul = el("ul", cls);
  hits.forEach(function (s) {
    var a = el("a");
    a.href = stockHref(s.c);
    add(a, el("b", null, s.c), el("span", null, s.n || ""), el("small", null, [s.m, s.i].filter(Boolean).join(" · ")));
    if (hot(s.c)) add(a, el("span", "hot", "報告提及 " + hot(s.c)));
    add(ul, add(el("li"), a));
  });
  return ul;
}
function showSuggestions() {
  var hits = search(input.value).slice(0, 8);
  sug.replaceChildren();
  if (!hits.length) { sug.hidden = true; return; }
  hitList(null, hits).childNodes.forEach(function (li) { sug.appendChild(li.cloneNode(true)); });
  sug.hidden = false;
}

function render(nodes, title) {
  main.replaceChildren();
  nodes.forEach(function (n) { add(main, n); });
  document.title = (title ? title + "｜" : "") + "個股查詢｜" + SITE;
}
function renderHome() {
  var codes = Object.keys(mindex).sort(function (a, b) { return hot(b) - hot(a) || (a < b ? -1 : 1); });
  var nodes = [el("div", "card empty", "輸入代號或名稱，例如 2330、台積、NVDA")];
  if (codes.length) nodes.push(section("近期報告提到的個股", [hitList("hits", codes.slice(0, 30).map(function (c) { return byCode[c]; }))]));
  render(nodes, "");
}
function renderResults(q, hits) {
  if (!hits.length) {
    render([el("div", "card empty", "找不到「" + q + "」，請換個代號或名稱試試。")], q);
    return;
  }
  var more = hits.length > 20 ? "（顯示前 20 筆，共 " + hits.length + " 筆）" : "（" + hits.length + " 筆）";
  render([section("搜尋「" + q + "」" + more, [hitList("hits", hits.slice(0, 20))])], q);
}
function quoteCard(s) {
  var card = el("div", "card quote");
  if (s.m === "美股") {
    add(card, el("div", "meta", "美股不提供行情，請見下方外部連結。"));
    return card;
  }
  if (!market || s.p === undefined) {
    add(card, el("div", "meta", "行情資料暫時無法取得。"));
    return card;
  }
  var date = "資料日 " + mmdd(market.dates && market.dates[s.m]);
  if (s.p === null) {
    add(card, el("span", "px flat", "—"), el("div", "meta", "當日無成交 · " + date));
    return card;
  }
  var cls = !s.ch ? "flat" : s.ch > 0 ? "up" : "down";
  var row = el("div");
  add(row, el("span", "px " + cls, fmt(s.p, 2)));
  if (s.ch !== null) {
    var arrow = s.ch > 0 ? "▲" : s.ch < 0 ? "▼" : "";
    var pct = s.pct === null ? "" : " (" + (s.pct > 0 ? "+" : "") + fmt(s.pct, 2) + "%)";
    add(row, el("span", "chg " + cls, arrow + fmt(Math.abs(s.ch), 2) + pct));
  }
  add(card, row, el("div", "meta", "成交 " + fmt(s.v || 0, 0) + " 張 · " + date));
  return card;
}
function newsCard(n) {
  var c = el("article", "card news");
  var row = el("div", "row1");
  add(row, el("span", "badge " + (IMPACT[n.impact] ? n.impact : "neutral"), IMPACT[n.impact] || "中性"),
      el("span", null, n.ts), el("span", "stars", "★".repeat(n.imp) + "☆".repeat(Math.max(0, 5 - n.imp))));
  var why = el("p", "why");
  add(why, el("b", null, "為什麼重要："), document.createTextNode(n.why));
  var src = el("div", "src", "來源：");
  add(src, extLink(n.url, n.src + " ↗"));
  var from = el("div", "from", "出自 ");
  var a = el("a", null, n.ed);
  a.href = "archive/" + encodeURIComponent(n.rid) + ".html";
  add(from, a);
  return add(c, row, el("h3", null, n.title), why, src, from);
}
function noteCard(x) {
  var c = el("div", "card");
  var a = el("a", null, x.ed);
  a.href = "archive/" + encodeURIComponent(x.rid) + ".html";
  return add(c, add(el("div", "from"), a), el("div", null, x.note));
}
function predCard(p) {
  var c = el("div", "card");
  var head = el("div");
  add(head, el("span", "res " + (STATUS[p.status] ? p.status : "unclear"), STATUS[p.status] || "不明"),
      el("b", null, (DIR[p.dir] || "") + " · " + (HZ[p.hz] || "")), el("span", "from", "　" + p.rid));
  add(c, head, el("div", null, p.reason));
  if (p.note) add(c, el("div", "from", "驗證：" + p.note));
  return c;
}
function linksCard(s) {
  var c = encodeURIComponent(s.c);
  var list = s.m === "美股"
    ? [["Yahoo Finance", "https://finance.yahoo.com/quote/" + c], ["鉅亨網", "https://www.cnyes.com/usstock/" + c]]
    : [["Yahoo股市", "https://tw.stock.yahoo.com/quote/" + c], ["鉅亨網", "https://www.cnyes.com/twstock/" + c],
       ["Goodinfo", "https://goodinfo.tw/tw/StockDetail.asp?STOCK_ID=" + c]];
  var box = el("div", "links");
  list.forEach(function (x) { add(box, extLink(x[1], x[0] + " ↗")); });
  return box;
}
function renderStock(code) {
  var s = byCode[code];
  if (!s) {
    var hits = search(code);
    var nodes = [el("div", "card empty", "找不到代號「" + code + "」。")];
    if (hits.length) nodes.push(section("你是不是要找", [hitList("hits", hits.slice(0, 10))]));
    render(nodes, code);
    return;
  }
  input.value = "";
  if (!hot(code)) return showStock(s, null, false);
  getJSON("data/m/" + encodeURIComponent(code) + ".json").then(
    function (m) { showStock(s, m, false); },
    function () { showStock(s, null, true); });
}
function showStock(s, m, failed) {
  var head = el("header", "top");
  var meta = [s.m, s.i, s.d ? "上市日 " + s.d : ""].filter(Boolean).join(" · ");
  add(head, el("h1", null, s.c + " " + (s.n || "")), el("div", "meta", meta));
  var nodes = [head, quoteCard(s)];
  if (failed) {
    nodes.push(el("div", "card empty", "報告紀錄暫時無法載入，請稍後重新整理。"));
  } else if (!m) {
    nodes.push(el("div", "card empty", "近期報告尚未提及"));
  } else {
    if (m.news.length) nodes.push(section("相關新聞（" + m.news.length + "）", m.news.map(newsCard)));
    if (m.notes.length) nodes.push(section("分析紀錄", m.notes.map(noteCard)));
    if (m.preds.length) nodes.push(section("預判紀錄", m.preds.map(predCard)));
  }
  nodes.push(section("外部連結", [linksCard(s)]));
  render(nodes, s.c + " " + (s.n || ""));
}

function route() {
  var params = new URLSearchParams(location.search);
  var code = (params.get("code") || "").trim().toUpperCase();
  var q = (params.get("q") || "").trim();
  if (code) return renderStock(code);
  if (!q) return renderHome();
  var hits = search(q);
  if (hits.length && (isExact(hits[0], q) || hits.length === 1)) {
    history.replaceState(null, "", stockHref(hits[0].c));
    return renderStock(hits[0].c);
  }
  input.value = q;
  renderResults(q, hits);
}

form.addEventListener("submit", function (ev) {
  var q = input.value.trim();
  ev.preventDefault();
  if (!q) return;
  var hits = search(q);
  location.href = hits.length && (isExact(hits[0], q) || hits.length === 1)
    ? stockHref(hits[0].c) : "stock.html?q=" + encodeURIComponent(q);
});
input.addEventListener("input", showSuggestions);
input.addEventListener("focus", showSuggestions);
document.addEventListener("click", function (ev) {
  if (!form.contains(ev.target) && !sug.contains(ev.target)) sug.hidden = true;
});

Promise.all([
  getJSON("data/mentions-index.json").catch(function () { return {}; }),
  getJSON("data/market.json").catch(function () { return null; })
]).then(function (res) {
  mindex = res[0] || {};
  market = res[1];
  buildIndex();
  route();
});
})();
"""
