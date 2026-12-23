import json
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import fetch_market as fm  # noqa: E402
from fetch_market import merge, parse_isin, parse_tpex_quotes, parse_twse_quotes  # noqa: E402

TD = '<td bgcolor=#FAFAD2>{}</td>'


def isin_row(*cells):
    return "<tr>" + "".join(TD.format(c) for c in cells) + "</tr>"


def isin_header(title):
    return f"<tr><td bgcolor=#FAFAD2 colspan=7 ><B> {title} <B> </td></tr>"


ISIN_HTML = "<table>" + "".join([
    isin_header("股票"),
    isin_row("1101　台泥", "TW0001101004", "1962/02/09", "上市", "水泥工業", "ESVUFR", ""),
    isin_row("2330　台積電", "TW0002330008", "1994/09/05", "上市", "半導體業", "ESVUFR", ""),
    isin_header("上市認購(售)權證"),
    isin_row("030001　某權證", "TW0003000014", "2026/01/01", "上市", "", "RWSCCA", ""),
    isin_header("ETF"),
    isin_row("0050　元大台灣50", "TW0000050004", "2003/06/30", "上市", "", "CEOGEU", ""),
]) + "</table>"

TWSE_JSON = {
    "stat": "OK",
    "date": "20261207",
    "tables": [
        {"title": "價格指數", "fields": ["指數", "收盤指數"], "data": [["發行量加權股價指數", "38,886.28"]]},
        {
            "title": "每日收盤行情",
            "fields": ["證券代號", "證券名稱", "成交股數", "成交筆數", "成交金額", "開盤價", "最高價", "最低價",
                       "收盤價", "漲跌(+/-)", "漲跌價差", "最後揭示買價", "最後揭示買量", "最後揭示賣價",
                       "最後揭示賣量", "本益比"],
            "data": [
                ["2330", "台積電", "34,631,897", "243,917", "75,308,842,550", "2,215.00", "2,235.00", "2,140.00",
                 "2,140.00", "<p style= color:green>-</p>", "120.00", "", "", "", "", "21.78"],
                ["1101", "台泥", "5,000,500", "1", "1", "30.00", "30.50", "29.90",
                 "30.20", "<p style= color:red>+</p>", "0.20", "", "", "", "", "0"],
                ["9999", "沒成交", "0", "0", "0", "--", "--", "--",
                 "--", "<p> </p>", "0.00", "", "", "", "", "0"],
            ],
        },
    ],
}

TPEX_ROWS = [
    {"Date": "1151207", "SecuritiesCompanyCode": "6488", "CompanyName": "環球晶", "Close": "533.00",
     "Change": "-45.00 ", "TradingShares": "1,234,000"},
    {"Date": "1151207", "SecuritiesCompanyCode": "8299", "CompanyName": "群聯", "Close": "1750.00",
     "Change": "+10.00", "TradingShares": "500000"},
    {"Date": "1151207", "SecuritiesCompanyCode": "700019", "CompanyName": "權證", "Close": "1.00",
     "Change": "0.00", "TradingShares": "1000"},
    {"Date": "1151207", "SecuritiesCompanyCode": "6111", "CompanyName": "除息", "Close": "50.00",
     "Change": "除息", "TradingShares": "1000"},
]


