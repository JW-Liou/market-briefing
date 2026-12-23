import json
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import fetch_market as fm  # noqa: E402
import market_facts as mf  # noqa: E402

F = ["指數", "收盤指數", "漲跌(+/-)", "漲跌點數", "漲跌百分比(%)", "特殊處理註記"]
DOWN, UP = "<p style ='color:green'>-</p>", "<p style ='color:red'>+</p>"
IND = {"date": "20261223", "tables": [
    {"title": "115年12月23日 價格指數(臺灣證券交易所)", "fields": F, "data": [
        ["發行量加權股價指數", "37,271.13", DOWN, "1,396.36", "-3.61", ""],
        ["半導體類指數", "1,000.00", DOWN, "50", "-4.90", ""],
        ["化學生技醫療類指數", "155.99", UP, "3.91", "2.57", ""],
        ["生技醫療類指數", "110.00", UP, "4", "4.35", ""]]},
    {"title": "價格指數(跨市場)", "fields": F, "data": [["別的類指數", "1", UP, "1", "9.99", ""]]}]}
MS = {"date": "20261223", "tables": [
    {"fields": ["成交統計", "成交金額(元)", "成交股數(股)", "成交筆數"], "data": [["總計(1~15)", "732,987,265,306", "1", "1"]]},
    {"fields": ["類型", "整體市場", "股票"], "data": [
        ["上漲(漲停)", "1,941(34)", "187(13)"], ["下跌(跌停)", "9,879(235)", "1,830(26)"], ["持平", "344", "56"]]}]}
BFI = {"date": "20261223", "data": [
    ["自營商(自行買賣)", "1", "1", "-3,593,278,507"], ["自營商(避險)", "1", "1", "-2,281,250,838"],
    ["投信", "1", "1", "-7,718,967,377"], ["外資及陸資(不含外資自營商)", "1", "1", "10,389,538,070"],
    ["外資自營商", "0", "0", "0"], ["合計", "1", "1", "-3,203,958,652"]]}


def stock(c, pct, p=100.0, v=5000, i="半導體業", m="上市"):
    return {"c": c, "n": "股" + c, "m": m, "i": i, "d": "", "p": p, "ch": 1.0, "v": v, "pct": pct}


class MarketFactsTest(unittest.TestCase):
    def test_sectors_ranked_and_composites_dropped(self):
        out = mf.parse_indices(IND)
        self.assertEqual(out["date"], "2026-12-23")
        self.assertEqual(out["taiex"], {"v": 37271.13, "pct": -3.61})
        self.assertEqual(out["sectors"], [{"n": "生技醫療", "pct": 4.35}, {"n": "半導體", "pct": -4.9}])

    def test_breadth_counts_stocks_only(self):
        out = mf.parse_breadth(MS)
        self.assertEqual((out["up"], out["limit_up"], out["down"], out["limit_down"]), (187, 13, 1830, 26))
        self.assertEqual(out["value"], 732987265306)

    def test_insti_total(self):
        out = mf.parse_insti_total(BFI)
        self.assertEqual((out["foreign"], out["trust"]), (10389538070, -7718967377))
        self.assertEqual(out["dealer"], -5874529345)
        self.assertEqual(mf.parse_insti_total({"stat": "沒有資料"}), {})

    def test_movers_skip_etf_thin_and_stale_market(self):
        market = {"dates": {"上市": "2026-12-23", "上櫃": "2026-12-22"}, "stocks": [
            stock("1111", 5.0), stock("2222", 9.9, v=1), stock("0050", 9.0, i="ETF"),
            stock("3333", -8.0), stock("4444", 9.8, m="上櫃")]}
        out = mf.movers(market)
        self.assertEqual([r["c"] for r in out["up"]], ["1111"])
        self.assertEqual([r["c"] for r in out["down"]], ["3333"])

    def test_failed_part_keeps_previous_value_and_others_update(self):
        orig = (fm._get, fm._sleep)
        fm._sleep = lambda s: None

        def get(url, tries=3):
            if "type=IND" in url:
                return json.dumps(IND).encode()
            raise OSError("blocked")
        fm._get = get
        try:
            with tempfile.TemporaryDirectory() as tmp:
                d = Path(tmp)
                (d / "facts.json").write_text(json.dumps({"insti": {"date": "2026-12-22", "foreign": 1}}), encoding="utf-8")
                facts, insti, news = mf.collect(d, date(2026, 12, 23))
        finally:
            fm._get, fm._sleep = orig
        self.assertEqual(facts["insti"]["date"], "2026-12-22")
        self.assertEqual(facts["index"]["taiex"]["pct"], -3.61)
        self.assertEqual(news, [])


if __name__ == "__main__":
    unittest.main()
