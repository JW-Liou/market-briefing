# 台美股每日消息面簡報 Agent Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A public GitHub repo that a Claude Code cloud scheduled task runs twice a day. Each run collects high-impact TW and US market news, analyzes it, keeps learning notes, and publishes a mobile-friendly report to GitHub Pages.

**Architecture:** The agent, steered by `CLAUDE.md`, writes one structured report JSON per run into `reports/` and updates the notes in `knowledge/`. Then `scripts/build_site.py` validates every report and renders `docs/` with a fixed template, and the agent commits and pushes. GitHub Pages serves `docs/` from `main`.

**Tech Stack:** Python 3.11, standard library only (`json`, `html`, `pathlib`, `datetime`, `unittest`), so the cloud environment needs no installs. Git, GitHub Pages, and Claude Code cloud scheduled tasks.

**Spec:** `design/2026-12-07-market-briefing-design.md`

## Global Constraints

- All report copy is in Traditional Chinese. Each stock is shown as code + name (e.g. `2330 台積電`, `NVDA 輝達`).
- Every news item must have `url` and `source`. Items without them are rejected.
- News must be published at or after the report's `window_start`, so no stale news gets in.
- No personal holdings or account data anywhere in the repo, because the repo is public.
- Every page shows the disclaimer `本報告由 AI 自動整理，僅供參考，不構成投資建議。`
- Schedules, in Asia/Taipei time: AM edition Mon–Sat 07:30; PM edition Mon–Fri 15:00.
- Each report carries 15–25 news items. The validator warns but does not fail when the count is outside that range, because holidays can be quiet.
- Python standard library only. Tests run with `python -m unittest discover -s tests`.

## Review Focus

1. News text containing `<`, `&`, or quotes must render as literal text, not HTML → `test_render_escapes_html` (Task 2).
2. A quiet day with an empty `news` list must still render a page that shows `本期無重大新聞` → `test_render_empty_news` (Task 2).
3. A news item whose `time` is before `window_start` (stale) must fail validation → `test_rejects_stale_news` (Task 1).
4. A malformed report must stop the build with a readable error, not publish a broken page → `test_build_raises_on_invalid_report` (Task 2).
5. A 375px-wide phone with long titles or URLs must not scroll horizontally → the page CSS sets `overflow-wrap:anywhere` and a viewport meta, checked by `test_render_mobile_meta` (Task 2).

---

### Task 1: Report schema validator

**Files:**
- Create: `scripts/report_schema.py`
- Test: `tests/test_report_schema.py`

**Interfaces:**
- Produces: `validate_report(data: dict) -> tuple[list[str], list[str]]`, which returns `(errors, warnings)`.

Report JSON shape. All times are ISO 8601 with offset.

```json
{
  "id": "2026-12-08-am", "edition": "am", "date": "2026-12-08",
  "generated_at": "...", "window_start": "...",
  "headline": "一句話主軸",
  "news": [{"time": "...", "title": "", "source": "", "url": "https://...",
            "impact": "bullish|bearish|neutral", "importance": 1,
            "tickers": [{"code": "2330", "name": "台積電", "market": "TW|US"}],
            "why": ""}],
  "market":  [{"name": "加權指數", "value": "23,456", "change_pct": -0.52}],
  "stocks":  [{"code": "", "name": "", "market": "TW|US", "note": ""}],
  "themes":  [{"title": "", "body": ""}],
  "outlook": [""],
  "predictions": [{"target": "2330", "direction": "up|down", "horizon": "1d|1w", "reason": ""}],
  "review":  [{"target": "", "direction": "up|down", "result": "correct|wrong|unclear", "note": ""}],
  "calendar": [{"date": "2026-12-10", "event": ""}]
}
```

- [ ] **Step 1: Write failing tests**
  - `test_valid_report_has_no_errors`: a full fixture `valid_report()` (a helper in the test file) gives `errors == []`.
  - `test_rejects_news_without_url`: removing `url` from one item → an error mentioning `news[0].url`.
  - `test_rejects_stale_news`: `news[0].time` one hour before `window_start` → an error mentioning `news[0]` and `window_start`.
  - `test_rejects_bad_enums`: `impact: "up"`, `edition: "noon"`, `importance: 6` → three errors.
  - `test_rejects_id_mismatch`: `id` must equal `f"{date}-{edition}"`.
  - `test_news_count_warning`: 3 news items → `errors == []` and one warning.
