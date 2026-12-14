"""Multi-account CSVs and scenario arithmetic. All input and results use USD."""

import csv
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal as D
from io import StringIO
import re

from portfolio import FIELDS, Holding, MAX_HOLDINGS, number, read_csv, validate

SECTIONS = ("Stocks", "401(k)", "Commodities", "Options")
CONTRACT_FIELDS = ("Ticker", "OptionType", "Expiry", "Strike", "Contracts", "Multiplier", "Premium", "Mark")
SETTINGS = ("Cash", "Debt", "MaintenancePct", "APR", "EmployeeMonthly", "EmployerMonthly")
COLUMNS = ("Section", *FIELDS, *CONTRACT_FIELDS[1:], "InMargin", *SETTINGS)
ZERO = D(0)


@dataclass(frozen=True)
class Contract:
    ticker: str
    kind: str
    expiry: date
    strike: D
    contracts: int
    multiplier: int
    premium: D
    mark: D

    @property
    def size(self):
        return self.contracts * self.multiplier

    @property
    def cost(self):
        return self.premium * self.size

    @property
    def value(self):
        return self.mark * self.size

    @property
    def gain(self):
        return self.value - self.cost

    @property
    def breakeven(self):
        return self.strike + self.premium if self.kind == "Call" else self.strike - self.premium

    @property
    def label(self):
        return f"{self.ticker} · {self.kind} · \u0024{self.strike:f} · {self.expiry}"

    def profit_at_expiry(self, spot):
        intrinsic = spot - self.strike if self.kind == "Call" else self.strike - spot
        return (max(ZERO, intrinsic) - self.premium) * self.size

    def row(self):
        return dict(zip(CONTRACT_FIELDS, (self.ticker, self.kind, str(self.expiry), f"{self.strike:f}",
                        str(self.contracts), str(self.multiplier), f"{self.premium:f}", f"{self.mark:f}")))


def contracts_from(rows):
    positions = []
    seen = set()
    for line, row in enumerate(rows, 2):
        cells = {k: str(row.get(k, "")).strip() for k in CONTRACT_FIELDS}
        if not any(cells.values()):
            continue
        ticker = cells["Ticker"].upper()
        kind = cells["OptionType"].title()
        if not re.fullmatch(r"[A-Z0-9][A-Z0-9.\-]{0,14}", ticker) or kind not in ("Call", "Put"):
            raise ValueError(f"Option row {line} — enter an underlying ticker and choose Call or Put.")
        try:
            expiry = date.fromisoformat(cells["Expiry"])
        except ValueError:
            raise ValueError(f"Option row {line} — enter the expiration date as YYYY-MM-DD.") from None
        strike = number(cells["Strike"], "Strike", line)
        key = ticker, kind, expiry, strike
        if key in seen:
            raise ValueError(f"Option row {line} — combine matching contracts into one row.")
        seen.add(key)
        qty = number(cells["Contracts"], "Contracts", line)
        mult = number(cells["Multiplier"] or "100", "Multiplier", line)
        if qty % 1 or mult % 1:
            raise ValueError(f"Option row {line} — contracts and multiplier must be positive whole numbers.")
        positions.append(Contract(ticker, kind, expiry, strike, int(qty), int(mult),
                         number(cells["Premium"], "Premium", line), number(cells["Mark"], "Price", line)))
        if len(positions) > MAX_HOLDINGS:
            raise ValueError("Maximum 250 option positions.")
    return positions


@dataclass(frozen=True)
class Settings:
    cash: D = ZERO
    debt: D = ZERO
    maintenance: D = D("30")
    apr: D = ZERO
    employee: D = ZERO
    employer: D = ZERO
    pledged: tuple = ()

    def row(self):
        values = self.cash, self.debt, self.maintenance, self.apr, self.employee, self.employer
        return {k: f"{v:f}" for k, v in zip(SETTINGS, values)}


@dataclass
class Book:
    stocks: list[Holding] = field(default_factory=list)
    funds: list[Holding] = field(default_factory=list)
    goods: list[Holding] = field(default_factory=list)
    options: list[Contract] = field(default_factory=list)
    settings: Settings = field(default_factory=Settings)

    @property
    def sections(self):
        return dict(zip(SECTIONS, (self.stocks, self.funds, self.goods, self.options)))

    @property
    def values(self):
        return {name: sum((h.value for h in holdings), ZERO) for name, holdings in self.sections.items()}

    @property
    def assets(self):
        return sum(self.values.values()) + self.settings.cash

    @property
    def equity(self):
        return self.assets - self.settings.debt

    @property
    def gain(self):
        return sum((h.gain for holdings in self.sections.values() for h in holdings), ZERO)

    @property
    def collateral(self):
        return sum((h.value for h in self.stocks if h.ticker in self.settings.pledged), ZERO)


