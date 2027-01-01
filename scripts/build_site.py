"""Render reports/*.json into the static site under docs/.

Usage: python scripts/build_site.py [reports_dir] [out_dir]
"""
import json
import re
import sys
from collections import Counter
from datetime import date, datetime, timedelta, timezone
from html import escape
from pathlib import Path
from urllib.parse import quote

from report_schema import CATEGORIES, validate_report

ROOT = Path(__file__).resolve().parent.parent
CSS = (Path(__file__).resolve().parent / "style.css").read_text(encoding="utf-8")
SEARCH_JS = (Path(__file__).resolve().parent / "search.js").read_text(encoding="utf-8")
TAIPEI = timezone(timedelta(hours=8))
SITE_TITLE = "每日市場簡報"
DISCLAIMER = "本報告由 AI 自動整理，僅供參考，不構成投資建議。"
EDITION_LABEL = {"am": "盤前版", "pm": "盤後版"}
WEEKDAYS = "一二三四五六日"
IMPACT_LABEL = {"bullish": "利多", "bearish": "利空", "neutral": "中性"}
RESULT_LABEL = {"correct": "對", "wrong": "錯", "unclear": "不明"}
DIRECTION_LABEL = {"up": "看漲", "down": "看跌"}
HORIZON_LABEL = {"1d": "1 日", "1w": "1 週"}


def e(value) -> str:
    return escape(str(value), quote=True)


def _tpe(iso: str) -> datetime:
    return datetime.fromisoformat(iso).astimezone(TAIPEI)


def _fmt_news_time(iso: str) -> str:
    return _tpe(iso).strftime("%m/%d %H:%M")


def _page(title: str, body: str) -> str:
    return (
        '<!DOCTYPE html>\n<html lang="zh-Hant">\n<head>\n<meta charset="utf-8">\n'
        '<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">\n'
        '<meta name="robots" content="noindex">\n'
        '<meta name="apple-mobile-web-app-capable" content="yes">\n'
        f'<meta name="apple-mobile-web-app-title" content="{e(SITE_TITLE)}">\n'
        '<meta name="theme-color" content="#1f5fbf">\n'
        f"<title>{e(title)}</title>\n<style>{CSS}</style>\n</head>\n<body>\n"
        f'<div class="wrap">\n{body}\n</div>\n</body>\n</html>\n'
    )


def search_form(action: str, value: str = "") -> str:
    """A GET form that sends field q to the stock page; search_script() adds live suggestions to it."""
    return (f'<div class="searchbox"><form class="search" action="{e(action)}" method="get" role="search">'
            f'<input id="q" name="q" type="search" value="{e(value)}" placeholder="搜尋個股或產業" '
            'autocomplete="off" enterkeyhint="search" aria-label="搜尋個股">'
            '<button type="submit">搜尋</button></form><ul class="sug" hidden></ul></div>')


def search_script(base: str) -> str:
    return f"<script>var BASE = {json.dumps(base)};\n{SEARCH_JS}</script>"


# Tapping a chip shows only that category's cards.
FILTER_JS = """<script>
(function () {
  var bar = document.querySelector(".cats");
  if (!bar) return;
  bar.addEventListener("click", function (ev) {
    var btn = ev.target.closest("button");
    if (!btn) return;
    bar.querySelectorAll("button").forEach(function (b) { b.setAttribute("aria-pressed", String(b === btn)); });
    document.querySelectorAll("article.news").forEach(function (a) {
      a.hidden = !!btn.dataset.cat && a.dataset.cat !== btn.dataset.cat;
    });
  });
})();
</script>"""


def split_headline(report: dict) -> tuple:
    """(main point, the rest) without the edition name, which the page already shows as a badge."""
    text = re.sub(r"^\s*(盤[前後]|[^：:，；]{0,6}版)\s*[：:]\s*", "", report["headline"]).strip() or report["headline"]
    first, _, rest = text.partition("；")
    return first, rest