class FetchMarketTest(unittest.TestCase):
    def test_parse_isin_keeps_stock_and_etf_sections(self):
        rows = parse_isin(ISIN_HTML, "上市")
        self.assertEqual([r["c"] for r in rows], ["1101", "2330", "0050"])
        tsmc = rows[1]
        self.assertEqual((tsmc["n"], tsmc["m"], tsmc["i"], tsmc["d"]), ("台積電", "上市", "半導體業", "1994/09/05"))
        self.assertEqual(rows[2]["i"], "ETF")

    def test_twse_quote_sign_and_lots(self):
        day, q = parse_twse_quotes(TWSE_JSON)
        self.assertEqual(day, "2026-12-07")
        self.assertEqual(q["2330"], {"n": "台積電", "p": 2140.0, "ch": -120.0, "v": 34632})
        self.assertEqual(q["1101"]["ch"], 0.2)

    def test_twse_no_trade_close_is_none(self):
        _, q = parse_twse_quotes(TWSE_JSON)
        self.assertIsNone(q["9999"]["p"])
        self.assertIsNone(q["9999"]["ch"])

    def test_pick_twse_table_none_when_missing(self):
        day, q = parse_twse_quotes({"stat": "很抱歉，沒有符合條件的資料!", "tables": []})
        self.assertIsNone(day)
        self.assertEqual(q, {})

    def test_tpex_roc_date_and_sign(self):
        day, q = parse_tpex_quotes(TPEX_ROWS)
        self.assertEqual(day, "2026-12-07")
        self.assertEqual(q["6488"], {"n": "環球晶", "p": 533.0, "ch": -45.0, "v": 1234})
        self.assertEqual(q["8299"]["ch"], 10.0)
        self.assertNotIn("700019", q)
        self.assertIsNone(q["6111"]["ch"])

    def test_merge_computes_pct_and_keeps_unquoted(self):
        directory = parse_isin(ISIN_HTML, "上市")
        _, twse = parse_twse_quotes(TWSE_JSON)
        _, tpex = parse_tpex_quotes(TPEX_ROWS)
        out = merge(directory, {"上市": twse, "上櫃": tpex}, {"上市": "2026-12-07", "上櫃": "2026-12-07"})
        by = {s["c"]: s for s in out["stocks"]}
        self.assertEqual(by["2330"]["pct"], -5.31)
        self.assertIsNone(by["0050"]["p"])
        self.assertEqual(by["6488"]["m"], "上櫃")
        self.assertEqual(by["9999"]["n"], "沒成交")
        self.assertIsNone(by["9999"]["pct"])
        self.assertEqual(out["dates"], {"上市": "2026-12-07", "上櫃": "2026-12-07"})
        self.assertEqual([s["c"] for s in out["stocks"]], sorted(by))



BIG_ISIN = ("<table>" + isin_header("股票")
            + "".join(isin_row(f"{c}　公司{c}", "TW", "2000/01/01", "上市", "其他業", "ESVUFR", "") for c in range(1000, 1600))
            + "</table>").encode("cp950")
EMPTY_TWSE = json.dumps({"stat": "很抱歉，沒有符合條件的資料!", "tables": []}).encode()


