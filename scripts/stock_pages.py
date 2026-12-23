"""Build the stock search page: one static docs/stock.html plus the report data it reads.

stock.html renders a stock in the browser from data/market.json (written by fetch_market.py),
data/mentions-index.json (searchable codes) and data/m/<code>.json (everything our reports said
about that code, loaded only when the stock is opened)."""
import json
import re
import shutil
from pathlib import Path

from build_site import DISCLAIMER, EDITION_LABEL, SITE_TITLE, _page, _tpe, e, search_form, search_script

STOCK_JS = (Path(__file__).resolve().parent / "stock.js").read_text(encoding="utf-8")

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


def build_stock_data(reports: list, predictions: list, market, out_dir: Path, latest_close: str = "") -> None:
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
    (out_dir / "stock.html").write_text(render_stock_page(latest_close), encoding="utf-8")


def render_stock_page(latest_close: str = "") -> str:
    """latest_close: newest trading day any of our data knows, so an older quote can be marked as stale."""
    body = (
        f'<header class="top"><div class="brand"><a href="index.html">{e(SITE_TITLE)}</a> · 個股查詢</div></header>\n'
        f'{search_form("stock.html")}\n'
        '<main id="main"><div class="card empty">載入中…</div></main>\n'
        '<noscript><div class="card empty">個股頁需要啟用 JavaScript。</div></noscript>\n'
        f'<footer><a href="index.html">最新一期</a> · <a href="archive/index.html">歷史報告</a><br>{e(DISCLAIMER)}</footer>\n'
        f'{search_script("")}\n<script>var LATEST_CLOSE = {json.dumps(latest_close)};\n{STOCK_JS}</script>'
    )
    return _page(f"個股查詢｜{SITE_TITLE}", body)