def _change_class(pct) -> str:
    if not isinstance(pct, (int, float)) or pct == 0:
        return "flat"
    return "up" if pct > 0 else "down"


def _stock_href(base: str, code) -> str:
    return f"{base}stock.html?code={quote(str(code), safe='')}"


def _tickers(tickers, base: str = "") -> str:
    if not tickers:
        return ""
    chips = "".join(
        f'<a class="tk" href="{e(_stock_href(base, t["code"]))}">{e(t["code"])} {e(t["name"])}'
        f'<small>{e(t["market"])}</small></a>' for t in tickers
    )
    return f'<div class="tickers">{chips}</div>'


def _news_section(news, base: str = "") -> str:
    if not news:
        return '<div class="card empty">本期無重大新聞</div>'
    ordered = sorted(news, key=lambda n: (-n["importance"], -_tpe(n["time"]).timestamp()))
    cards = []
    count = Counter(n["category"] for n in news if n.get("category"))
    if len(count) > 1:
        buttons = "".join(f'<button type="button" aria-pressed="false" data-cat="{e(c)}">{e(c)} {count[c]}</button>'
                          for c in CATEGORIES if count[c])
        cards.append(f'<div class="cats"><button type="button" aria-pressed="true" data-cat="">全部 {len(news)}</button>{buttons}</div>')
    for n in ordered:
        stars = "★" * n["importance"] + "☆" * (5 - n["importance"])
        cards.append(
            f'<article class="card news" data-cat="{e(n.get("category", ""))}">'
            f'<div class="row1"><span class="badge {e(n["impact"])}">{IMPACT_LABEL[n["impact"]]}</span>'
            f'<span>{e(_fmt_news_time(n["time"]))}</span>'
            f'<span class="stars" title="重要度 {n["importance"]}/5">{stars}</span>'
            + (f'<span class="cat">{e(n["category"])}</span>' if n.get("category") else "") + "</div>"
            + f'<h3>{e(n["title"])}</h3>'
            + f'<p class="why"><b>為什麼重要：</b>{e(n["why"])}</p>'
            f'{_tickers(n.get("tickers"), base)}'
            f'<div class="src">來源：<a href="{e(n["url"])}" target="_blank" rel="noopener">{e(n["source"])} ↗</a></div>'
            "</article>"
        )
    return "\n".join(cards)


def _market_section(items) -> str:
    cells = []
    for m in items:
        if not re.search(r"\d", m["value"]):  # "未取得" and the like tell the reader nothing
            continue
        name, note = re.match(r"^(.+?)(?:（(.*)）)?$", m["name"], re.S).groups()
        pct = m.get("change_pct")
        chg = ""
        if isinstance(pct, (int, float)):
            sign = "+" if pct > 0 else ""
            chg = f'<div class="chg {_change_class(pct)}">{sign}{pct:.2f}%</div>'
        cells.append(f'<div class="mk"><div class="n">{e(name)}</div>'
                     f'<div class="v">{e(m["value"])}</div>{chg}'
                     + (f'<div class="note">{e(note)}</div>' if note else "") + "</div>")
    return f'<div class="grid">{"".join(cells)}</div>'


def _stocks_section(items, base: str = "") -> str:
    return "\n".join(
        f'<div class="card"><b><a href="{e(_stock_href(base, s["code"]))}">{e(s["code"])} {e(s["name"])}</a></b> <span class="tk">{e(s.get("market", ""))}</span>'
        f'<div>{e(s["note"])}</div></div>' for s in items
    )


def _themes_section(items) -> str:
    return "\n".join(f'<div class="card"><b>{e(t["title"])}</b><div>{e(t["body"])}</div></div>' for t in items)


def hit_rate(predictions: list) -> str:
    """"看對 32 次、看錯 10 次" over every settled prediction, or "" before the first one."""
    count = Counter(p.get("status") for p in predictions)
    ok, bad = count["correct"], count["wrong"]
    if not ok + bad:
        return ""
    return f"到目前為止看對 {ok} 次、看錯 {bad} 次（命中率 {round(ok * 100 / (ok + bad))}%）"


