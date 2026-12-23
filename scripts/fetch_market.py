"""Download the TWSE/TPEx stock directory and latest closing quotes into docs/data/market.json.

Usage: python scripts/fetch_market.py
On failure the previous market.json is kept and the script exits 1 with 行情未更新.
"""
import http.client
import json
import re
import sys
import time
import urllib.request
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT_PATH = ROOT / "docs" / "data" / "market.json"
TAIPEI = timezone(timedelta(hours=8))

ISIN_URL = "https://isin.twse.com.tw/isin/C_public.jsp?strMode={mode}"
TWSE_URL = "https://www.twse.com.tw/rwd/zh/afterTrading/MI_INDEX?date={ymd}&type=ALLBUT0999&response=json"
TPEX_URL = "https://www.tpex.org.tw/openapi/v1/tpex_mainboard_daily_close_quotes"

WALK_BACK_PAUSE = 3  # seconds between MI_INDEX requests
_sleep = time.sleep  # replaced in tests

KEEP_SECTIONS = ("股票", "創新板", "ETF", "臺灣存託憑證")  # the TDR heading ends in "(TDR)"
MIN_DIRECTORY = 500  # per market; a shorter list is a cut-off download
DIRECTORY_DAYS = 7  # the list hardly changes, so the 10 MB download runs once a week
CODE_RE = re.compile(r"^([1-9]\d{3}|00\d{2,4}[A-Z]?)$")
TAG_RE = re.compile(r"<[^>]+>")
ROW_RE = re.compile(r"<tr>(.*?)</tr>", re.S)
CELL_RE = re.compile(r"<td[^>]*>(.*?)</td>", re.S)


def _text(s: str) -> str:
    return TAG_RE.sub("", s).replace("\xa0", " ").strip()


def _num(s):
    if s is None:
        return None
    s = str(s).replace(",", "").strip()
    try:
        return float(s)
    except ValueError:
        return None


def _lots(shares) -> int:
    n = _num(shares)
    return int(round(n / 1000)) if n is not None else 0


def parse_isin(html: str, market: str) -> list:
    """Rows of the ISIN code list in kept sections → [{c, n, m, i, d}]."""
    out, section = [], None
    for row in ROW_RE.findall(html):
        cells = [_text(c) for c in CELL_RE.findall(row)]
        if "colspan" in row and len(cells) == 1:
            section = cells[0]
            continue
        if section is None or not section.startswith(KEEP_SECTIONS) or len(cells) < 5:
            continue
        code, _, name = cells[0].partition("　")
        code, name = code.strip(), name.strip()
        if not CODE_RE.match(code):
            continue
        industry = cells[4] or ("ETF" if section == "ETF" else "存託憑證" if section.startswith("臺灣存託憑證") else "")
        out.append({"c": code, "n": name, "m": market, "i": industry, "d": cells[2]})
    return out


def parse_twse_quotes(data: dict):
    """MI_INDEX JSON → (ISO date or None, {code: {n, p, ch, v}})."""
    table = None
    for t in data.get("tables") or []:
        fields = t.get("fields") or []
        if "證券代號" in fields and "收盤價" in fields:
            table = t
            break
    if table is None or not table.get("data"):
        return None, {}
    f = {name: i for i, name in enumerate(table["fields"])}
    quotes = {}
    for row in table["data"]:
        code = row[f["證券代號"]].strip()
        if not CODE_RE.match(code):
            continue
        close = _num(row[f["收盤價"]])
        diff = _num(row[f["漲跌價差"]])
        sign = _text(row[f["漲跌(+/-)"]])
        if close is None or diff is None:
            ch = None
        else:
            ch = -diff if sign == "-" else diff
        quotes[code] = {"n": row[f["證券名稱"]].strip(), "p": close, "ch": ch, "v": _lots(row[f["成交股數"]])}
    raw = str(data.get("date") or "")
    day = f"{raw[:4]}-{raw[4:6]}-{raw[6:8]}" if len(raw) == 8 else None
    return day, quotes


def _roc_to_iso(roc: str):
    roc = (roc or "").strip()
    if len(roc) != 7 or not roc.isdigit():
        return None
    return f"{int(roc[:3]) + 1911:04d}-{roc[3:5]}-{roc[5:7]}"


def parse_tpex_quotes(rows: list):
    """TPEx daily close quotes → (ISO date or None, {code: {n, p, ch, v}})."""
    quotes, day = {}, None
    for r in rows:
        code = str(r.get("SecuritiesCompanyCode", "")).strip()
        if not CODE_RE.match(code):
            continue
        day = day or _roc_to_iso(r.get("Date"))
        close = _num(r.get("Close"))
        ch = _num(r.get("Change"))
        quotes[code] = {"n": str(r.get("CompanyName", "")).strip(), "p": close,
                        "ch": ch if close is not None else None, "v": _lots(r.get("TradingShares"))}
    return day, quotes


