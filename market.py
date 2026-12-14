"""Retrieve public Yahoo Finance statistics and daily prices, without sending balances."""

from calendar import monthrange
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date, datetime, timedelta, timezone
import gzip
import json
import math
from pathlib import Path
import re
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, quote
from urllib.request import Request, urlopen

PERIODS = {"3M": 3, "6M": 6, "1Y": 12, "3Y": 36, "5Y": 60}
LABELS = ("High quality", "Growth", "Speculative · high risk", "Other", "Unavailable")
SNAPSHOT = Path(__file__).with_name("sample_market.json.gz")
AGENT = "Folio/1.0 (personal investment tracker)"


def classify(pe, growth):
    """Growth is measured in percentage points. Use unrounded data."""
    if pe is None or growth is None or not math.isfinite(pe) or not math.isfinite(growth) or pe <= 0:
        return LABELS[4]
    if pe < 15 and growth >= 15:
        return LABELS[0]
    if 15 < pe < 25 and growth >= 30:
        return LABELS[1]
    if pe > 25 and growth > 30:
        return LABELS[2]
    return LABELS[3]


def months_ago(end, count):
    year, offset = divmod(end.year * 12 + end.month - 1 - count, 12)
    return date(year, offset + 1, min(end.day, monthrange(year, offset+1)[1]))


def yahoo_symbol(symbol):
    symbol = symbol.upper().strip()
    if not re.fullmatch(r"[A-Z0-9][A-Z0-9.\-=]{0,29}", symbol):
        raise ValueError("Use a Yahoo Finance ticker, for example MSFT or BRK-B.")
    return symbol.replace(".", "-") if symbol in ("BRK.A", "BRK.B", "BF.A", "BF.B") else symbol


def yahoo_link(ticker):
    return f"https://finance.yahoo.com/quote/{quote(yahoo_symbol(ticker))}/key-statistics/"


def _get(url, timeout=12):
    request = Request(url, headers={"User-Agent": AGENT, "Accept-Language": "en-US"})
    with urlopen(request, timeout=timeout) as response:
        data = response.read(6_000_001)
    if len(data) > 6_000_000:
        raise ValueError("Oversized response")
    return data.decode("utf-8")


def _num(value):
    if isinstance(value, dict):
        value = value.get("raw")
    return value if type(value) in (float, int) and math.isfinite(value) else None


def _day(timestamp, seconds=0):
    return datetime.fromtimestamp(timestamp + seconds, timezone.utc).date().isoformat()


def parse_statistics(symbol, page):
    # Read only the public quoteSummary for the requested company. Each page also
    # contains other tickers, so a page-wide regex for trailingPE would be unsafe.
    pattern = r'<script([^>]*?data-sveltekit-fetched[^>]*)>(.*?)</script>'
    for attrs, content in re.findall(pattern, page, flags=re.S):
        if "/quoteSummary/" not in attrs:
            continue
        try:
            obj = json.loads(json.loads(content)["body"])["quoteSummary"]["result"][0]
            price = obj["price"]
            if price["symbol"].upper() != symbol:
                continue
        except (ValueError, TypeError, KeyError, AttributeError, IndexError):
            continue
        detail = obj.get("summaryDetail") or {}
        stats = obj.get("defaultKeyStatistics") or {}
        financial = obj.get("financialData") or {}
        quarter = _num(stats.get("mostRecentQuarter"))
        market_time = _num(price.get("regularMarketTime"))
        growth = _num(financial.get("revenueGrowth"))
        return {
            "pe": _num(detail.get("trailingPE")), "forward": _num(detail.get("forwardPE")),
            "eps": _num(stats.get("trailingEps")), "beta": _num(detail.get("beta")),
            "cap": _num(detail.get("marketCap")), "dividend": _num(detail.get("dividendYield")),
            "growth": None if growth is None else round(100*growth, 10),
            "quarter": _day(quarter) if quarter else None, "currency": price.get("currency"),
            "price": _num(price.get("regularMarketPrice")), "kind": price.get("quoteType"),
            "quoted": _day(market_time) if market_time else None,
        }
    raise ValueError("No matching company data")


