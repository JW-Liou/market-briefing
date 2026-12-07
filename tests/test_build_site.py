import json
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "scripts"))
sys.path.insert(0, str(HERE))

from build_site import DISCLAIMER, build_site, render_report  # noqa: E402
from test_report_schema import news_item, valid_report  # noqa: E402


class RenderReportTest(unittest.TestCase):
    def test_render_escapes_html(self):
        r = valid_report()
        r["news"][0]["title"] = 'A<b>&"x"'
        out = render_report(r, "archive/index.html")
        self.assertIn("A&lt;b&gt;&amp;", out)
        self.assertNotIn("A<b>", out)

    def test_render_has_search_form(self):
        out = render_report(valid_report(), "archive/index.html")
        self.assertIn('<form class="search" action="stock.html"', out)
        self.assertIn('name="q"', out)
        archived = render_report(valid_report(), "index.html", home_href="../index.html")
        self.assertIn('action="../stock.html"', archived)

    def test_ticker_chip_links_stock_page(self):
        out = render_report(valid_report(), "archive/index.html")
        self.assertIn('<a class="tk" href="stock.html?code=2330">', out)
        archived = render_report(valid_report(), "index.html", home_href="../index.html")
        self.assertIn('href="../stock.html?code=2330"', archived)

    def test_render_empty_news(self):
        r = valid_report()
        r["news"] = []
        self.assertIn("本期無重大新聞", render_report(r, "archive/index.html"))

    def test_render_sorts_news(self):
        r = valid_report()
        r["news"] = [
            news_item(1, time="2026-12-08T05:00:00+08:00", importance=3),
            news_item(2, time="2026-12-08T04:00:00+08:00", importance=5),
            news_item(3, time="2026-12-08T06:00:00+08:00", importance=5),
        ]
        out = render_report(r, "archive/index.html")
        pos = [out.index(f"新聞標題 {i}") for i in (3, 2, 1)]
        self.assertEqual(pos, sorted(pos))

    def test_render_mobile_meta(self):
        out = render_report(valid_report(), "archive/index.html")
        self.assertIn('name="viewport"', out)
        self.assertIn("overflow-wrap:anywhere", out)

    def test_render_has_disclaimer(self):
        self.assertEqual(DISCLAIMER, "本報告由 AI 自動整理，僅供參考，不構成投資建議。")
        self.assertIn(DISCLAIMER, render_report(valid_report(), "archive/index.html"))

    def test_calendar_date_can_wrap(self):
        out = render_report(valid_report(), "archive/index.html")
        self.assertNotIn("white-space:nowrap", out)


def write_report(d: Path, report: dict):
    (d / f"{report['id']}.json").write_text(json.dumps(report, ensure_ascii=False), encoding="utf-8")


class BuildSiteTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.reports = Path(self.tmp.name) / "reports"
        self.out = Path(self.tmp.name) / "docs"
        self.reports.mkdir()

    def tearDown(self):
        self.tmp.cleanup()

    def test_build_site_outputs(self):
        old = valid_report()
        new = valid_report()
        new.update(id="2026-12-08-pm", edition="pm", generated_at="2026-12-08T15:05:00+08:00",
                   window_start="2026-12-08T07:42:00+08:00", headline="收盤新主軸")
        for n in new["news"]:
            n["time"] = "2026-12-08T13:00:00+08:00"
        write_report(self.reports, old)
        write_report(self.reports, new)

        ids = build_site(self.reports, self.out)

        self.assertEqual(ids, ["2026-12-08-pm", "2026-12-08-am"])
        self.assertIn("收盤新主軸", (self.out / "index.html").read_text(encoding="utf-8"))
        self.assertTrue((self.out / "archive" / "2026-12-08-am.html").exists())
        self.assertTrue((self.out / "archive" / "2026-12-08-pm.html").exists())
        listing = (self.out / "archive" / "index.html").read_text(encoding="utf-8")
        self.assertLess(listing.index("2026-12-08-pm"), listing.index("2026-12-08-am"))
        self.assertTrue((self.out / ".nojekyll").exists())

    def test_build_raises_on_invalid_report(self):
        write_report(self.reports, valid_report())
        bad = valid_report()
        bad["id"] = "2026-12-08-pm"
        bad["edition"] = "pm"
        del bad["news"][0]["url"]
        write_report(self.reports, bad)

        with self.assertRaises(ValueError) as ctx:
            build_site(self.reports, self.out)
        self.assertIn("2026-12-08-pm.json", str(ctx.exception))
        self.assertIn("news[0].url", str(ctx.exception))
        self.assertFalse(self.out.exists())

    def test_build_rejects_filename_id_mismatch(self):
        r = valid_report()
        (self.reports / "other-name.json").write_text(json.dumps(r, ensure_ascii=False), encoding="utf-8")
        with self.assertRaises(ValueError) as ctx:
            build_site(self.reports, self.out)
        self.assertIn("other-name.json", str(ctx.exception))
        self.assertFalse(self.out.exists())

    def test_build_rejects_overlapping_window(self):
        write_report(self.reports, valid_report())
        new = valid_report()
        new.update(id="2026-12-08-pm", edition="pm", generated_at="2026-12-08T15:05:00+08:00",
                   window_start="2026-12-08T07:00:00+08:00")
        for n in new["news"]:
            n["time"] = "2026-12-08T13:00:00+08:00"
        write_report(self.reports, new)
        with self.assertRaises(ValueError) as ctx:
            build_site(self.reports, self.out)
        self.assertIn("2026-12-08-pm.json", str(ctx.exception))
        self.assertIn("window_start", str(ctx.exception))
        self.assertFalse(self.out.exists())

    def test_build_names_file_on_bad_encoding(self):
        (self.reports / "2026-12-08-am.json").write_bytes(bytes([0xFF, 0xFE, 0x00, 0x62]))
        with self.assertRaises(ValueError) as ctx:
            build_site(self.reports, self.out)
        self.assertIn("2026-12-08-am.json", str(ctx.exception))


if __name__ == "__main__":
    unittest.main()
