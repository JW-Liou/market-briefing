"""Render reports/*.json into the static site under docs/.

Usage: python scripts/build_site.py [reports_dir] [out_dir]
"""
import json
import sys
from datetime import datetime, timedelta, timezone
from html import escape
from pathlib import Path
from urllib.parse import quote

from report_schema import validate_report

ROOT = Path(__file__).resolve().parent.parent
CSS = (Path(__file__).resolve().parent / "style.css").read_text(encoding="utf-8")
TAIPEI = timezone(timedelta(hours=8))
SITE_TITLE = "每日市場簡報"
DISCLAIMER = "本報告由 AI 自動整理，僅供參考，不構成投資建議。"
EDITION_LABEL = {"am": "盤前版", "pm": "盤後版"}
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
    """A GET form that sends field q to the stock page; stock.html upgrades it with live suggestions."""
    return (f'<form class="search" action="{e(action)}" method="get" role="search">'
            f'<input id="q" name="q" type="search" value="{e(value)}" placeholder="搜尋代號或名稱，例如 2330、台積" '
            'autocomplete="off" enterkeyhint="search" aria-label="搜尋個股">'
            '<button type="submit">搜尋</button></form>')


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
    for n in ordered:
        stars = "★" * n["importance"] + "☆" * (5 - n["importance"])
        cards.append(
            '<article class="card news">'
            f'<div class="row1"><span class="badge {e(n["impact"])}">{IMPACT_LABEL[n["impact"]]}</span>'
            f'<span>{e(_fmt_news_time(n["time"]))}</span>'
            f'<span class="stars" title="重要度 {n["importance"]}/5">{stars}</span></div>'
            f'<h3>{e(n["title"])}</h3>'
            f'<p class="why"><b>為什麼重要：</b>{e(n["why"])}</p>'
            f'{_tickers(n.get("tickers"), base)}'
            f'<div class="src">來源：<a href="{e(n["url"])}" target="_blank" rel="noopener">{e(n["source"])} ↗</a></div>'
            "</article>"
        )
    return "\n".join(cards)


def _market_section(items) -> str:
    cells = []
    for m in items:
        pct = m.get("change_pct")
        chg = ""
        if isinstance(pct, (int, float)):
            sign = "+" if pct > 0 else ""
            chg = f'<div class="chg {_change_class(pct)}">{sign}{pct:.2f}%</div>'
        cells.append(f'<div class="mk"><div class="n">{e(m["name"])}</div>'
                     f'<div class="v">{e(m["value"])}</div>{chg}</div>')
    return f'<div class="grid">{"".join(cells)}</div>'


def _stocks_section(items, base: str = "") -> str:
    return "\n".join(
        f'<div class="card"><b><a href="{e(_stock_href(base, s["code"]))}">{e(s["code"])} {e(s["name"])}</a></b> <span class="tk">{e(s.get("market", ""))}</span>'
        f'<div>{e(s["note"])}</div></div>' for s in items
    )


def _themes_section(items) -> str:
    return "\n".join(f'<div class="card"><b>{e(t["title"])}</b><div>{e(t["body"])}</div></div>' for t in items)


def _outlook_section(outlook, predictions) -> str:
    parts = []
    if outlook:
        parts.append('<div class="card"><ul class="plain">' + "".join(f"<li>{e(x)}</li>" for x in outlook) + "</ul></div>")
    if predictions:
        rows = "".join(
            f'<li><b>{e(p["target"])}</b> {DIRECTION_LABEL.get(p.get("direction"), "")}'
            f'（{HORIZON_LABEL.get(p.get("horizon"), "")}）：{e(p["reason"])}</li>' for p in predictions
        )
        parts.append(f'<div class="card"><b>可驗證預判</b><ul class="plain">{rows}</ul></div>')
    return "\n".join(parts)


def _review_section(items) -> str:
    rows = "".join(
        f'<li><span class="res {e(r.get("result", "unclear"))}">{RESULT_LABEL.get(r.get("result"), "不明")}</span>'
        f'<b>{e(r["target"])}</b> {DIRECTION_LABEL.get(r.get("direction"), "")}：{e(r["note"])}</li>' for r in items
    )
    return f'<div class="card"><ul class="plain" style="list-style:none;padding-left:0">{rows}</ul></div>'