def validate_settings(settings):
    if not (0 <= settings.maintenance <= 100 and 0 <= settings.apr <= 100):
        raise ValueError("Maintenance and annual interest must be between 0% and 100%.")
    if any(n < 0 or n >= 1_000_000_000 for n in (settings.cash, settings.debt, settings.employee, settings.employer)):
        raise ValueError("Balances and contributions must be nonnegative and under one billion USD.")


def encode(book):
    buffer = StringIO(newline="")
    writer = csv.DictWriter(buffer, fieldnames=COLUMNS)
    writer.writeheader()
    for name, holdings in book.sections.items():
        for item in holdings:
            row = item.row()
            if name == "Stocks":
                row["InMargin"] = "yes" if item.ticker in book.settings.pledged else "no"
            writer.writerow({"Section": name, **row})
    writer.writerow({"Section": "Settings", **book.settings.row()})
    return buffer.getvalue().encode("utf-8-sig")


def decode(data):
    """Legacy stock files load as a fresh account, with no demo assets or borrowing."""
    try:
        source = csv.DictReader(StringIO(data.decode("utf-8-sig"), newline=""), strict=True)
        mapping = {k.lower(): k for k in COLUMNS}
        headers = [mapping.get(h.strip().lower(), h.strip()) for h in source.fieldnames or []]
        if "Section" not in headers:
            return Book(stocks=read_csv(data))
        if len(set(headers)) != len(headers):
            raise ValueError("Each column header must appear once.")
        source.fieldnames = headers
        aliases = {name.lower(): name for name in (*SECTIONS, "Settings")}
        groups = {name: [] for name in SECTIONS}
        pledged = []
        settings_row = None
        for line, raw in enumerate(source, 2):
            if None in raw:
                raise ValueError(f"Row {line} — extra columns. Check for unquoted commas.")
            row = {k: (v or "").strip() for k, v in raw.items()}
            if not any(row.values()):
                continue
            name = aliases.get(row.get("Section", "").lower())
            if not name:
                raise ValueError(f"Row {line} — Section must be Stocks, 401(k), Commodities, Options or Settings.")
            if name == "Settings":
                if settings_row is not None:
                    raise ValueError("Use just one Settings row.")
                settings_row = row
                continue
            if not row.get("Ticker"):
                raise ValueError(f"Row {line} — add a ticker or fund identifier.")
            flag = row.get("InMargin", "").lower()
            if flag not in ("", "no", "yes"):
                raise ValueError(f"Row {line} — InMargin must be yes, no or blank.")
            if flag == "yes":
                if name != "Stocks":
                    raise ValueError("Only stocks can be counted as margin collateral in this model.")
                pledged.append(row["Ticker"].upper())
            groups[name].append(row)
        if settings_row is None and not any(groups.values()):
            raise ValueError("No portfolio rows found.")
        settings_row = settings_row or {}
        defaults = Settings().row()
        settings = Settings(*(number(settings_row.get(k) or defaults[k], "Price", "Settings")
                              for k in SETTINGS), tuple(pledged))
        validate_settings(settings)
        sections = []
        for name, rows in groups.items():
            try:
                sections.append(contracts_from(rows) if name == "Options" else (validate(rows) if rows else []))
            except ValueError as exc:
                raise ValueError(f"{name} — {exc}") from exc
        return Book(*sections, settings)
    except (UnicodeDecodeError, csv.Error) as exc:
        raise ValueError("Choose a comma-separated UTF-8 CSV.") from exc


@dataclass(frozen=True)
class Margin:
    securities: D
    equity: D
    required: D
    cushion: D
    leverage: D | None
    boundary: D | None
    yearly_interest: D


def margin(book, stock_move=0):
    """One long-stock account with a fixed loan and a flat maintenance rate."""
    s = book.settings
    securities = book.collateral * (100 + D(stock_move)) / 100
    equity = securities + s.cash - s.debt
    required = securities * s.maintenance / 100
    leverage = securities / equity if equity > 0 else None
    boundary = None
    if s.debt > s.cash and s.maintenance < 100:
        boundary = (s.debt - s.cash) * 100 / (100 - s.maintenance)
    return Margin(securities, equity, required, equity - required, leverage, boundary, s.debt * s.apr / 100)


def stress(book, moves):
    """Reprice each section once. Margin collateral is a subset of Stocks."""
    changes = {k: value * D(moves[k]) / 100 for k, value in book.values.items()}
    return changes, book.equity + sum(changes.values()), margin(book, moves["Stocks"])
