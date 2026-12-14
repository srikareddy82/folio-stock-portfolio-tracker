"""Offline tests for the Yahoo snapshot, classification, calendar math and controls."""
import csv
from datetime import date
from io import StringIO
import json
from pathlib import Path
import unittest
from unittest.mock import patch
from streamlit.testing.v1 import AppTest

from accounts import decode
import market as m
from performance import as_rows, ranked, identifiers, csv_report, prepared_prices

ROOT = Path(__file__).resolve().parent


class MarketTests(unittest.TestCase):
    def test_rules_including_exact_boundaries(self):
        for pe, growth, index in (
            (14.99, 15, 0), (10, 14.999, 3), (15, 40, 3), (15.001, 30, 1),
            (24.99, 29.99, 3), (22.9, 39, 1), (25, 40, 3), (25.01, 30, 3),
            (25.001, 30.001, 2), (None, 42, 4), (0, 25, 4), (-3, 15, 4),
            (4, None, 4), (float("nan"), 99, 4),
        ):
            with self.subTest(pe=pe, growth=growth):
                self.assertEqual(m.classify(pe,growth), m.LABELS[index])

    def test_adjusted_close_and_calendar_boundaries(self):
        self.assertEqual(m.months_ago(date(2024, 5, 31),3), date(2024,2,29))
        self.assertEqual(m.months_ago(date(2024, 2, 29),12), date(2023,2,28))
        rec = {"prices":{"daily":{"2025-12-12":[10,8], "2025-12-15":[11,9], "2026-12-14":[12,12]}}}
        self.assertEqual(m.price_window(rec,"2026-12-14",12),("2025-12-12",50))
        self.assertIsNone(m.price_window(rec,"2026-12-14",36))
        self.assertIsNone(m.price_window(rec,"2026-12-14",3))
        self.assertIsNone(m.price_window(rec,"2026-12-15",12))

    def test_start_value_weighted_basket(self):
        def asset(c,a,end):
            return {"prices":{"currency":"USD","daily":{"2025-01-02":[c,a],"2026-01-02":[end,end]}}}
        records = {"A": asset(50,40,60),"B":asset(100,100,100),"C":asset(200,200,600)}
        _,basket,weights = m.curves(records,records,"2026-01-02","1Y",{"A":2,"B":1})
        self.assertEqual(weights,{"A":100,"B":100})
        self.assertEqual(list(basket.values()), [0,25])

    def test_matching_company_only(self):
        def block(t):
            quote = {"price":{"symbol":t,"quoteType":"EQUITY"},
                     "summaryDetail":{"trailingPE":{"raw":13 if t=="ABC" else 42}},
                     "financialData":{"revenueGrowth":{"raw":0.32}}}
            body = json.dumps({"quoteSummary":{"result":[quote]}})
            return '<script data-sveltekit-fetched data-url="/quoteSummary/'+t+'">'+json.dumps({"body":body})+'</script>'
        page = block("WRONG")+block("ABC")
        stats = m.parse_statistics("ABC",page)
        self.assertEqual((stats["pe"],stats["growth"]), (13,32))
        with self.assertRaises(ValueError):
            m.parse_statistics("OTHER",page)

    def test_unavailable_and_older_refresh(self):
        old = {"ABC":{"stats":{"quoted":"2026-01-03","price":100}}}
        with patch("market._get",side_effect=TimeoutError()):
            update = m.fetch_one("ABC")
        self.assertEqual(len(update["errors"]),2)
        self.assertEqual(m.merge(old,{"ABC":update})["ABC"]["stats"]["price"],100)
        late = {"ABC":{"stats":{"quoted":"2026-01-01","price":80}}}
        self.assertEqual(m.merge(old,late)["ABC"]["stats"]["price"],100)

    def test_snapshot_coverage_and_download(self):
        dataset = m.load_snapshot()
        portfolio = decode((ROOT/"sample_all_accounts.csv").read_bytes())
        self.assertEqual(set(dataset), {h.ticker for h in portfolio.stocks})
        self.assertEqual(set(identifiers(portfolio).values())-{""}, set(dataset))
        end = max(max(r["prices"]["daily"]) for r in dataset.values())
        rows = as_rows(dataset,end)
        for row in rows:
            self.assertIsNotNone(row.get("growth"))
            self.assertGreater(row["pe"], 0)
            for p in m.PERIODS:
                self.assertIsNotNone(row[p])
        download = list(csv.DictReader(StringIO(csv_report(rows,end).decode("utf-8-sig"))))
        self.assertEqual(len(download),7)
        self.assertTrue(all(x["QuarterEnd"] and x["5YReturnPct"] for x in download))

    def test_separate_rankings_and_missing_values(self):
        rows = [{"symbol":"A","pe":-1,"1Y":0},{"symbol":"B","pe":10,"1Y":10},
                {"symbol":"C","pe":19,"1Y":30},{"symbol":"D"}]
        self.assertEqual(ranked(rows,"pe")[0]["symbol"], "B")
        self.assertEqual(ranked(rows,"1Y")[0]["symbol"], "C")

    def test_price_updates_exclude_unavailable_quotes(self):
        book = decode(b"Ticker,Shares,AvgCost,Price\nA,2,1,10\nB,2,10,20\nC,2,15,15")
        usd = {"quoted":str(date.today()),"currency":"USD","price":50}
        records = {"A":{"stats":usd}, "B":{"stats":{**usd,"currency":"EUR"}},
                   "C":{"stats":usd,"errors":{"stats":"Unavailable"}}}
        self.assertEqual(prepared_prices(book,identifiers(book),records),{"A":50})
        self.assertEqual(book.stocks[0].price,10)

    def test_performance_controls_offline(self):
        with patch("performance.fetch_all", return_value=m.load_snapshot()):
            app = AppTest.from_file(str(ROOT/"app.py"),default_timeout=60)
            app.session_state["portfolio_tab"] = "Performance"
            app.run()
            self.assertFalse(app.exception)
            for p in m.PERIODS:
                app.segmented_control(key="market_period").set_value(p).run()
                self.assertFalse(app.exception)
                self.assertIn("Stock basket · "+p," ".join(h.value for h in app.html))
            app.selectbox(key="market_category").select("Growth").run()
            app.segmented_control(key="market_table").set_value("Returns").run()
            self.assertFalse(app.exception)
            self.assertIn("5Y"," ".join(h.value for h in app.html))


if __name__ == "__main__":
    unittest.main()
