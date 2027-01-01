import json
import re
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "scripts"))
sys.path.insert(0, str(HERE))

from build_site import DISCLAIMER, build_site, hit_rate, public_events, render_report  # noqa: E402
from facts_html import render_facts  # noqa: E402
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

    def test_edition_picker(self):
        def rep(day, edition):
            return dict(valid_report(), id=f"{day}-{edition}", date=day, edition=edition)
        mon_am, sat, fri_pm, fri_am = (rep("2026-12-07", "am"), rep("2026-12-05", "am"),
                                       rep("2026-12-04", "pm"), rep("2026-12-04", "am"))
        every = [mon_am, sat, fri_pm, fri_am]  # newest first

        def picker(report, home="index.html"):
            out = render_report(report, "archive/index.html", home_href=home, reports=every)
            self.assertLess(out.index('<nav class="picker"'), out.index("<h1>"))
            return out.split('<nav class="picker"')[1].split("</nav>")[0]

        home = picker(mon_am)
        self.assertIn("12/07（一）", home)
        self.assertIn('<a class="ed" aria-current="page" href="index.html">盤前版</a>', home)
        self.assertIn("盤後版<small>尚未發布</small>", home)
        self.assertIn('href="archive/2026-12-05-am.html" aria-label="前一天 12/05（六）"', home)
        self.assertNotIn("後一天", home)

        saturday = picker(sat, "../index.html")
        self.assertIn("盤後版<small>無</small>", saturday)
        self.assertIn('href="../archive/2026-12-04-pm.html" aria-label="前一天', saturday)  # the day's last edition
        self.assertIn('href="../index.html" aria-label="後一天', saturday)  # the newest edition is the home page

        friday = picker(fri_pm, "../index.html")
        self.assertIn('<a class="ed" href="../archive/2026-12-04-am.html">盤前版</a>', friday)
        self.assertIn('aria-current="page" href="../archive/2026-12-04-pm.html">盤後版</a>', friday)
        self.assertNotIn("前一天", friday)

        every[:] = [sat, fri_pm, fri_am]
        self.assertIn("盤後版<small>無</small>", picker(sat))  # Saturday has no 盤後版 to wait for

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
        cal = re.findall(r"table\.cal[^{]*\{[^}]*\}", out)
        self.assertTrue(cal)
        self.assertNotIn("white-space:nowrap", "".join(cal))


    def test_headline_drops_edition_and_splits(self):
        r = valid_report()
        r["headline"] = "盤後版：台股重挫；今晚看 PCE"
        out = render_report(r, "archive/index.html")
        self.assertIn("<h1>台股重挫</h1>", out)
        self.assertIn('<p class="lead">今晚看 PCE</p>', out)
        r["headline"] = "週一盤前版：台股有望續攻"
        self.assertIn("<h1>台股有望續攻</h1>", render_report(r, "archive/index.html"))

    def test_market_hides_missing_values_and_moves_note(self):
        r = valid_report()
        r["market"] = [{"name": "櫃買指數（點數未查到）", "value": "未取得", "change_pct": -4.6},
                       {"name": "加權指數（12/23 收）", "value": "37,271.13", "change_pct": -3.61}]
        out = render_report(r, "archive/index.html")
        self.assertNotIn("未取得", out)
        self.assertIn('<div class="n">加權指數</div>', out)
        self.assertIn('<div class="note">12/23 收</div>', out)

    def test_calendar_drops_bookkeeping(self):
        items = [{"date": "2026-12-24", "event": "美股提前收盤；2449（12/17）1w 預判到期"},
                 {"date": "2026-12-28", "event": "2308（2026-12-21-pm）1w 預判到期"}]
        self.assertEqual(public_events(items), [{"date": "2026-12-24", "event": "美股提前收盤"}])

    def test_category_chips(self):
        r = valid_report()
        self.assertNotIn('class="cats"', render_report(r, "archive/index.html"))
        r["news"][0]["category"], r["news"][1]["category"] = "金融", "科技"
        out = render_report(r, "archive/index.html")
        self.assertIn('data-cat="金融">金融 1</button>', out)
        self.assertIn('<article class="card news" data-cat="科技">', out)

    def test_hit_rate(self):
        self.assertEqual(hit_rate([{"status": "pending"}]), "")
        rows = [{"status": s} for s in ("correct", "correct", "correct", "wrong", "unclear")]
        self.assertIn("看對 3 次、看錯 1 次（命中率 75%）", hit_rate(rows))

    def test_facts_escape_names_and_survive_missing_parts(self):
        self.assertEqual(render_facts({}), "")
        out = render_facts({"movers": {"date": "2026-12-23", "up": [{"c": "1111", "n": "<b>x", "i": "", "p": 1, "pct": 9.9}]}})
        self.assertIn("&lt;b&gt;x", out)
        self.assertIn("強勢股（12/23）", out)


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
        older = (self.out / "archive" / "2026-12-08-am.html").read_text(encoding="utf-8")
        self.assertIn('href="../archive/2026-12-08-pm.html">12/08 盤後版 →', older)
        self.assertIn('class="search"', listing)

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
