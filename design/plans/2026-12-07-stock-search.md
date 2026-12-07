# 個股搜尋與個股頁 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax.

**Goal:** Add searchable stock pages for every TWSE/TPEx stock and ETF, showing the latest close and everything our reports said about the stock.

**Architecture:** `scripts/fetch_market.py` downloads the stock directory and the latest closing quotes into `docs/data/market.json`. `scripts/stock_pages.py` turns all reports and the predictions log into `docs/data/mentions.json`, and writes one static `docs/stock.html`. That page renders a stock client-side from both JSON files (`?code=2330` or `?q=台積`). `build_site.py` calls `stock_pages.py`, and report pages get a search box plus ticker chips that link to the stock page.

**Tech Stack:** Python 3.11 stdlib (`urllib`, `html.parser` via regex, `json`). Vanilla JS in `stock.html`, with no external libraries.

**Spec:** `design/2026-12-07-stock-search-design.md`

## Global Constraints

- Prices use red for up and green for down, matching the existing CSS variables `--up` and `--down`.
- Every quote shows its data date (`資料日 MM/DD`).
- A failed fetch must never block publishing. `fetch_market.py` keeps the previous `market.json` and exits 1 with the message `行情未更新`.
- Scope is stocks, ETFs and TDRs only (ISIN sections `股票`, `ETF`, `臺灣存託憑證`). Warrants and bonds are excluded.
- All user-visible copy is in Traditional Chinese. JS writes text with `textContent` only, never `innerHTML` with data.
- Python stdlib only.

## Review Focus

1. A stock with no trade that day (close `--`) shows `—`, not 0 or NaN → `test_twse_no_trade_close_is_none` (Task 1).
2. A holiday: MI_INDEX has no quote table, so the fetcher walks back to the previous trading day → `test_pick_twse_table_none_when_missing` plus the `fetch_all` loop (Task 1).
3. A US ticker that appears only in reports is still searchable → `test_index_includes_us_tickers_from_reports` (Task 2).
4. News text with `<script>` must render as text on the stock page. This is enforced by the textContent rule and checked in the browser (Task 5).
5. A 375px phone with a long industry or name must not scroll horizontally, checked in the browser (Task 5).

---

### Task 1: fetch_market.py

**Files:** Create `scripts/fetch_market.py`. Test `tests/test_fetch_market.py`.

**Produces:**
- `parse_isin(html: str, market: str) -> list[dict]`. Each item is `{c, n, m, i, d}` (code, name, market `上市`/`上櫃`, industry, listing date).
- `parse_twse_quotes(data: dict) -> tuple[str | None, dict]`. Returns an ISO date and `{code: {p, ch, v}}`, where `p` is the close or None, `ch` the signed change, and `v` the volume in lots.
- `parse_tpex_quotes(rows: list) -> tuple[str | None, dict]`. Same shape; the ROC date `1151207` becomes `2026-12-07`.
- `merge(directory, quotes_by_market, dates) -> dict`. Returns `{updated_at, dates: {上市, 上櫃}, stocks: [{c, n, m, i, d, p, ch, pct, v}]}`, where `pct = ch / (p - ch) * 100`, rounded to 2 decimals, or None.
- `fetch_all(out_path: Path, today: date) -> int`. CLI: `python scripts/fetch_market.py`.

Tests:
- `test_parse_isin_keeps_stock_and_etf_sections`: the warrant section is dropped, and the code and name are split on the full-width space.
- `test_twse_quote_sign_and_lots`
- `test_twse_no_trade_close_is_none`
- `test_pick_twse_table_none_when_missing`
- `test_tpex_roc_date_and_sign`
- `test_merge_computes_pct_and_keeps_unquoted`

### Task 2: stock_pages.py

**Files:** Create `scripts/stock_pages.py`. Modify `scripts/build_site.py` so it calls `build_stock_data` after writing the reports. Test `tests/test_stock_pages.py`.

**Produces:**
- `collect_mentions(reports: list[dict], predictions: list[dict]) -> dict`, keyed by code as `{n, m, news: [...], notes: [...], preds: [...]}`. Lists are newest first.
- `build_stock_data(reports, predictions, market: dict | None, out_dir: Path) -> None`. Writes `docs/data/mentions.json` and `docs/stock.html`.

Tests:
- `test_mentions_collects_news_notes_preds_newest_first`
- `test_index_includes_us_tickers_from_reports`: here `mentions` carries US codes with `m: "美股"`.
- `test_stock_html_has_no_external_scripts_and_uses_textcontent`: the output must not contain `<script src` or `innerHTML =`.
- `test_build_site_writes_stock_data`

### Task 3: report pages link to stock pages

Modify `render_report`:
- Add a search form at the top that submits to `stock.html` (or `../stock.html` on archive pages) with the field `q`.
- Make each ticker chip a link to `stock.html?code=<code>`.

Tests:
- `test_render_has_search_form`
- `test_ticker_chip_links_stock_page`

### Task 4: CLAUDE.md and a real run

- Step 5 runs `python scripts/fetch_market.py` before the build. On failure, continue and mention `行情未更新` in the report.
- Add `docs/data` to the `git add` list. It is already covered by `docs`.
- Run the fetch locally, rebuild, and confirm that `docs/data/market.json` has more than 2,000 stocks and that 2330's close matches MI_INDEX.

### Task 5: Verify in the browser, review, publish

- Serve `docs/` locally. Check `stock.html?code=2330`, `?q=台積`, `?code=NVDA`, and an unknown code, at 375px and at desktop width.
- Run a final review, then push and confirm the live site.