def _outlook_section(outlook, predictions, record: str = "") -> str:
    parts = []
    if outlook:
        parts.append('<div class="card"><ul class="plain">' + "".join(f"<li>{e(x)}</li>" for x in outlook) + "</ul></div>")
    if predictions:
        rows = "".join(
            f'<li><b>{e(p["target"])}</b> {DIRECTION_LABEL.get(p.get("direction"), "")}'
            f'（{HORIZON_LABEL.get(p.get("horizon"), "")}）：{e(p["reason"])}</li>' for p in predictions
        )
        parts.append(f'<div class="card"><b>可驗證預判</b><ul class="plain">{rows}</ul>'
                     + (f'<div class="from">{e(record)}</div>' if record else "") + "</div>")
    return "\n".join(parts)


def _review_section(items) -> str:
    rows = "".join(
        f'<li><span class="res {e(r.get("result", "unclear"))}">{RESULT_LABEL.get(r.get("result"), "不明")}</span>'
        f'<b>{e(r["target"])}</b> {DIRECTION_LABEL.get(r.get("direction"), "")}：{e(r["note"])}</li>' for r in items
    )
    return f'<div class="card"><ul class="plain" style="list-style:none;padding-left:0">{rows}</ul></div>'


def public_events(items) -> list:
    """Calendar entries without the agent's own bookkeeping ("2449（12/17）1w 預判到期")."""
    out = []
    for c in items or []:
        event = "；".join(x.strip() for x in c["event"].split("；") if x.strip() and not re.search(r"預判.{0,6}到期", x))
        if event:
            out.append({"date": c["date"], "event": event})
    return out


def _calendar_section(items) -> str:
    rows = "".join(f"<tr><td>{e(c['date'])}</td><td>{e(c['event'])}</td></tr>" for c in items)
    return f'<div class="card"><table class="cal">{rows}</table></div>'


def _footer(archive_href: str, home_href: str) -> str:
    return (f'<footer><a href="{e(home_href)}">最新一期</a> · <a href="{e(archive_href)}">歷史報告</a>'
            f"<br>{e(DISCLAIMER)}</footer>")


def _pager(base: str, older, newer) -> str:
    def link(r, text):
        if not r:
            return "<span></span>"
        label = f'{r["date"][5:].replace("-", "/")} {EDITION_LABEL.get(r["edition"], "")}'
        return f'<a href="{e(base)}archive/{e(r["id"])}.html">{e(text.format(label))}</a>'
    if not older and not newer:
        return ""
    return f'<nav class="pager" aria-label="其他期">{link(older, "← {}")}{link(newer, "{} →")}</nav>'


def _edition_picker(report: dict, reports: list, base: str) -> str:
    """Top-of-page row: previous/next day around the date, then that day's 盤前版 and 盤後版.

    reports: every report, newest first. The newest one is linked as the home page.
    """
    def href(r):
        return f"{base}index.html" if r is reports[0] else f'{base}archive/{r["id"]}.html'

    def label(day):
        d = date.fromisoformat(day)
        return f"{d:%m/%d}（{WEEKDAYS[d.weekday()]}）"

    days = list(dict.fromkeys(r["date"] for r in reports))  # newest first
    at = days.index(report["date"])

    def step(i, arrow, text):
        if not 0 <= i < len(days):
            return f'<span class="step" aria-hidden="true">{arrow}</span>'
        target = next(r for r in reports if r["date"] == days[i])  # that day's last edition
        return f'<a class="step" href="{e(href(target))}" aria-label="{text} {e(label(days[i]))}">{arrow}</a>'

    tabs = []
    for key, name in EDITION_LABEL.items():
        r = next((r for r in reports if r["date"] == report["date"] and r["edition"] == key), None)
        if r is None:
            # no 盤後版 on Saturdays, so only a weekday's can still be on its way
            due = key == "pm" and at == 0 and date.fromisoformat(report["date"]).weekday() < 5
            tabs.append(f'<span class="ed off">{name}<small>{"尚未發布" if due else "無"}</small></span>')
        elif key == report["edition"]:
            tabs.append(f'<a class="ed" aria-current="page" href="{e(href(r))}">{name}</a>')
        else:
            tabs.append(f'<a class="ed" href="{e(href(r))}">{name}</a>')
    return (f'<nav class="picker" aria-label="選擇日期與版本"><div class="days">{step(at + 1, "‹", "前一天")}'
            f'<a class="day" href="{e(base)}archive/index.html" aria-label="{e(label(report["date"]))}，看所有日期">'
            f'{e(label(report["date"]))}<small>▾</small></a>{step(at - 1, "›", "後一天")}</div>'
            f'<div class="eds">{"".join(tabs)}</div></nav>')