- [ ] **Step 2: Run** `python -m unittest tests.test_report_schema -v`. Expected: FAIL (module missing).
- [ ] **Step 3: Implement `validate_report`.** Required top-level keys are `id, edition, date, generated_at, window_start, headline, news`. The other list keys default to empty. Parse times with `datetime.fromisoformat`. Error strings use a path prefix like `news[2].url: ...`.
- [ ] **Step 4: Run tests.** Expected: PASS.
- [ ] **Step 5: Commit** `feat: report schema validator`.

### Task 2: Site builder

**Files:**
- Create: `scripts/build_site.py`, `scripts/style.css` (inlined into each page)
- Test: `tests/test_build_site.py`

**Interfaces:**
- Consumes: `validate_report` (Task 1).
- Produces:
  - `render_report(report: dict, archive_href: str) -> str`
  - `build_site(reports_dir: Path, out_dir: Path) -> list[str]`, which returns the built report ids, newest first.
  - CLI: `python scripts/build_site.py` builds `reports/` → `docs/`.

Output:
- `docs/index.html` is the newest report, sorted by `generated_at`.
- `docs/archive/<id>.html` holds each report.
- `docs/archive/index.html` lists all reports, newest first.
- `docs/.nojekyll` is an empty file.

Page section order, per spec §5.4:
1. headline + edition label (`盤前版` / `盤後版`) + update time in Asia/Taipei
2. `最新重點新聞`, sorted by importance desc, then time desc. Impact badge: `利多` green, `利空` red, `中性` gray.
3. `市場數字`
4. `重點個股`
5. `產業與主題`
6. `今日觀察與預判`
7. `上期預判檢討`
8. `近期行事曆`
9. footer: archive link + disclaimer

Empty sections are omitted, except news, which shows `本期無重大新聞`.

- [ ] **Step 1: Write failing tests**
  - `test_render_escapes_html`: title `A<b>&"x"` → output contains `A&lt;b&gt;&amp;` and no `<b>`.
  - `test_render_empty_news`: `news: []` → contains `本期無重大新聞`.
  - `test_render_sorts_news`: importance 5 renders before importance 3, and same importance renders newer first.
  - `test_render_mobile_meta`: contains `name="viewport"` and `overflow-wrap:anywhere`.
  - `test_render_has_disclaimer`: contains the exact disclaimer string from Global Constraints.
  - `test_build_site_outputs`: two valid reports in a temp dir → `index.html` contains the newer headline, both archive pages exist, `archive/index.html` lists the newer report first, `.nojekyll` exists.
  - `test_build_raises_on_invalid_report`: one invalid report → `ValueError` whose message names the file and the error, and nothing is written to `out_dir`. Validate everything first, then write.
- [ ] **Step 2: Run** `python -m unittest tests.test_build_site -v`. Expected: FAIL.
- [ ] **Step 3: Implement** with `html.escape` on every interpolated value. Use plain f-string templates and no template engine. Use a system font stack, a max-width 720px centered column, and `prefers-color-scheme: dark` support. Print warnings to stderr.
- [ ] **Step 4: Run all tests** with `python -m unittest discover -s tests -v`. Expected: PASS.
- [ ] **Step 5: Commit** `feat: static site builder`.

### Task 3: Predictions helper + knowledge seed

**Files:**
- Create: `scripts/predictions.py`, `knowledge/lessons.md`, `knowledge/watchlist.md`, `knowledge/predictions.jsonl` (empty)
- Test: `tests/test_predictions.py`

**Interfaces:**
- Produces:
  - `load(path: Path) -> list[dict]`
  - `add(path: Path, report_id: str, items: list[dict]) -> None`, which appends with `status: "pending"`.
  - `pending(path: Path) -> list[dict]`
  - `resolve(path: Path, report_id: str, target: str, result: str, note: str) -> None`
  - CLI: `python scripts/predictions.py pending | add <report.json> | resolve <report_id> <target> <result> <note>`

