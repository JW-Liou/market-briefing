"""Validate a market-briefing report dict. Standard library only."""
import re
from collections import Counter
from datetime import datetime

REQUIRED_TOP = ("id", "edition", "date", "generated_at", "window_start", "headline", "news")
EDITIONS = ("am", "pm")
IMPACTS = ("bullish", "bearish", "neutral")
MARKETS = ("TW", "US")
DIRECTIONS = ("up", "down")
HORIZONS = ("1d", "1w")
RESULTS = ("correct", "wrong", "unclear")
NEWS_MIN, NEWS_MAX = 15, 25
CATEGORIES = ("大盤籌碼", "科技", "金融", "傳產能源", "生技消費", "總經政策")
MIN_CATEGORIES = 5  # an edition should touch at least this many categories
MAX_SHARE = 0.4  # no category or single stock should fill more of the news than this
HEADLINE_MAX = 45

DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")

NEWS_KEYS = ("time", "title", "source", "url", "impact", "importance", "why")


def _parse_time(value):
    try:
        dt = datetime.fromisoformat(value)
    except (TypeError, ValueError):
        return None
    return dt if dt.tzinfo else None


def _nonempty_str(value):
    return isinstance(value, str) and value.strip() != ""


def _check_list(data, key, required, errors, enums=None):
    items = data.get(key, [])
    if not isinstance(items, list):
        errors.append(f"{key}: must be a list")
        return []
    for i, item in enumerate(items):
        if not isinstance(item, dict):
            errors.append(f"{key}[{i}]: must be an object")
            continue
        for k in required:
            if not _nonempty_str(item.get(k)):
                errors.append(f"{key}[{i}].{k}: required non-empty string")
        for k, allowed in (enums or {}).items():
            if item.get(k) not in allowed:
                errors.append(f"{key}[{i}].{k}: must be one of {allowed}, got {item.get(k)!r}")
    return items


def _variety_warnings(data, news):
    out = []
    if len(data["headline"]) > HEADLINE_MAX:
        out.append(f"headline: {len(data['headline'])} characters, keep it within {HEADLINE_MAX}")
    if not news:
        return out
    cats = Counter(n.get("category") for n in news)
    missing = cats.pop(None, 0)
    if missing:
        out.append(f"news: {missing} items have no category")
    elif len(cats) < MIN_CATEGORIES:
        out.append(f"variety: only {len(cats)} categories, nothing about {'、'.join(c for c in CATEGORIES if c not in cats)}")
    limit = max(3, int(len(news) * MAX_SHARE))
    codes = Counter(c for n in news for c in {t["code"] for t in n.get("tickers", [])})
    for label, count in cats.most_common(1) + codes.most_common(3):
        if count > limit:
            out.append(f"variety: {label} is in {count} of {len(news)} items (at most {limit}); merge repeats and cover others")
    return out


def validate_report(data):
    """Return (errors, warnings). Errors block publishing; warnings do not."""
    errors, warnings = [], []
    if not isinstance(data, dict):
        return ["report: must be a JSON object"], warnings

    for key in REQUIRED_TOP:
        if key not in data:
            errors.append(f"{key}: missing")

    if "date" in data and not (isinstance(data["date"], str) and DATE_RE.match(data["date"])):
        errors.append(f"date: must be YYYY-MM-DD, got {data['date']!r}")

    edition = data.get("edition")
    if "edition" in data and edition not in EDITIONS:
        errors.append(f"edition: must be one of {EDITIONS}, got {edition!r}")
    if "id" in data and "date" in data and edition in EDITIONS:
        if data["id"] != f"{data['date']}-{edition}":
            errors.append(f"id: must equal '<date>-<edition>', got {data['id']!r}")

    times = {}
    for key in ("generated_at", "window_start"):
        if key in data:
            times[key] = _parse_time(data[key])
            if times[key] is None:
                errors.append(f"{key}: must be ISO 8601 with timezone offset")
    window_start = times.get("window_start")
    generated_at = times.get("generated_at")

    if "headline" in data and not _nonempty_str(data["headline"]):
        errors.append("headline: required non-empty string")

    news = data.get("news", [])
    if not isinstance(news, list):
        errors.append("news: must be a list")
        news = []
    for i, item in enumerate(news):
        p = f"news[{i}]"
        if not isinstance(item, dict):
            errors.append(f"{p}: must be an object")
            continue
        for k in NEWS_KEYS:
            if k not in item:
                errors.append(f"{p}.{k}: missing")
        for k in ("title", "source", "why"):
            if k in item and not _nonempty_str(item[k]):
                errors.append(f"{p}.{k}: required non-empty string")
        if "url" in item and not (isinstance(item["url"], str) and item["url"].startswith(("http://", "https://"))):
            errors.append(f"{p}.url: must be an http(s) URL")
        if "impact" in item and item["impact"] not in IMPACTS:
            errors.append(f"{p}.impact: must be one of {IMPACTS}, got {item['impact']!r}")
        if "category" in item and item["category"] not in CATEGORIES:
            errors.append(f"{p}.category: must be one of {CATEGORIES}, got {item['category']!r}")
        imp = item.get("importance")
        if "importance" in item and not (isinstance(imp, int) and not isinstance(imp, bool) and 1 <= imp <= 5):
            errors.append(f"{p}.importance: must be an integer 1-5, got {imp!r}")
        if "time" in item:
            t = _parse_time(item["time"])
            if t is None:
                errors.append(f"{p}.time: must be ISO 8601 with timezone offset")
            elif window_start is not None and t < window_start:
                errors.append(f"{p}: time {item['time']} is before window_start (stale news)")
            elif generated_at is not None and t > generated_at:
                errors.append(f"{p}: time {item['time']} is after generated_at (future time)")
        tickers = item.get("tickers", [])
        if not isinstance(tickers, list):
            errors.append(f"{p}.tickers: must be a list")
        else:
            for j, tk in enumerate(tickers):
                if not (isinstance(tk, dict) and _nonempty_str(tk.get("code")) and _nonempty_str(tk.get("name"))
                        and tk.get("market") in MARKETS):
                    errors.append(f"{p}.tickers[{j}]: needs code, name and market in {MARKETS}")

    if not NEWS_MIN <= len(news) <= NEWS_MAX:
        warnings.append(f"news: {len(news)} items, expected {NEWS_MIN}-{NEWS_MAX}")

    if not errors:
        warnings.extend(_variety_warnings(data, news))

    _check_list(data, "market", ("name", "value"), errors)
    _check_list(data, "stocks", ("code", "name", "note"), errors, {"market": MARKETS})
    _check_list(data, "themes", ("title", "body"), errors)
    _check_list(data, "predictions", ("target", "reason"), errors,
                {"direction": DIRECTIONS, "horizon": HORIZONS})
    _check_list(data, "review", ("target", "note"), errors,
                {"direction": DIRECTIONS, "result": RESULTS})
    _check_list(data, "calendar", ("date", "event"), errors)

    outlook = data.get("outlook", [])
    if not (isinstance(outlook, list) and all(_nonempty_str(x) for x in outlook)):
        errors.append("outlook: must be a list of non-empty strings")

    return errors, warnings