def render_report(report: dict, archive_href: str, home_href: str = "index.html", older=None, newer=None,
                  facts_html: str = "", record: str = "", reports: list = None) -> str:
    """older/newer: neighbouring reports; facts_html: the 盤面總覽 section (home page only);
    reports: every report, newest first, for the date and edition picker."""
    edition = EDITION_LABEL.get(report["edition"], report["edition"])
    updated = _tpe(report["generated_at"]).strftime("%Y/%m/%d %H:%M")
    base = home_href[: -len("index.html")] if home_href.endswith("index.html") else ""
    sections = [("news", "最新重點新聞", _news_section(report.get("news", []), base))]
    if facts_html:
        sections.append(("facts", "台股盤面總覽", facts_html))
    optional = [
        ("market", "市場數字", report.get("market"), _market_section),
        ("stocks", "重點個股", report.get("stocks"), lambda items: _stocks_section(items, base)),
        ("themes", "產業與主題", report.get("themes"), _themes_section),
        ("review", "上期預判檢討", report.get("review"), _review_section),
        ("calendar", "近期行事曆", public_events(report.get("calendar")), _calendar_section),
    ]
    for key, title, items, fn in optional[:3]:
        if items:
            sections.append((key, title, fn(items)))
    if report.get("outlook") or report.get("predictions"):
        sections.append(("outlook", "今日觀察與預判", _outlook_section(report.get("outlook"), report.get("predictions"), record)))
    for key, title, items, fn in optional[3:]:
        if items:
            sections.append((key, title, fn(items)))

    toc = "".join(f'<a href="#{k}">{t}</a>' for k, t, _ in sections)
    main_point, rest = split_headline(report)
    pager = _pager(base, older, newer)
    body = (
        f'<header class="top"><div class="brand">{e(SITE_TITLE)}</div>'
        f'{_edition_picker(report, reports or [report], base)}'
        f'<div class="meta">更新 {e(updated)}</div>'
        f'<h1>{e(main_point)}</h1>' + (f'<p class="lead">{e(rest)}</p>' if rest else "") + "</header>\n"
        + f'{search_form(base + "stock.html")}\n'
        f'<nav class="toc">{toc}</nav>\n'
        + "\n".join(f'<section id="{k}"><h2>{t}</h2>\n{html}\n</section>' for k, t, html in sections)
        + "\n" + pager + _footer(archive_href, home_href) + "\n" + search_script(base) + "\n" + FILTER_JS
    )
    return _page(f"{report['date']} {edition}｜{SITE_TITLE}", body)


def render_archive(reports: list) -> str:
    items = "".join(
        f'<a class="card item" href="{e(r["id"])}.html"><div class="meta">'
        f'<span class="edition">{EDITION_LABEL.get(r["edition"], "")}</span>{e(r["date"])}</div>'
        f'<div class="h">{e(split_headline(r)[0])}</div></a>' for r in reports
    )
    body = (f'<header class="top"><div class="brand">{e(SITE_TITLE)}</div><h1>歷史報告</h1></header>'
            f'{search_form("../stock.html")}'
            f'<div class="list">{items}</div>' + _footer("index.html", "../index.html") + "\n" + search_script("../"))
    return _page(f"歷史報告｜{SITE_TITLE}", body)