The JSONL line format is the prediction fields plus `report_id`, `status` (`pending|correct|wrong|unclear`), and `note`.

- [ ] **Step 1: Write failing tests.** `test_add_then_pending` and `test_resolve_updates_status` (the resolved item no longer appears in `pending`; other lines stay untouched). `test_resolve_unknown_raises` → `KeyError`.
- [ ] **Step 2: Run.** Expected: FAIL.
- [ ] **Step 3: Implement.** Rewrite the whole file on resolve, UTF-8, `ensure_ascii=False`. Seed `lessons.md` and `watchlist.md` with headings and a one-line purpose each.
- [ ] **Step 4: Run all tests.** Expected: PASS.
- [ ] **Step 5: Commit** `feat: prediction tracking and knowledge seed`.

### Task 4: Agent instructions + first real run

**Files:**
- Create: `CLAUDE.md`, `README.md`, `.gitignore`
- Create (by the run): `reports/<id>.json`, `docs/**`

`CLAUDE.md` must spell out the run procedure from spec §5.3:
1. Decide the edition from Asia/Taipei time: before 12:00 is `am`, otherwise `pm`. Set `window_start` to the previous report's `generated_at`, or 24h ago if there is none.
2. Read `knowledge/*`, then run `python scripts/predictions.py pending`. Verify each pending prediction with actual prices found via search, call `resolve`, and add the verdicts to the report's `review`.
3. Collect from the spec's source list. Cover macro, Fed/CBC, FX, US treasuries, TW weights, MOPS material news, earnings calls, and supply-chain links. Use only items with a real URL and a publish time inside the window. Never invent numbers.
4. Rank by impact using the spec's criteria. Keep 15–25 items, and fill the remaining sections.
5. Write `reports/<id>.json`, run `python scripts/predictions.py add reports/<id>.json` and `python scripts/build_site.py`, and fix any validation error before continuing.
6. Update `lessons.md` only with evidence-backed patterns, and condense it when it exceeds ~150 lines. Update `watchlist.md`, adding and removing developing themes.
7. Commit as `report: <id>` and push to `main`.
8. Never write personal holdings.

- [ ] **Step 1: Write `CLAUDE.md`, `README.md`** (what this is, the Pages URL placeholder, how to change the schedule), and `.gitignore` (`__pycache__/`).
- [ ] **Step 2: Execute `CLAUDE.md` once locally as the agent**, using real web search. This produces today's report.
- [ ] **Step 3: Verify:** `python scripts/build_site.py` exits 0, and opening `docs/index.html` in the browser pane at 375×812 and at desktop width shows no horizontal scroll and all sections render.
- [ ] **Step 4: Commit** `feat: agent instructions and first report`.

### Task 5: GitHub, Pages, cloud schedule

Steps that need the user are marked (user).

- [ ] **Step 1 (user):** Create the public repo `market-briefing` on GitHub, with no README.
- [ ] **Step 2:** `git remote add origin <url>` and `git push -u origin main`. The user completes the Git Credential Manager login if prompted.
- [ ] **Step 3 (user, guided):** Settings → Pages → Source: branch `main`, folder `/docs`. Verify that `https://<user>.github.io/market-briefing/` returns the report.
- [ ] **Step 4:** Create the two cloud scheduled tasks via the `schedule` skill, on this repo, with the prompt `依照 CLAUDE.md 執行一次簡報流程`:
  - AM: Mon–Sat 07:30 Asia/Taipei (UTC cron `30 23 * * 0-5`)
  - PM: Mon–Fri 15:00 Asia/Taipei (UTC cron `0 7 * * 1-5`)
  - Allow pushes to `main`. If the task is restricted to `claude/` branches, enable unrestricted branch pushes for this repo instead.
- [ ] **Step 5:** Trigger one run manually. Verify a new `report:` commit lands on `main`, and that the Pages URL shows it on the phone (user).