def parse_prices(symbol, payload):
    series = json.loads(payload)["chart"]["result"][0]
    meta = series["meta"]
    if meta["symbol"].upper() != symbol:
        raise ValueError("Symbol mismatch")
    adj = series["indicators"]["adjclose"][0]["adjclose"]
    close = series["indicators"]["quote"][0]["close"]
    pts = {}
    for timestamp, c, a in zip(series["timestamp"], close, adj):
        if (_num(c) or 0) > 0 and (_num(a) or 0) > 0:
            pts[_day(timestamp, meta.get("gmtoffset", 0))] = [c, a]
    if not pts:
        raise ValueError("No usable prices")
    return {"currency": meta.get("currency"), "kind": meta.get("instrumentType"),
            "daily": dict(sorted(pts.items()))}


def _failure(exc):
    if isinstance(exc, HTTPError):
        return f"Yahoo HTTP {exc.code}"
    if isinstance(exc, (URLError, OSError)):
        return "Connection failed"
    return "Data unavailable"


def fetch_one(ticker):
    ticker = yahoo_symbol(ticker)
    now = datetime.now(timezone.utc)
    stamp = now.isoformat(timespec="seconds")
    params = urlencode({"period1": int((now-timedelta(days=1865)).timestamp()),
                        "period2": int(now.timestamp()), "interval": "1d", "includeAdjustedClose": "true"})
    chart_url = f"https://query1.finance.yahoo.com/v8/finance/chart/{quote(ticker)}?{params}"
    output = {"errors": {}}
    for key, url, parser in (("stats", yahoo_link(ticker), parse_statistics),
                             ("prices", chart_url, parse_prices)):
        try:
            output[key] = {**parser(ticker, _get(url)), "fetched": stamp}
        except (OSError, ValueError, KeyError, IndexError, TypeError, AttributeError, OverflowError) as error:
            output["errors"][key] = _failure(error)
    return output


def fetch_all(tickers, callback=None):
    symbols = sorted({yahoo_symbol(t) for t in tickers})
    records = {}
    with ThreadPoolExecutor(max_workers=3) as pool:
        jobs = {pool.submit(fetch_one, t): t for t in symbols}
        for task in as_completed(jobs):
            symbol = jobs[task]
            records[symbol] = task.result()
            if callback:
                callback(len(records), len(symbols))
    return records


def merge(old, new):
    """Keep the most recent working series if the new request failed."""
    combined = dict(old)
    for symbol, result in new.items():
        merged = {**old.get(symbol, {}), **result}
        merged["errors"] = dict(result.get("errors", {}))
        for key in ("stats", "prices"):
            prior = old.get(symbol, {}).get(key)
            updated = result.get(key)
            if not prior or not updated:
                continue
            before = prior.get("quoted") if key == "stats" else max(prior["daily"])
            after = updated.get("quoted") if key == "stats" else max(updated["daily"])
            if before and (not after or after < before):
                merged[key] = prior
                merged["errors"][key] = "Older result received"
        combined[symbol] = merged
    return combined


def load_snapshot():
    if not SNAPSHOT.exists():
        return {}
    with gzip.open(SNAPSHOT, "rt", encoding="utf-8") as src:
        return json.load(src)


def price_window(record, end, months):
    """Start on the last open session on or before the target calendar date."""
    daily = record.get("prices", {}).get("daily", {})
    if not daily or end not in daily:
        return None
    target = months_ago(date.fromisoformat(end), months)
    start = max((d for d in daily if d <= target.isoformat()), default=None)
    if start is None or (target-date.fromisoformat(start)).days > 7:
        return None
    base = daily[start][1]
    return start, (daily[end][1]/base-1)*100


def curves(records, symbols, end, period, shares):
    """Individual total-return proxies plus a start-value-weighted stock illustration."""
    series, weights = {}, {}
    for t in symbols:
        row = records.get(t, {})
        result = price_window(row, end, PERIODS[period])
        if result is None:
            continue
        start, _ = result
        prices = row["prices"]["daily"]
        initial = prices[start][1]
        series[t] = {day: (vals[1]/initial-1)*100 for day, vals in prices.items() if start <= day <= end}
        if t in shares and row["prices"].get("currency") == "USD":
            weights[t] = float(shares[t]) * prices[start][0]
    basket = {}
    if weights:
        dates = sorted(set.intersection(*(set(series[t]) for t in weights)))
        total = sum(weights.values())
        if total and len(dates) > 1:
            basket = {day: sum(series[t][day]*w for t,w in weights.items())/total for day in dates}
    return series, basket, weights