def _load_predictions(path: Path) -> list:
    if not path.exists():
        return []
    rows = []
    for line in path.read_text(encoding="utf-8").splitlines():
        try:
            rows.append(json.loads(line))
        except json.JSONDecodeError:
            print(f"warning: {path.name}: skipped a malformed line", file=sys.stderr)
    return [r for r in rows if isinstance(r, dict) and r.get("target")]


def _load_json(path: Path):
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        return None
    return data if isinstance(data, dict) else None


def build_site(reports_dir: Path, out_dir: Path, predictions_path: Path = None) -> list:
    """Validate every report, then write the report pages, archive and stock page data into out_dir.

    predictions_path defaults to <reports_dir>/../knowledge/predictions.jsonl.
    """
    from facts_html import render_facts  # imported here: both modules import this one
    from stock_pages import build_stock_data

    reports_dir, out_dir = Path(reports_dir), Path(out_dir)
    if predictions_path is None:
        predictions_path = reports_dir.parent / "knowledge" / "predictions.jsonl"
    reports, problems, notes = [], [], {}
    for path in sorted(reports_dir.glob("*.json")):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
            problems.append(f"{path.name}: cannot read JSON: {exc}")
            continue
        errors, warnings = validate_report(data)
        if isinstance(data, dict) and data.get("id") is not None and path.name != f"{data['id']}.json":
            errors.append(f"file name must be <id>.json ({data['id']}.json)")
        problems.extend(f"{path.name}: {err}" for err in errors)
        if not errors:
            reports.append(data)
            notes[data["id"]] = warnings
    ordered = sorted(reports, key=lambda r: _tpe(r["generated_at"]))
    for prev, cur in zip(ordered, ordered[1:]):
        if _tpe(cur["window_start"]) < _tpe(prev["generated_at"]):
            problems.append(f"{cur['id']}.json: window_start {cur['window_start']} is before the previous "
                            f"report's generated_at {prev['generated_at']} ({prev['id']})")
    if problems:
        raise ValueError("invalid reports, nothing was built:\n" + "\n".join(problems))
    if not reports:
        raise ValueError(f"no reports found in {reports_dir}")

    reports.sort(key=lambda r: _tpe(r["generated_at"]), reverse=True)
    archive = out_dir / "archive"
    archive.mkdir(parents=True, exist_ok=True)
    for w in notes[reports[0]["id"]]:  # older editions can no longer be changed
        print(f"warning: {reports[0]['id']}.json: {w}", file=sys.stderr)
    predictions = _load_predictions(Path(predictions_path))
    market = _load_json(out_dir / "data" / "market.json")
    facts = _load_json(out_dir / "data" / "facts.json") or {}
    record = hit_rate(predictions)
    for newer, r, older in zip([None] + reports, reports, reports[1:] + [None]):
        (archive / f"{r['id']}.html").write_text(
            render_report(r, "index.html", home_href="../index.html", older=older, newer=newer,
                          reports=reports), encoding="utf-8")
    (archive / "index.html").write_text(render_archive(reports), encoding="utf-8")
    (out_dir / "index.html").write_text(render_report(
        reports[0], "archive/index.html", older=reports[1] if len(reports) > 1 else None,
        facts_html=render_facts(facts), record=record, reports=reports), encoding="utf-8")
    (out_dir / ".nojekyll").write_text("", encoding="utf-8")
    days = list(((market or {}).get("dates") or {}).values()) + [(facts.get("index") or {}).get("date")]
    build_stock_data(reports, predictions, market, out_dir, max((d for d in days if d), default=""))
    return [r["id"] for r in reports]


def main(argv) -> int:
    reports_dir = Path(argv[1]) if len(argv) > 1 else ROOT / "reports"
    out_dir = Path(argv[2]) if len(argv) > 2 else ROOT / "docs"
    try:
        ids = build_site(reports_dir, out_dir)
    except ValueError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    print(f"built {len(ids)} report(s); latest: {ids[0]}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
