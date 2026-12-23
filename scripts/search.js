/* Shared stock search: inlined into every page that has the search box. BASE is the path to the site root. */
var Search = (function () {
"use strict";
var NOISE = /(新聞|股價|股票|個股|行情|走勢|報價)$/;
/* Large US names people look up, so they are found before any report mentions them. */
var US = {AAPL: "蘋果 Apple", MSFT: "微軟 Microsoft", GOOGL: "谷歌 Alphabet Google", AMZN: "亞馬遜 Amazon", META: "Meta 臉書 Facebook",
  NVDA: "輝達 NVIDIA 英偉達", TSLA: "特斯拉 Tesla", AVGO: "博通 Broadcom", AMD: "超微 AMD", MU: "美光 Micron", INTC: "英特爾 Intel",
  QCOM: "高通 Qualcomm", ORCL: "甲骨文 Oracle", TSM: "台積電ADR", ASML: "艾司摩爾 ASML", ARM: "安謀 Arm", SMCI: "美超微 Supermicro",
  DELL: "戴爾 Dell", IBM: "IBM", CSCO: "思科 Cisco", ADBE: "奧多比 Adobe", CRM: "賽富時 Salesforce", NFLX: "網飛 Netflix", PLTR: "Palantir",
  JPM: "摩根大通 JPMorgan", BAC: "美國銀行 Bank of America", GS: "高盛 Goldman Sachs", MS: "摩根士丹利 Morgan Stanley", V: "Visa", MA: "萬事達卡 Mastercard",
  LLY: "禮來 Eli Lilly", JNJ: "嬌生 Johnson", UNH: "聯合健康 UnitedHealth", PFE: "輝瑞 Pfizer", MRK: "默克 Merck", NVO: "諾和諾德 Novo Nordisk",
  XOM: "埃克森美孚 Exxon", CVX: "雪佛龍 Chevron", WMT: "沃爾瑪 Walmart", COST: "好市多 Costco", KO: "可口可樂 Coca-Cola", PEP: "百事 Pepsi",
  MCD: "麥當勞 McDonald's", SBUX: "星巴克 Starbucks", NKE: "耐吉 Nike", DIS: "迪士尼 Disney", BA: "波音 Boeing", CAT: "開拓重工 Caterpillar",
  GE: "奇異 GE", F: "福特 Ford", GM: "通用汽車 GM", UBER: "優步 Uber"};
var ALIAS = {"2330": "tsmc 護國神山 台積", "2317": "foxconn hon hai", "2454": "mediatek 發哥", "2303": "umc", "2308": "delta",
  "3711": "ase 日月光", "2382": "quanta", "3231": "wistron", "2357": "asus", "2353": "acer", "2603": "evergreen", "2412": "chunghwa 中華電信",
  "2618": "eva air", "2610": "china airlines 中華航空", "0050": "台灣五十", "2498": "htc", "2881": "fubon 富邦金控", "2882": "cathay 國泰金控", "2891": "ctbc 中信金控"};
var state = {market: null, mindex: {}, byCode: {}, index: []};
var loading = null;

function norm(s) { return String(s || "").normalize("NFKC").toUpperCase().replace(/臺/g, "台").trim(); }
function hot(code) { return state.mindex[code] ? state.mindex[code][2] : 0; }
function getJSON(path) {
  return fetch(BASE + path, {cache: "no-cache"}).then(function (r) {
    if (!r.ok) throw new Error(path + " " + r.status);
    return r.json();
  });
}
function build(mindex, market) {
  state.mindex = mindex || {};
  state.market = market;
  var by = state.byCode = {};
  ((market && market.stocks) || []).forEach(function (s) { by[s.c] = s; });
  Object.keys(state.mindex).forEach(function (c) {
    if (!by[c]) by[c] = {c: c, n: state.mindex[c][0], m: state.mindex[c][1], i: ""};
  });
  Object.keys(US).forEach(function (c) {
    if (!by[c]) by[c] = {c: c, n: US[c].split(" ")[0], m: "美股", i: ""};
  });
  state.index = Object.keys(by).map(function (c) {
    var s = by[c];
    return {s: s, code: norm(s.c), name: norm(s.n), more: norm([ALIAS[c], s.m === "美股" ? US[c] : ""].join(" ")),
            ind: norm(s.i), val: (s.p || 0) * (s.v || 0)};
  });
}
function load() {
  if (!loading) loading = Promise.all([
    getJSON("data/mentions-index.json").catch(function () { return {}; }),
    getJSON("data/market.json").catch(function () { return null; })
  ]).then(function (r) { build(r[0], r[1]); return state; });
  return loading;
}
function clean(q) {
  return norm(q).split(/[\s,，、]+/).map(function (t) { return t.replace(NOISE, "") || t; })
    .filter(function (t, i, all) { return t && !(all.length > 1 && NOISE.test(t)); });
}
/* 0 exact code or name, 1 exact alias, 2 partial, 3 industry, -1 no match */
function rank(x, t) {
  if (x.code === t || x.name === t) return 0;
  if ((" " + x.more + " ").indexOf(" " + t + " ") >= 0) return 1;
  if (x.code.indexOf(t) === 0 || x.name.indexOf(t) >= 0 || x.more.indexOf(t) >= 0) return 2;
  return x.ind.indexOf(t) >= 0 ? 3 : -1;
}
/* → [{s, r}] best first. Every word must match; an industry word alone lists that industry. */
function find(q) {
  var words = clean(q);
  if (!words.length) return [];
  var hits = [], whole = words.join("");  // "台 積" should still find 台積電
  state.index.forEach(function (x) {
    var ranks = words.map(function (t) { return rank(x, t); });
    var r = ranks.indexOf(-1) < 0 ? Math.min.apply(null, ranks) : -1, w = rank(x, whole);
    if (w >= 0) r = r < 0 ? w : Math.min(r, w);
    if (r >= 0) hits.push({s: x.s, r: r, val: x.val});
  });
  hits.sort(function (a, b) {
    return Math.min(a.r, 2) - Math.min(b.r, 2) || (hot(b.s.c) ? 1 : 0) - (hot(a.s.c) ? 1 : 0) || b.val - a.val || (a.s.c < b.s.c ? -1 : 1);
  });
  return hits.map(function (h) { return {s: h.s, r: h.r}; });
}
/* The one stock a query clearly means, or null */
function sure(hits) { return hits.length && (hits.length === 1 || (hits[0].r < 2 && hits[0].r < hits[1].r)) ? hits[0].s : null; }
function href(code) { return BASE + "stock.html?code=" + encodeURIComponent(code); }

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
function clear(x) { while (x.firstChild) x.removeChild(x.firstChild); }
function pctEl(p) {
  if (p === null || p === undefined) return null;
  return el("span", "pc " + (p > 0 ? "up" : p < 0 ? "down" : "flat"), (p > 0 ? "+" : "") + Number(p).toFixed(2) + "%");
}
function row(s) {
  var a = el("a");
  a.href = href(s.c);
  add(a, el("b", null, s.c), el("span", "nm", s.n || ""), el("small", null, s.i || s.m), pctEl(s.pct));
  return add(el("li"), a);
}
function attach(form) {
  var input = form.querySelector("input"), sug = form.nextElementSibling;
  function show() {
    load().then(function () {
      var hits = find(input.value).slice(0, 8);
      clear(sug);
      hits.forEach(function (h) { add(sug, row(h.s)); });
      if (!hits.length && input.value.trim()) add(sug, el("li", "none", "找不到「" + input.value.trim() + "」"));
      sug.hidden = !input.value.trim();
    });
  }
  input.addEventListener("input", show);
  input.addEventListener("focus", function () { load(); if (input.value.trim()) show(); });
  form.addEventListener("submit", function (ev) {
    ev.preventDefault();
    var q = input.value.trim();
    if (!q) { input.focus(); return; }
    load().then(function () {
      var s = sure(find(q));
      location.href = s ? href(s.c) : BASE + "stock.html?q=" + encodeURIComponent(q);
    });
  });
  form.parentNode.addEventListener("keydown", function (ev) {
    if (ev.key === "Escape") { sug.hidden = true; return; }
    if (sug.hidden || (ev.key !== "ArrowDown" && ev.key !== "ArrowUp")) return;
    var links = Array.prototype.slice.call(sug.querySelectorAll("a"));
    var at = links.indexOf(document.activeElement) + (ev.key === "ArrowDown" ? 1 : -1);
    if (document.activeElement !== input && links.indexOf(document.activeElement) < 0) return;
    ev.preventDefault();
    (links[at] || input).focus();
  });
  document.addEventListener("click", function (ev) {
    if (!form.contains(ev.target) && !sug.contains(ev.target)) sug.hidden = true;
  });
}
return {state: state, load: load, find: find, sure: sure, hot: hot, href: href, el: el, add: add, clear: clear, row: row,
        pctEl: pctEl, getJSON: getJSON, attach: attach};
})();
Search.attach(document.querySelector("form.search"));
