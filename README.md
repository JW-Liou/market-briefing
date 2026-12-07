# 每日市場簡報

由 Claude 雲端排程每天自動產出的台股與美股消息面簡報。

- **最新一期**：`https://<你的 GitHub 帳號>.github.io/market-briefing/`
- **盤前版**：週一至週六 07:30（台北時間）
- **盤後版**：週一至週五 15:00（台北時間）

> 本報告由 AI 自動整理，僅供參考，不構成投資建議。

## 運作方式

每次執行時，agent 會依照 [`CLAUDE.md`](CLAUDE.md)：

1. 讀學習筆記，驗證上期的預判。
2. 搜尋新聞並分析。
3. 把報告寫成 `reports/<id>.json`，用 `scripts/build_site.py` 產生 `docs/` 網頁。
4. 更新 `knowledge/` 裡的筆記，然後 push。

## 檔案

| 路徑 | 用途 |
|---|---|
| `CLAUDE.md` | agent 的工作說明（要調整報告內容，改這裡） |
| `knowledge/lessons.md` | 驗證過的規律 |
| `knowledge/watchlist.md` | 持續追蹤的主題 |
| `knowledge/predictions.jsonl` | 每則預判與驗證結果 |
| `reports/` | 每期報告的原始資料 |
| `docs/` | GitHub Pages 網站（自動產生，不要手改） |

## 修改排程

到 claude.ai/code 的排程任務頁面修改時間，或在 Claude Code 裡說「修改市場簡報的排程」。

## 本機測試

```
python -m unittest discover -s tests
python scripts/build_site.py
```