def _calendar_section(items) -> str:
    rows = "".join(f"<tr><td>{e(c['date'])}</td><td>{e(c['event'])}</td></tr>" for c in items)
    return f'<div class="card"><table class="cal">{rows}</table></div>'


def _footer(archive_href: str, home_href: str) -> str:
    return (f'<footer><a href="{e(home_href)}">最新一期</a> · <a href="{e(archive_href)}">歷史報告</a>'
            f"<br>{e(DISCLAIMER)}</footer>")


def render_report(report: dict, archive_href: str, home_href: str = "index.html") -> str:
    edition = EDITION_LABEL.get(report["edition"], report["edition"])
    updated = _tpe(report["generated_at"]).strftime("%Y/%m/%d %H:%M")
    base = home_href[: -len("index.html")] if home_href.endswith("index.html") else ""
    sections = [("news", "最新重點新聞", _news_section(report.get("news", []), base))]
    optional = [
        ("market", "市場數字", report.get("market"), _market_section),
        ("stocks", "重點個股", report.get("stocks"), lambda items: _stocks_section(items, base)),
        ("themes", "產業與主題", report.get("themes"), _themes_section),
        ("review", "上期預判檢討", report.get("review"), _review_section),
        ("calendar", "近期行事曆", report.get("calendar"), _calendar_section),
    ]
    for key, title, items, fn in optional[:3]:
        if items:
            sections.append((key, title, fn(items)))
    if report.get("outlook") or report.get("predictions"):
        sections.append(("outlook", "今日觀察與預判", _outlook_section(report.get("outlook"), report.get("predictions"))))
    for key, title, items, fn in optional[3:]:
        if items:
            sections.append((key, title, fn(items)))

    toc = "".join(f'<a href="#{k}">{t}</a>' for k, t, _ in sections)
    body = (
        f'<header class="top"><div class="brand">{e(SITE_TITLE)}</div>'
        f'<div class="meta"><span class="edition">{e(edition)}</span>{e(report["date"])} · 更新 {e(updated)}</div>'
        f'<h1>{e(report["headline"])}</h1></header>\n'
        f'{search_form(base + "stock.html")}\n'
        f'<nav class="toc">{toc}</nav>\n'
        + "\n".join(f'<section id="{k}"><h2>{t}</h2>\n{html}\n</section>' for k, t, html in sections)
        + "\n" + _footer(archive_href, home_href)
    )
    return _page(f"{report['date']} {edition}｜{SITE_TITLE}", body)


def render_archive(reports: list) -> str:
    items = "".join(
        f'<a class="card item" href="{e(r["id"])}.html"><div class="meta">'
        f'<span class="edition">{EDITION_LABEL.get(r["edition"], "")}</span>{e(r["id"])}</div>'
        f'<div class="h">{e(r["headline"])}</div></a>' for r in reports
    )
    body = (f'<header class="top"><div class="brand">{e(SITE_TITLE)}</div><h1>歷史報告</h1></header>'
            f'<div class="list">{items}</div>' + _footer("index.html", "../index.html"))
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


def _load_market(path: Path):
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        return None
    return data if isinstance(data, dict) else None


def build_site(reports_dir: Path, out_dir: Path, predictions_path: Path = None) -> list:
    """Validate every report, then write the report pages, archive and stock page data into out_dir.

    predictions_path defaults to <reports_dir>/../knowledge/predictions.jsonl.
    """
    from stock_pages import build_stock_data  # imported here: stock_pages imports this module

    reports_dir, out_dir = Path(reports_dir), Path(out_dir)
    if predictions_path is None:
        predictions_path = reports_dir.parent / "knowledge" / "predictions.jsonl"
    reports, problems = [], []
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
        for w in warnings:
            print(f"warning: {path.name}: {w}", file=sys.stderr)
        if not errors:
            reports.append(data)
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
    for r in reports:
        (archive / f"{r['id']}.html").write_text(
            render_report(r, "index.html", home_href="../index.html"), encoding="utf-8")
    (archive / "index.html").write_text(render_archive(reports), encoding="utf-8")
    (out_dir / "index.html").write_text(render_report(reports[0], "archive/index.html"), encoding="utf-8")
    (out_dir / ".nojekyll").write_text("", encoding="utf-8")
    build_stock_data(reports, _load_predictions(Path(predictions_path)),
                     _load_market(out_dir / "data" / "market.json"), out_dir)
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
