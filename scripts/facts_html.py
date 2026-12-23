"""Render docs/data/facts.json (written by market_facts.py) as the 台股盤面總覽 section."""
from build_site import _change_class, _stock_href, e

SIDE = 5  # sectors shown at each end


def _day(iso) -> str:
    return f"{iso[5:7]}/{iso[8:10]}" if iso else "日期不明"


def _pct(p) -> str:
    return f'<span class="pc {_change_class(p)}">{"+" if p > 0 else ""}{p:.2f}%</span>'


def _breadth(name: str, d: dict) -> str:
    total = d["up"] + d["down"] + d.get("flat", 0) or 1
    return (f'<div class="breadth"><b>{name}</b><div class="between">'
            f'<span class="up">漲 {d["up"]:,}（漲停 {d["limit_up"]}）</span>'
            f'<span class="down">跌 {d["down"]:,}（跌停 {d["limit_down"]}）</span></div>'
            f'<div class="split"><i class="u" style="width:{d["up"] * 100 / total:.1f}%"></i><i style="flex:1"></i>'
            f'<i class="d" style="width:{d["down"] * 100 / total:.1f}%"></i></div></div>')


def _fold(title: str, rows: list, right) -> str:
    items = "".join(f'<li><a href="{e(_stock_href("", r["c"]))}"><b>{e(r["c"])}</b><span>{e(r["n"])}</span>'
                    f'<small>{e(r.get("i", ""))}</small>{right(r)}</a></li>' for r in rows)
    return f'<details class="card fold"><summary>{e(title)}</summary><ul class="hits">{items}</ul></details>' if rows else ""


def _lots(r: dict) -> str:
    return f'<span class="pc {_change_class(r["lots"])}">{r["lots"]:+,} 張</span>'


def render_facts(facts: dict) -> str:
    """"" when there is nothing to show. Every block names its own data date."""
    parts = []
    index, breadth, otc = facts.get("index") or {}, facts.get("breadth") or {}, facts.get("otc") or {}
    rows = [_breadth(f'上市漲跌家數（{_day(breadth["date"])}）', breadth)] if "up" in breadth else []
    if otc:
        rows.append(_breadth(f'上櫃漲跌家數（{_day(otc["date"])}）', otc))
        rows.append(f'<div class="between"><span>櫃買指數 {otc["v"]:,.2f}</span>{_pct(otc["pct"])}</div>')
    if rows:
        parts.append(f'<div class="card">{"".join(rows)}</div>')

    total = facts.get("insti") or {}
    if total:
        cells = "".join(
            f'<div class="mk"><div class="n">{name}</div><div class="v {_change_class(total[key])}">{total[key] / 1e8:+,.1f} 億</div></div>'
            for name, key in (("外資", "foreign"), ("投信", "trust"), ("自營商", "dealer"), ("合計", "total")))
        parts.append(f'<div class="hint">上市三大法人買賣超（{_day(total["date"])}）</div><div class="grid" style="margin-bottom:10px">{cells}</div>')

    sectors = index.get("sectors") or []
    if len(sectors) >= SIDE * 2:
        pairs = zip(sectors[:SIDE], sectors[::-1][:SIDE])
        cells = "".join(f'<div class="between"><span>{e(s["n"])}</span>{_pct(s["pct"])}</div>' for pair in pairs for s in pair)
        parts.append(f'<div class="card"><b>類股強弱</b> <span class="from">{_day(index["date"])}，左邊最強、右邊最弱</span>'
                     f'<div class="sectors">{cells}</div></div>')

    movers, ranks = facts.get("movers") or {}, facts.get("ranks") or {}
    for key, name in (("up", "強勢股"), ("down", "弱勢股"), ("value", "成交金額最大")):
        parts.append(_fold(f'{name}（{_day(movers.get("date"))}）', movers.get(key) or [], lambda r: _pct(r["pct"])))
    for key, name in (("foreign", "外資"), ("trust", "投信")):
        for side, word in (("buy", "買超"), ("sell", "賣超")):
            parts.append(_fold(f'{name}{word}（{_day(ranks.get("date"))}）', (ranks.get(key) or {}).get(side) or [], _lots))
    return "\n".join(p for p in parts if p)
