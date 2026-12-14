"""CSV import, validation and portfolio math. No network or UI dependencies."""

import csv
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from io import StringIO
import re

FIELDS = ("Ticker", "Company", "Sector", "Shares", "AvgCost", "Price")
REQUIRED = ("Ticker", "Shares", "AvgCost", "Price")
MAX_HOLDINGS = 250


@dataclass(frozen=True)
class Holding:
    ticker: str
    company: str
    sector: str
    shares: Decimal
    avg_cost: Decimal
    price: Decimal

    @property
    def cost(self):
        return self.shares * self.avg_cost

    @property
    def value(self):
        return self.shares * self.price

    @property
    def gain(self):
        return self.value - self.cost

    @property
    def change(self):
        return 100 * (self.price - self.avg_cost) / self.avg_cost

    def row(self):
        return dict(zip(FIELDS, (
            self.ticker, self.company, self.sector,
            format(self.shares, "f"), format(self.avg_cost, "f"), format(self.price, "f"),
        )))


def number(text, name, line):
    """Use decimals for calculations. Zero is valid only for the latest price."""
    minimum = "zero or more" if name == "Price" else "greater than zero"
    try:
        value = Decimal(text)
    except InvalidOperation:
        value = Decimal("NaN")
    if (not value.is_finite() or value < 0 or (not value and name != "Price")
            or not re.fullmatch(r"(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)", text)):
        raise ValueError(f"Row {line} — {name} must be a number {minimum}. Use plain digits and a decimal point.")
    if value >= 1_000_000_000 or value.as_tuple().exponent < -8:
        raise ValueError(f"Row {line} — use fewer than 10 whole digits and up to 8 decimal places for {name}.")
    return value


def validate(rows):
    holdings = []
    seen = set()
    for line, row in enumerate(rows, 2):
        if None in row:
            raise ValueError(f"Row {line} — extra columns. Check the commas and quote any company names containing commas.")
        cells = {key: str(row.get(key) or "").strip() for key in FIELDS}
        if not any(cells.values()):
            continue
        ticker = cells["Ticker"].upper()
        if not re.fullmatch(r"[A-Z0-9][A-Z0-9.\-]{0,14}", ticker):
            raise ValueError(f"Row {line} — enter a ticker such as AAPL or BRK.B.")
        if ticker in seen:
            raise ValueError(f"Row {line} — {ticker} appears twice. Combine its shares and use the weighted average cost.")
        seen.add(ticker)
        for key in ("Company", "Sector"):
            label = cells[key]
            if len(label) > 70 or label.startswith(("=", "+", "-", "@")) or not all(c.isprintable() for c in label):
                raise ValueError(f"Row {line} — use a short, plain text {key} without formulas or line breaks.")
        holdings.append(Holding(ticker, cells["Company"], cells["Sector"] or "Other",
                                *(number(cells[key], key, line) for key in REQUIRED[1:])))
        if len(holdings) > MAX_HOLDINGS:
            raise ValueError(f"Use no more than {MAX_HOLDINGS} different tickers.")
    if not holdings:
        raise ValueError("Add at least one holding before saving.")
    return holdings


def read_csv(data: bytes):
    try:
        reader = csv.DictReader(StringIO(data.decode("utf-8-sig"), newline=""), strict=True)
        names = {name.lower(): name for name in FIELDS}
        headers = [names.get(h.strip().lower(), h.strip()) for h in reader.fieldnames or []]
        if len(headers) != len(set(headers)):
            raise ValueError("Each column header must appear only once.")
        missing = [key for key in REQUIRED if key not in headers]
        if missing:
            raise ValueError("Missing columns — " + ", ".join(missing) + ". Check the sample CSV for the format.")
        reader.fieldnames = headers
        return validate(reader)
    except (UnicodeDecodeError, csv.Error) as exc:
        raise ValueError("Save the file as a UTF-8, comma-separated CSV and try again.") from exc


def write_csv(holdings):
    output = StringIO(newline="")
    writer = csv.DictWriter(output, fieldnames=FIELDS)
    writer.writeheader()
    writer.writerows(h.row() for h in holdings)
    return output.getvalue().encode("utf-8-sig")


def totals(holdings):
    cost = sum(h.cost for h in holdings)
    value = sum(h.value for h in holdings)
    gain = value - cost
    return cost, value, gain, 100 * gain / cost