def merge(directory: list, quotes_by_market: dict, dates: dict) -> dict:
    stocks = {s["c"]: dict(s) for s in directory}
    for market, quotes in quotes_by_market.items():
        for code, q in quotes.items():
            if code not in stocks:
                stocks[code] = {"c": code, "n": q["n"], "m": market,
                                "i": "ETF" if code.startswith("00") else "", "d": ""}
            stocks[code].update(p=q["p"], ch=q["ch"], v=q["v"])
    for s in stocks.values():
        s.setdefault("p", None)
        s.setdefault("ch", None)
        s.setdefault("v", None)
        p, ch = s["p"], s["ch"]
        s["pct"] = round(ch / (p - ch) * 100, 2) if p is not None and ch is not None and p - ch else None
    return {
        "updated_at": datetime.now(TAIPEI).isoformat(timespec="seconds"),
        "dates": dates,
        "stocks": [stocks[c] for c in sorted(stocks)],
    }


def _get_once(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 market-briefing"})
    with urllib.request.urlopen(req, timeout=40) as resp:
        return resp.read()


def _get(url: str, tries: int = 3) -> bytes:
    """The ISIN list is 10 MB and often arrives cut off, so retry network errors."""
    for left in range(tries - 1, -1, -1):
        try:
            return _get_once(url)
        except (OSError, http.client.HTTPException):
            if not left:
                raise
            _sleep(WALK_BACK_PAUSE)


def _json(raw: bytes, source: str):
    try:
        return json.loads(raw.decode("utf-8-sig"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        raise RuntimeError(f"{source} 回應不是 JSON（可能被限流）：{raw[:80]!r}") from None


def _load_old(path: Path) -> dict:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _directory(mode: int, market: str, old_rows: list, fetched, today: date) -> tuple:
    """(rows, ISO date they were downloaded). A cut-off or failed download falls back to the previous list."""
    known = [{k: s.get(k, "") for k in ("c", "n", "m", "i", "d")} for s in old_rows if s.get("m") == market]
    if fetched and len(known) >= MIN_DIRECTORY and (today - date.fromisoformat(fetched)).days < DIRECTORY_DAYS:
        return known, fetched
    try:
        rows = parse_isin(_get(ISIN_URL.format(mode=mode)).decode("cp950", errors="replace"), market)
        if len(rows) >= MIN_DIRECTORY:
            return rows, today.isoformat()
        problem = f"只有 {len(rows)} 筆"
    except Exception as exc:
        problem = repr(exc)
    print(f"{market}名錄沿用舊資料（{problem}）", file=sys.stderr)
    return known, fetched


def _twse_quotes(today: date):
    asked = 0
    for back in range(10):  # walk back over holidays to the latest trading day
        d = today - timedelta(days=back)
        if d.weekday() >= 5:  # never a trading day: don't spend a request on it
            continue
        if asked:
            _sleep(WALK_BACK_PAUSE)  # TWSE blocks clients that fire requests back to back
        asked += 1
        day, quotes = parse_twse_quotes(_json(_get(TWSE_URL.format(ymd=d.strftime("%Y%m%d"))), "TWSE"))
        if quotes:
            return day, quotes
    return None, {}


def fetch_all(out_path: Path, today: date) -> int:
    """Each market is fetched on its own; one that fails keeps its previous quotes and data date."""
    old = _load_old(out_path)
    old_rows = [s for s in old.get("stocks", []) if isinstance(s, dict) and "c" in s]
    directory, listed_on = [], {}
    for mode, market in ((2, "上市"), (4, "上櫃")):
        rows, listed_on[market] = _directory(mode, market, old_rows, (old.get("directory") or {}).get(market), today)
        directory += rows
    quotes, dates, fresh = {}, {}, 0
    sources = {"上市": lambda: _twse_quotes(today),
               "上櫃": lambda: parse_tpex_quotes(_json(_get(TPEX_URL), "TPEx"))}
    for market, fetch in sources.items():
        try:
            day, rows = fetch()
            if not rows:
                raise RuntimeError("沒有行情資料")
            fresh += 1
        except Exception as exc:  # network, parse or empty reply
            day = (old.get("dates") or {}).get(market)
            rows = {s["c"]: {k: s.get(k) for k in ("n", "p", "ch", "v")} for s in old_rows if s.get("m") == market}
            print(f"{market}行情未更新，沿用 {day}：{exc}", file=sys.stderr)
        quotes[market], dates[market] = rows, day
    if not fresh or not all(quotes.values()):
        print("行情未更新", file=sys.stderr)
        return 1
    data = dict(merge(directory, quotes, dates), directory=listed_on)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    tmp = out_path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    tmp.replace(out_path)
    print(f"行情已更新：{len(data['stocks'])} 檔；上市 {dates['上市']}、上櫃 {dates['上櫃']}")
    return 0


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    sys.exit(fetch_all(OUT_PATH, datetime.now(TAIPEI).date()))
