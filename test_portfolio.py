"""Run from this folder with uv run --locked python -m unittest -v."""

from decimal import Decimal
from pathlib import Path
import unittest

from portfolio import read_csv, totals, write_csv
from views import allocation, performance, table

SAMPLE = Path(__file__).with_name("sample_portfolio.csv").read_bytes()
HEADER = b"Ticker,Shares,AvgCost,Price\n"


class PortfolioTests(unittest.TestCase):
    def test_sample(self):
        portfolio = read_csv(SAMPLE)
        cost, value, gain, percent = totals(portfolio)
        self.assertEqual(len(portfolio), 7)
        self.assertEqual(cost, Decimal("30445.25"))
        self.assertEqual(value, Decimal("34456.75"))
        self.assertEqual(gain, Decimal("4011.50"))
        self.assertEqual(round(percent, 2), Decimal("13.18"))

    def test_weighted_return(self):
        holdings = read_csv(HEADER + b"A,1,10,20\nB,9,10,5")
        self.assertEqual(totals(holdings), (100, 65, -35, -35))

    def test_round_trip_and_fractions(self):
        holdings = read_csv(HEADER + b"brk.b,2.5,8.4,6\n")
        self.assertEqual(holdings[0].ticker, "BRK.B")
        self.assertEqual(holdings[0].gain, -6)
        self.assertEqual(read_csv(write_csv(holdings)), holdings)
        self.assertEqual(read_csv(write_csv(read_csv(SAMPLE))), read_csv(SAMPLE))

    def test_invalid_csv(self):
        for data in (b"", b"ticker\nX", HEADER, HEADER+b"X,0,1,1",
                     HEADER+b"X,1,0,1", HEADER+b"X,1,1,-2", HEADER+b"X,1,NaN,5",
                     HEADER+b"X,1,1,inf", HEADER+b"X,1,10,5\nx,1,10,5", HEADER+b"X,1,2,3,4",
                     HEADER+b"=TEST,1,10,4", b"Ticker,Shares,AvgCost,Price,Sector\nX,1,2,3,=TEST"):
            with self.subTest(data=data), self.assertRaises(ValueError):
                read_csv(data)

    def test_zero_prices(self):
        holdings = read_csv(HEADER + b"A,2,10,0\nB,1,5,0")
        self.assertEqual(totals(holdings), (25, 0, -25, -100))
        self.assertIn("unavailable", allocation(holdings, "Stock"))
        self.assertIn("100.00%", performance(holdings, "Return %"))
        self.assertIn("—", table(holdings, "Ticker"))

    def test_flat_prices(self):
        holdings = read_csv(HEADER + b"A,1,10,10")
        self.assertIn("0.00%", performance(holdings, "Return %"))

    def test_optional_text_is_escaped(self):
        holdings = read_csv(b'Ticker,Company,Sector,Shares,AvgCost,Price\nA,"<b>, Inc.",A&B,1,1,2')
        self.assertIn("&lt;b&gt;", table(holdings, "Ticker"))
        self.assertIn("A&amp;B", allocation(holdings, "Sector"))
        self.assertEqual(read_csv(write_csv(holdings)), holdings)


if __name__ == "__main__":
    unittest.main()