class FetchAllTest(unittest.TestCase):
    """fetch_all with the network stubbed: it must never leave a broken or partial market.json."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.out = Path(self.tmp.name) / "data" / "market.json"
        self.requests, self.sleeps = [], []
        self.orig = (fm._get, fm._sleep)
        fm._sleep = self.sleeps.append

    def tearDown(self):
        fm._get, fm._sleep = self.orig
        self.tmp.cleanup()

    def stub(self, twse_by_date, tpex=None):
        def get(url):
            self.requests.append(url)
            if "isin" in url:
                return BIG_ISIN
            if "MI_INDEX" in url:
                ymd = url.split("date=")[1][:8]
                return twse_by_date.get(ymd, EMPTY_TWSE)
            return json.dumps(TPEX_ROWS if tpex is None else tpex).encode()
        fm._get = get

    def twse_requests(self):
        return [u.split("date=")[1][:8] for u in self.requests if "MI_INDEX" in u]

    def test_holiday_walks_back_skipping_weekends_with_pauses(self):
        friday = dict(TWSE_JSON, date="20261204")
        self.stub({"20261204": json.dumps(friday).encode()})
        self.assertEqual(fm.fetch_all(self.out, date(2026, 12, 7)), 0)  # Monday, a holiday in this stub
        self.assertEqual(self.twse_requests(), ["20261207", "20261204"])  # no Sat/Sun requests
        self.assertEqual(len(self.sleeps), 1)
        self.assertGreaterEqual(self.sleeps[0], 2)
        data = json.loads(self.out.read_text(encoding="utf-8"))
        self.assertEqual(data["dates"]["上市"], "2026-12-04")
        self.assertGreater(len(data["stocks"]), 600)

    def test_throttle_page_keeps_old_file(self):
        self.out.parent.mkdir(parents=True)
        self.out.write_text('{"old": true}', encoding="utf-8")
        self.stub({"20261207": b"<html>too many requests</html>"})
        self.assertEqual(fm.fetch_all(self.out, date(2026, 12, 7)), 1)
        self.assertEqual(self.out.read_text(encoding="utf-8"), '{"old": true}')
        self.assertEqual(list(self.out.parent.iterdir()), [self.out])

    def test_truncated_listed_directory_keeps_known_industry(self):
        """A cut-off ISIN page must not wipe the industry of listed stocks (it did on 2026-12-23)."""
        self.stub({"20261207": json.dumps(TWSE_JSON).encode()})
        self.assertEqual(fm.fetch_all(self.out, date(2026, 12, 7)), 0)
        good = fm._get
        fm._get = lambda url: b"<table>" if "strMode=2" in url else good(url)
        old = json.loads(self.out.read_text(encoding="utf-8"))
        old["directory"] = {"上市": "2026-11-01", "上櫃": "2026-11-01"}  # due for a new download
        self.out.write_text(json.dumps(old), encoding="utf-8")
        self.assertEqual(fm.fetch_all(self.out, date(2026, 12, 7)), 0)
        by = {s["c"]: s for s in json.loads(self.out.read_text(encoding="utf-8"))["stocks"]}
        self.assertEqual(by["1101"]["i"], "其他業")

    def test_directory_is_downloaded_once_a_week(self):
        self.stub({"20261207": json.dumps(TWSE_JSON).encode()})
        orig, fm.MIN_DIRECTORY = fm.MIN_DIRECTORY, 1
        good, calls = fm._get, []
        fm._get = lambda url: calls.append(url) or good(url)
        try:
            for day, downloads in ((7, 2), (7, 2)):
                self.assertEqual(fm.fetch_all(self.out, date(2026, 12, day)), 0)
                self.assertEqual(sum("strMode" in u for u in calls), downloads)
        finally:
            fm.MIN_DIRECTORY = orig

    def test_one_market_down_keeps_its_old_quotes_and_date(self):
        self.stub({"20261207": json.dumps(TWSE_JSON).encode()})
        fm.fetch_all(self.out, date(2026, 12, 7))
        self.stub({"20261208": json.dumps(dict(TWSE_JSON, date="20261208")).encode()}, tpex=[])
        self.assertEqual(fm.fetch_all(self.out, date(2026, 12, 8)), 0)
        data = json.loads(self.out.read_text(encoding="utf-8"))
        self.assertEqual(data["dates"], {"上市": "2026-12-08", "上櫃": "2026-12-07"})
        self.assertEqual({s["c"]: s for s in data["stocks"]}["6488"]["p"], 533.0)

    def test_get_retries_a_cut_off_download(self):
        import http.client
        calls = []

        def flaky(url):
            calls.append(url)
            if len(calls) < 3:
                raise http.client.IncompleteRead(b"")
            return b"ok"
        orig, fm._get_once = fm._get_once, flaky
        try:
            self.assertEqual(self.orig[0]("https://x"), b"ok")
        finally:
            fm._get_once = orig

    def test_parse_isin_keeps_innovation_board_and_tdr(self):
        html = "<table>" + isin_header("創新板") + isin_row("2258　鴻華先進-創", "TW", "2023/11/20", "上市", "汽車工業", "E", "") \
            + isin_header("臺灣存託憑證(TDR)") + isin_row("9105　泰金寶-DR", "TW", "2003/09/22", "上市", "", "E", "") + "</table>"
        self.assertEqual([(r["c"], r["i"]) for r in parse_isin(html, "上市")], [("2258", "汽車工業"), ("9105", "存託憑證")])

    def test_empty_tpex_returns_1_and_writes_nothing(self):
        self.stub({"20261207": json.dumps(TWSE_JSON).encode()}, tpex=[])
        self.assertEqual(fm.fetch_all(self.out, date(2026, 12, 7)), 1)
        self.assertFalse(self.out.exists())


if __name__ == "__main__":
    unittest.main()
