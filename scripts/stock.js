/* Stock page. Data is written with textContent only and links must be http(s): never build HTML from data. */
(function () {
"use strict";
var S = Search, el = S.el, add = S.add;
var IMPACT = {bullish: "利多", bearish: "利空", neutral: "中性"};
var DIR = {up: "看漲", down: "看跌"};
var HZ = {"1d": "1 日", "1w": "1 週"};
var STATUS = {pending: "待驗證", correct: "對", wrong: "錯", unclear: "不明"};
var SITE = document.title.split("｜").pop();
var main = document.getElementById("main");
var input = document.getElementById("q");

function extLink(url, text) {
  var a = el("a", null, text);
  if (/^https?:\/\//i.test(url || "")) { a.href = url; a.target = "_blank"; a.rel = "noopener"; }
  return a;
}
function fmt(n, digits) {
  return Number(n).toLocaleString("en-US", {minimumFractionDigits: digits, maximumFractionDigits: digits});
}
function mmdd(iso) { return iso ? iso.slice(5, 7) + "/" + iso.slice(8, 10) : "不明"; }
function reportLink(x) {
  var a = el("a", null, x.ed);
  a.href = "archive/" + encodeURIComponent(x.rid) + ".html";
  return a;
}
function section(title, children) {
  var s = add(el("section"), el("h2", null, title));
  children.forEach(function (c) { add(s, c); });
  return s;
}
/* Shows `first` items and a button that reveals `step` more each time. */
function paged(tag, cls, items, make, first, step, unit) {
  var list = el(tag, cls), shown = 0, btn = el("button", "more");
  btn.type = "button";
  function more(n) {
    items.slice(shown, shown + n).forEach(function (x, i) { add(list, make(x, shown + i)); });
    shown = Math.min(shown + n, items.length);
    btn.hidden = shown >= items.length;
    btn.textContent = "再看 " + Math.min(step, items.length - shown) + " " + unit + "（還有 " + (items.length - shown) + " " + unit + "）";
  }
  btn.addEventListener("click", function () { more(step); });
  more(first);
  return add(el("div"), list, btn);
}
function hitList(stocks) { return paged("ul", "hits", stocks, S.row, 20, 40, "檔"); }
function render(nodes, title) {
  S.clear(main);
  nodes.forEach(function (n) { add(main, n); });
  document.title = (title ? title + "｜" : "") + "個股查詢｜" + SITE;
}

function renderHome() {
  var by = S.state.byCode;
  var codes = Object.keys(S.state.mindex).sort(function (a, b) { return S.hot(b) - S.hot(a) || (a < b ? -1 : 1); });
  var inds = {};
  S.state.index.forEach(function (x) { if (x.s.i && x.s.i !== "ETF") inds[x.s.i] = (inds[x.s.i] || 0) + x.val; });
  var chips = el("div", "links");
  Object.keys(inds).sort(function (a, b) { return inds[b] - inds[a]; }).forEach(function (i) {
    var a = el("a", null, i);
    a.href = "stock.html?q=" + encodeURIComponent(i);
    add(chips, a);
  });
  render([
    el("div", "hint", "可以輸入代號、中英文名稱或產業，例如 2330、鴻海、nvidia、航運。"),
    codes.length ? section("近期報告常提到", [hitList(codes.slice(0, 10).map(function (c) { return by[c]; }))]) : null,
    chips.firstChild ? section("依產業瀏覽", [chips]) : null
  ].filter(Boolean), "");
}
function renderResults(q, hits) {
  if (!hits.length) {
    render([el("div", "card empty", "找不到「" + q + "」。可以試試代號、公司簡稱或產業，例如 2330、鴻海、航運。")], q);
    return;
  }
  render([section("「" + q + "」共 " + hits.length + " 檔", [hitList(hits.map(function (h) { return h.s; }))])], q);
}

function quoteCard(s, insti) {
  var card = el("div", "card quote"), market = S.state.market;
  if (s.m === "美股") return add(card, el("div", "meta", "這裡沒有美股行情，最新股價請點下方連結。"));
  if (!market || s.p === undefined) {
    return add(card, el("div", "meta", market ? "這檔不在上市櫃行情資料中。" : "行情暫時無法取得，請稍後重新整理。"));
  }
  var day = market.dates && market.dates[s.m];
  var date = mmdd(day) + " 收盤" + (day && LATEST_CLOSE && day < LATEST_CLOSE ? "（" + mmdd(LATEST_CLOSE) + " 尚未更新）" : "");
  if (s.p === null) return add(card, el("span", "px flat", "—"), el("div", "meta", "當日無成交 · " + date));
  var cls = !s.ch ? "flat" : s.ch > 0 ? "up" : "down";
  var row = add(el("div"), el("span", "px " + cls, fmt(s.p, 2)));
  if (s.ch !== null) {
    var pct = s.pct === null ? "" : " (" + (s.pct > 0 ? "+" : "") + fmt(s.pct, 2) + "%)";
    add(row, el("span", "chg " + cls, (s.ch > 0 ? "▲" : s.ch < 0 ? "▼" : "") + fmt(Math.abs(s.ch), 2) + pct));
  }
  add(card, row, el("div", "meta", date + " · 成交 " + fmt(s.v || 0, 0) + " 張"));
  var net = insti && insti.s && insti.s[s.c];
  if (net) {
    var line = el("div", "insti", mmdd(insti.dates[s.m]) + " 法人買賣超（張）");
    ["外資", "投信", "自營"].forEach(function (n, i) {
      add(line, add(el("span", null, n + " "), el("b", net[i] > 0 ? "up" : net[i] < 0 ? "down" : "flat", (net[i] > 0 ? "+" : "") + fmt(net[i], 0))));
    });
    add(card, line);
  }
  return card;
}
function linksRow(s) {
  var c = encodeURIComponent(s.c);
  var list = s.m === "美股"
    ? [["Yahoo Finance", "https://finance.yahoo.com/quote/" + c], ["鉅亨網", "https://www.cnyes.com/usstock/" + c]]
    : [["Yahoo股市", "https://tw.stock.yahoo.com/quote/" + c], ["鉅亨網", "https://www.cnyes.com/twstock/" + c],
       ["Goodinfo", "https://goodinfo.tw/tw/StockDetail.asp?STOCK_ID=" + c]];
  var box = el("div", "links");
  list.forEach(function (x) { add(box, extLink(x[1], x[0] + " ↗")); });
  return box;
}
function newsCard(n, i) {
  var d = el("details", "card news");
  d.open = i === 0;
  var top = add(el("div", "row1"), el("span", "badge " + (IMPACT[n.impact] ? n.impact : "neutral"), IMPACT[n.impact] || "中性"), el("span", null, n.ts));
  var why = add(el("p", "why"), document.createTextNode(n.why));
  var src = add(el("div", "src", "來源："), extLink(n.url, n.src + " ↗"), el("span", "from", "　出自 "), reportLink(n));
  return add(d, add(el("summary"), top, el("h3", null, n.title)), why, src);
}
function noteCard(x) { return add(el("div", "card"), add(el("div", "from"), reportLink(x)), el("div", null, x.note)); }
function predCard(p) {
  var head = add(el("div"), el("span", "res " + (STATUS[p.status] ? p.status : "unclear"), STATUS[p.status] || "不明"),
      el("b", null, (DIR[p.dir] || "") + " · " + (HZ[p.hz] || "")), el("span", "from", "　" + p.rid.slice(5, 10).replace("-", "/")));
  return add(el("div", "card"), head, el("div", null, p.reason), p.note ? el("div", "from", "結果：" + p.note) : null);
}
function predSummary(preds) {
  var ok = 0, bad = 0, wait = 0;
  preds.forEach(function (p) { if (p.status === "correct") ok++; else if (p.status === "wrong") bad++; else if (p.status === "pending") wait++; });
  return el("div", "hint", "看對 " + ok + " 次、看錯 " + bad + " 次" + (wait ? "，" + wait + " 則等待驗證" : ""));
}
function peers(s) {
  if (!s.i || s.i === "ETF") return null;
  var list = S.state.index.filter(function (x) { return x.s.i === s.i && x.s.c !== s.c && x.s.p; })
    .sort(function (a, b) { return b.val - a.val; }).slice(0, 6).map(function (x) { return x.s; });
  if (!list.length) return null;
  var all = el("a", "more", "看全部" + s.i);
  all.href = "stock.html?q=" + encodeURIComponent(s.i);
  return section("同產業成交熱門", [hitList(list), all]);
}
function renderStock(code) {
  var s = S.state.byCode[code];
  if (!s) return renderResults(code, S.find(code));
  input.value = "";
  Promise.all([
    S.hot(code) ? S.getJSON("data/m/" + encodeURIComponent(code) + ".json").catch(function () { return "failed"; }) : null,
    s.m === "美股" ? null : S.getJSON("data/insti.json").catch(function () { return null; })
  ]).then(function (r) { showStock(s, r[0], r[1]); });
}
function showStock(s, m, insti) {
  var name = s.c + " " + (s.n || "");
  var meta = [s.m, s.i, s.d ? "上市日 " + s.d : ""].filter(Boolean).join(" · ");
  var nodes = [add(el("header", "top"), el("h1", null, name), el("div", "meta", meta)), quoteCard(s, insti), linksRow(s)];
  if (m === "failed") nodes.push(el("div", "card empty", "報告紀錄暫時無法載入，請稍後重新整理。"));
  else if (!m) nodes.push(el("div", "card empty", "近期報告還沒提到這檔。最新消息可點上方連結查看。"));
  else {
    if (m.news.length) nodes.push(section("相關新聞（" + m.news.length + "）", [paged("div", null, m.news, newsCard, 5, 10, "則")]));
    if (m.notes.length) nodes.push(section("分析紀錄", [paged("div", null, m.notes, noteCard, 2, 5, "則")]));
    if (m.preds.length) nodes.push(section("預判紀錄", [predSummary(m.preds), paged("div", null, m.preds, predCard, 2, 5, "則")]));
  }
  nodes.push(peers(s));
  render(nodes.filter(Boolean), name);
}

S.load().then(function () {
  var params = new URLSearchParams(location.search);
  var code = (params.get("code") || "").trim().toUpperCase(), q = (params.get("q") || "").trim();
  if (code) return renderStock(code);
  if (!q) return renderHome();
  var hits = S.find(q), s = S.sure(hits);
  if (s) {
    history.replaceState(null, "", S.href(s.c));
    return renderStock(s.c);
  }
  input.value = q;
  renderResults(q, hits);
}).catch(function () {
  render([el("div", "card empty", "頁面載入失敗，請重新整理。")], "");
});
})();
