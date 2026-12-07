import json
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "scripts"))
sys.path.insert(0, str(HERE))

from build_site import build_site  # noqa: E402
from stock_pages import build_stock_data, collect_mentions  # noqa: E402
from test_report_schema import news_item, valid_report  # noqa: E402


def two_reports():
    old = valid_report(n_news=1)
    old["news"][0]["title"] = "舊新聞"
    old["stocks"] = [{"code": "2330", "name": "台積電", "market": "TW", "note": "舊分析"}]
    new = valid_report(n_news=1)
    new.update(id="2026-12-08-pm", edition="pm", generated_at="2026-12-08T15:05:00+08:00",
               window_start="2026-12-08T07:42:00+08:00")
    new["news"] = [news_item(9, time="2026-12-08T13:00:00+08:00")]
    new["news"][0]["title"] = "新新聞"
    new["news"][0]["tickers"].append({"code": "AVGO", "name": "博通", "market": "US"})
    new["stocks"] = [{"code": "2330", "name": "台積電", "market": "TW", "note": "新分析"}]
    return old, new


PREDS = [
    {"target": "2330", "direction": "up", "horizon": "1d", "reason": "舊理由", "report_id": "2026-12-08-am",
     "status": "correct", "note": "收漲 1.2%"},
    {"target": "2330", "direction": "down", "horizon": "1w", "reason": "新理由", "report_id": "2026-12-08-pm",
     "status": "pending", "note": ""},
]


class CollectMentionsTest(unittest.TestCase):
    def test_mentions_collects_news_notes_preds_newest_first(self):
        old, new = two_reports()
        m = collect_mentions([old, new], PREDS)
        tsmc = m["2330"]
        self.assertEqual(tsmc["n"], "台積電")
        self.assertEqual(tsmc["m"], "台股")
        self.assertEqual([n["title"] for n in tsmc["news"]], ["新新聞", "舊新聞"])
        self.assertEqual(tsmc["news"][0]["url"], "https://example.com/n9")
        self.assertEqual(tsmc["news"][0]["rid"], "2026-12-08-pm")
        self.assertEqual([x["note"] for x in tsmc["notes"]], ["新分析", "舊分析"])
        self.assertEqual([p["reason"] for p in tsmc["preds"]], ["新理由", "舊理由"])
        self.assertEqual(tsmc["preds"][1]["status"], "correct")

    def test_index_includes_us_tickers_from_reports(self):
        old, new = two_reports()
        new["stocks"].append({"code": "MU", "name": "美光", "market": "US", "note": "只在重點個股"})
        m = collect_mentions([old, new], [])
        self.assertEqual(m["AVGO"]["m"], "美股")
        self.assertEqual(m["AVGO"]["n"], "博通")
        self.assertEqual(len(m["AVGO"]["news"]), 1)
        self.assertEqual(m["MU"]["m"], "美股")
        self.assertEqual(m["MU"]["notes"][0]["note"], "只在重點個股")

    def test_prediction_only_code_is_indexed(self):
        m = collect_mentions([], [dict(PREDS[0], target="2383")])
        self.assertEqual(m["2383"]["m"], "台股")
        self.assertEqual(len(m["2383"]["preds"]), 1)


class BuildStockDataTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_stock_html_has_no_external_scripts_and_uses_textcontent(self):
        old, new = two_reports()
        build_stock_data([old, new], PREDS, None, self.root)
        page = (self.root / "stock.html").read_text(encoding="utf-8")
        self.assertNotIn("<script src", page)
        self.assertNotIn("innerHTML", page)
        self.assertIn("textContent", page)
        self.assertIn("data/mentions-index.json", page)
        self.assertIn("data/m/", page)
        self.assertIn("data/market.json", page)
        self.assertIn("不構成投資建議", page)

    def test_mentions_split_into_small_index_and_per_code_files(self):
        old, new = two_reports()
        build_stock_data([old, new], PREDS, None, self.root)
        index = json.loads((self.root / "data" / "mentions-index.json").read_text(encoding="utf-8"))
        self.assertEqual(index["2330"], ["台積電", "台股", 6])  # 2 news + 2 notes + 2 preds
        self.assertEqual(index["AVGO"], ["博通", "美股", 1])
        tsmc = json.loads((self.root / "data" / "m" / "2330.json").read_text(encoding="utf-8"))
        self.assertEqual([n["title"] for n in tsmc["news"]], ["新新聞", "舊新聞"])

    def test_rebuild_drops_files_of_codes_no_longer_mentioned(self):
        old, new = two_reports()
        build_stock_data([old, new], PREDS, None, self.root)
        build_stock_data([old], [], None, self.root)
        self.assertFalse((self.root / "data" / "m" / "AVGO.json").exists())
        self.assertTrue((self.root / "data" / "m" / "2330.json").exists())

    def test_unsafe_code_is_not_written_outside_data_dir(self):
        old, _ = two_reports()
        old["news"][0]["tickers"].append({"code": "../../evil", "name": "x", "market": "US"})
        build_stock_data([old], [], None, self.root)
        self.assertFalse((self.root / "evil.json").exists())
        index = json.loads((self.root / "data" / "mentions-index.json").read_text(encoding="utf-8"))
        self.assertNotIn("../../EVIL", index)

    def test_market_names_fill_prediction_only_codes(self):
        market = {"stocks": [{"c": "2383", "n": "台光電", "m": "上市"}]}
        build_stock_data([], [dict(PREDS[0], target="2383")], market, self.root)
        index = json.loads((self.root / "data" / "mentions-index.json").read_text(encoding="utf-8"))
        self.assertEqual(index["2383"][0], "台光電")

    def test_build_site_writes_stock_data(self):
        reports = self.root / "reports"
        out = self.root / "docs"
        reports.mkdir()
        old, new = two_reports()
        for r in (old, new):
            (reports / f"{r['id']}.json").write_text(json.dumps(r, ensure_ascii=False), encoding="utf-8")
        knowledge = self.root / "knowledge"
        knowledge.mkdir()
        (knowledge / "predictions.jsonl").write_text(
            "".join(json.dumps(p, ensure_ascii=False) + "\n" for p in PREDS), encoding="utf-8")
        build_site(reports, out)
        self.assertTrue((out / "stock.html").exists())
        data = json.loads((out / "data" / "m" / "2330.json").read_text(encoding="utf-8"))
        self.assertEqual(len(data["preds"]), 2)


if __name__ == "__main__":
    unittest.main()
