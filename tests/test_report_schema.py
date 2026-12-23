import copy
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

from report_schema import CATEGORIES, validate_report  # noqa: E402


def news_item(i=0, time="2026-12-08T06:10:00+08:00", importance=4):
    return {
        "time": time,
        "title": f"新聞標題 {i}",
        "source": "Reuters",
        "url": f"https://example.com/n{i}",
        "impact": "bullish",
        "importance": importance,
        "tickers": [{"code": "2330", "name": "台積電", "market": "TW"}],
        "why": "AI 需求強勁",
    }


def varied_news(n):
    """n items that pass the variety checks: categories rotate and no stock repeats."""
    return [dict(news_item(i), category=CATEGORIES[i % len(CATEGORIES)],
                 tickers=[{"code": str(1000 + i), "name": "股", "market": "TW"}]) for i in range(n)]


def valid_report(n_news=16):
    return {
        "id": "2026-12-08-am",
        "edition": "am",
        "date": "2026-12-08",
        "generated_at": "2026-12-08T07:42:00+08:00",
        "window_start": "2026-12-07T15:05:00+08:00",
        "headline": "AI 需求帶動半導體走強",
        "news": [news_item(i) for i in range(n_news)],
        "market": [{"name": "加權指數", "value": "23,456", "change_pct": -0.52}],
        "stocks": [{"code": "NVDA", "name": "輝達", "market": "US", "note": "財測優於預期"}],
        "themes": [{"title": "AI 伺服器", "body": "供應鏈持續受惠"}],
        "outlook": ["關注台積電開盤表現"],
        "predictions": [{"target": "2330", "direction": "up", "horizon": "1d", "reason": "ADR 上漲"}],
        "review": [{"target": "2317", "direction": "up", "result": "correct", "note": "收漲 1.2%"}],
        "calendar": [{"date": "2026-12-10", "event": "美國 CPI"}],
    }


class ValidateReportTest(unittest.TestCase):
    def test_valid_report_has_no_errors(self):
        errors, warnings = validate_report(dict(valid_report(), news=varied_news(16)))
        self.assertEqual(errors, [])
        self.assertEqual(warnings, [])

    def test_rejects_news_without_url(self):
        r = valid_report()
        del r["news"][0]["url"]
        errors, _ = validate_report(r)
        self.assertTrue(any("news[0].url" in e for e in errors), errors)

    def test_rejects_stale_news(self):
        r = valid_report()
        r["news"][0]["time"] = "2026-12-07T14:05:00+08:00"
        errors, _ = validate_report(r)
        self.assertTrue(any("news[0]" in e and "window_start" in e for e in errors), errors)

    def test_rejects_bad_enums(self):
        r = valid_report()
        r["news"][0]["impact"] = "up"
        r["edition"] = "noon"
        r["id"] = "2026-12-08-noon"
        r["news"][1]["importance"] = 6
        errors, _ = validate_report(r)
        self.assertEqual(len(errors), 3, errors)

    def test_rejects_id_mismatch(self):
        r = valid_report()
        r["id"] = "2026-12-09-am"
        errors, _ = validate_report(r)
        self.assertTrue(any(e.startswith("id") for e in errors), errors)

    def test_news_count_warning(self):
        errors, warnings = validate_report(dict(valid_report(), news=varied_news(3)))
        self.assertEqual(errors, [])
        self.assertTrue(any("3 items, expected" in w for w in warnings), warnings)

    def test_rejects_missing_top_level_key(self):
        r = valid_report()
        del r["headline"]
        errors, _ = validate_report(r)
        self.assertTrue(any("headline" in e for e in errors), errors)

    def test_does_not_mutate_input(self):
        r = valid_report()
        before = copy.deepcopy(r)
        validate_report(r)
        self.assertEqual(r, before)

    def test_rejects_bad_date_format(self):
        r = valid_report()
        r["date"] = "../../evil"
        r["id"] = "../../evil-am"
        errors, _ = validate_report(r)
        self.assertTrue(any(e.startswith("date") for e in errors), errors)

    def test_rejects_news_after_generated_at(self):
        r = valid_report()
        r["news"][0]["time"] = "2026-12-08T09:00:00+08:00"
        errors, _ = validate_report(r)
        self.assertTrue(any("news[0]" in e and "generated_at" in e for e in errors), errors)

    def test_rejects_prediction_missing_direction(self):
        r = valid_report()
        del r["predictions"][0]["direction"]
        del r["review"][0]["result"]
        errors, _ = validate_report(r)
        self.assertTrue(any("predictions[0].direction" in e for e in errors), errors)
        self.assertTrue(any("review[0].result" in e for e in errors), errors)

    def test_rejects_numeric_market_value(self):
        r = valid_report()
        r["market"][0]["value"] = 23456
        errors, _ = validate_report(r)
        self.assertTrue(any("market[0].value" in e for e in errors), errors)

    def test_bad_category_is_an_error(self):
        r = valid_report()
        r["news"][0]["category"] = "八卦"
        self.assertTrue(any("category" in x for x in validate_report(r)[0]))

    def test_variety_warnings(self):
        r = dict(valid_report(), news=varied_news(15))
        self.assertEqual(validate_report(r), ([], []))
        for n in r["news"]:
            n["category"] = "科技"
            n["tickers"] = [{"code": "2330", "name": "台積電", "market": "TW"}]
        text = " ".join(validate_report(r)[1])
        self.assertIn("only 1 categories", text)
        self.assertIn("2330 is in 15 of 15", text)


if __name__ == "__main__":
    unittest.main()
