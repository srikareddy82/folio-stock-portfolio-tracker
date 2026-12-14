"""Checks for the extended tracker. No network calls or real account data."""
from dataclasses import replace
from decimal import Decimal as D
from pathlib import Path
import unittest

from accounts import Book, Settings, SECTIONS, contracts_from, decode, encode, margin, stress
from test_app import launch, click

SAMPLE = Path(__file__).with_name("sample_all_accounts.csv").read_bytes()


class AccountTests(unittest.TestCase):
    def setUp(self):
        self.book = decode(SAMPLE)

    def test_combined_totals_and_round_trip(self):
        b = self.book
        self.assertEqual(b.values["401(k)"], 31345)
        self.assertEqual(b.values["Commodities"], 4640)
        self.assertEqual(b.values["Options"], 1220)
        self.assertEqual(b.assets, D("72861.75"))
        self.assertEqual(b.equity, D("64361.75"))
        self.assertEqual(b.gain, D("8696.50"))
        self.assertEqual(decode(encode(b)), b)
        self.assertEqual(decode(encode(Book())), Book())

    def test_stock_file_does_not_inherit_sample_assets_or_debt(self):
        b = decode(b"Ticker,Shares,AvgCost,Price\nTEST,3,10,20")
        self.assertEqual(b.equity, 60)
        self.assertEqual(b.settings, Settings())
        self.assertFalse(b.options or b.funds or b.goods)

    def test_sec_margin_illustration(self):
        # Investor.gov, Understanding Margin Accounts, example with a 40% requirement.
        book = decode(b"Ticker,Shares,AvgCost,Price\nTEST,100,160,160")
        book.settings = Settings(debt=D(8000), maintenance=D(40), pledged=("TEST",))
        self.assertEqual(margin(book).leverage, 2)
        result = margin(book, -25)
        self.assertEqual((result.securities, result.equity, result.required, result.cushion), (12000, 4000, 4800, -800))
        self.assertEqual(result.leverage, 3)
        self.assertIsNone(margin(book, -50).leverage)
        self.assertLess(margin(book, -90).equity, 0)

    def test_collateral_is_separate(self):
        b = self.book
        self.assertEqual(b.collateral, D("25151.75"))
        m = margin(b)
        self.assertEqual(m.equity, D("17851.75"))
        self.assertEqual(m.cushion, D("9048.6375"))
        self.assertEqual(m.yearly_interest, D("722.50"))
        self.assertEqual(m.boundary.quantize(D("0.01")), D("11230.77"))
        alternative = replace(b, funds=[], goods=[], options=[])
        self.assertEqual(margin(alternative), m)
        alternative.settings = replace(b.settings, maintenance=D(100))
        self.assertIsNone(margin(alternative).boundary)
        self.assertEqual(margin(alternative).cushion, -7300)

    def test_contract_math(self):
        call, put = self.book.options
        self.assertEqual((call.cost, call.value, call.breakeven), (525, 640, D("445.25")))
        self.assertEqual((put.cost, put.value, put.breakeven), (760, 580, D("196.20")))
        self.assertEqual(call.profit_at_expiry(450), 475)
        self.assertEqual(put.profit_at_expiry(190), 1240)
        for item in (call, put):
            self.assertEqual(item.profit_at_expiry(item.breakeven), 0)
            self.assertEqual(item.profit_at_expiry(item.strike), -item.cost)

    def test_bad_contracts_and_inputs(self):
        row = self.book.options[0].row()
        for key, value in [("Contracts", "1.2"), ("Multiplier", "-10"), ("OptionType", "Short"),
                           ("Expiry", "2027-02-30"), ("Mark", "-1"), ("Premium", "NaN")]:
            with self.subTest(key=key), self.assertRaises(ValueError):
                contracts_from([{**row, key: value}])
        with self.assertRaises(ValueError):
            contracts_from([row, row])
        for bad in [b"Section,Ticker,InMargin\n401(k),A,yes", b"Section,MaintenancePct\nSettings,105",
                    b"Section,Debt\nSettings,-45", b"Section,APR\nSettings,1\nSettings,3"]:
            with self.assertRaises(ValueError):
                decode(bad)

    def test_stress_has_no_double_counting(self):
        b = self.book
        before = encode(b)
        changes, equity, account = stress(b, dict(zip(SECTIONS, (-20,-10,-15,-100))))
        self.assertEqual(changes["Options"], -1220)
        self.assertEqual(equity, D("52419.90"))
        self.assertEqual(account.cushion, D("5778.91"))
        self.assertEqual(stress(b, dict.fromkeys(SECTIONS, 0))[1], b.equity)
        self.assertEqual(stress(b, dict.fromkeys(SECTIONS, -100))[1], -7300)
        self.assertEqual(encode(b), before)


class AccountUITests(unittest.TestCase):
    def test_new_account_and_reimport(self):
        app = launch()
        self.assertEqual(len(app.tabs), 8)
        click(app, "New portfolio")
        click(app, "Start empty")
        self.assertFalse(app.exception)
        self.assertEqual(app.session_state["book"].equity, 0)
        click(app, "Import CSV")
        app.file_uploader[0].upload("multi.csv", SAMPLE, "text/csv").run()
        click(app, "Use this CSV")
        self.assertFalse(app.exception)
        self.assertEqual(app.session_state["book"].equity, D("64361.75"))

    def test_margin_change_and_risk(self):
        app = launch()
        click(app, "Edit margin account")
        next(x for x in app.number_input if x.label.startswith("Outstanding")).set_value(19000.0)
        click(app, "Save margin settings")
        self.assertFalse(app.exception)
        self.assertIn("Below maintenance", "".join(h.value for h in app.html))
        self.assertTrue(any("4,721.09" in w.value for w in app.warning))
        app.slider(key="stress_0").set_value(-100).run()
        self.assertTrue(any("17,800.00" in w.value for w in app.warning))
        self.assertEqual(app.session_state["book"].collateral, D("25151.75"))

    def test_contributions_do_not_inflate_balance(self):
        app = launch()
        click(app, "Contributions")
        next(x for x in app.number_input if x.label.startswith("Your monthly")).set_value(900.0)
        click(app, "Save contributions")
        self.assertFalse(app.exception)
        self.assertIn("$13,800.00", "".join(h.value for h in app.html))
        self.assertEqual(app.session_state["book"].equity, D("64361.75"))


if __name__ == "__main__":
    unittest.main()
