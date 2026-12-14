"""Formatting and small, self-contained charts. Escape all CSV text before display."""

from collections import defaultdict
from decimal import Decimal
from html import escape

from portfolio import totals

COLORS = ("#375fe2", "#14ac99", "#9572e8", "#f6ac49", "#57b6e6", "#ee7998", "#546680", "#abb5c7")


def money(amount, signed=False):
    prefix = "−" if amount < 0 else "+" if signed and amount else ""
    return f"{prefix}${abs(amount):,.2f}"


def pct(amount, signed=False):
    prefix = "−" if amount < 0 else "+" if signed and amount else ""
    return f"{prefix}{abs(amount):,.2f}%"


def tone(value):
    return "positive" if value > 0 else "negative" if value < 0 else "neutral"


def header(source):
    return f"""
    <div class="identity">
      <div class="mark"><i></i><i></i><i></i></div>
      <h1>Folio</h1><span class="divider"></span>
      <div class="source">{escape(source)}</div>
    </div>"""


def overview(holdings):
    cost, value, gain, change = totals(holdings)
    return f"""
    <section class="summary" aria-label="Portfolio overview">
      <div><span>Portfolio value <small>USD</small></span><strong>{money(value)}</strong></div>
      <div><span>Cost basis</span><strong>{money(cost)}</strong></div>
      <div><span>Unrealized gain / loss</span><strong class="{tone(gain)}">{money(gain, True)}</strong></div>
      <div><span>Return on cost</span><strong class="{tone(change)}">{pct(change, True)}</strong></div>
    </section>"""


def allocation(holdings, by):
    amounts = defaultdict(Decimal)
    for h in holdings:
        amounts[h.sector if by == "Sector" else h.ticker] += h.value
    return donut(amounts, "sector" if by == "Sector" else "stock")


def donut(amounts, noun):
    total = sum(amounts.values())
    if not total:
        return '<div class="empty-chart">Allocation is unavailable when every price is zero.</div>'
    slices = sorted(amounts.items(), key=lambda item: -item[1])
    if len(slices) > len(COLORS):
        rest = slices[7:]
        slices = slices[:7] + [(f"Remaining ({len(rest)})", sum(value for _, value in rest))]
    stops, legend = [], []
    start = 0
    for (label, value), color in zip(slices, COLORS):
        weight = 100 * value / total
        end = start + weight
        stops.append(f"{color} {start:.5f}% {end:.5f}%")
        start = end
        name = escape(label)
        legend.append(f"""
          <div class="legend-row" title="{name} · {money(value)}">
            <i style="background:{color}"></i><span>{name}</span><b>{weight:.1f}%</b>
          </div>""")
    return f"""
    <div class="allocation">
      <div class="ring" aria-hidden="true" style="background:conic-gradient({','.join(stops)})">
        <div><strong>{len(amounts)}</strong>{noun if len(amounts)==1 else 'categories' if noun=='category' else noun+'s'}</div>
      </div>
      <div class="legend">{''.join(legend)}</div>
    </div>"""


def performance(holdings, mode):
    use_percent = mode == "Return %"
    values = [(h, h.change if use_percent else h.gain) for h in holdings]
    values.sort(key=lambda pair: -pair[1])
    high = max(0, values[0][1])
    low = min(0, values[-1][1])
    spread = high - low or 1
    zero = -100 * low / spread
    bars = []
    for h, value in values:
        width = 100 * abs(value) / spread
        start = zero - width if value < 0 else zero
        label = pct(value, True) if use_percent else money(value, True)
        bars.append(f"""
        <div class="bar-row {tone(value)}" title="{escape(h.company or h.ticker)} · {label}">
          <span>{h.ticker}</span>
          <div class="scale">
            <i style="left:{start:.5f}%;width:{width:.5f}%"></i>
            <b style="left:{zero:.5f}%"></b>
          </div>
          <strong>{label}</strong>
        </div>""")
    return f'<div class="bars">{"".join(bars)}</div>'


def table(holdings, sort_by, labels=("Stock", "Sector", "Shares")):
    value = sum(h.value for h in holdings)
    order = {
        "Market value": lambda h: -h.value,
        "Ticker": lambda h: h.ticker,
        "Highest return": lambda h: -h.change,
        "Lowest return": lambda h: h.change,
    }
    rows = []
    for h in sorted(holdings, key=order[sort_by]):
        weight = f"{100*h.value/value:.1f}%" if value else "—"
        shares = f"{h.shares:,f}"
        if "." in shares:
            shares = shares.rstrip("0").rstrip(".")
        rows.append(f"""
          <tr>
            <td><b>{h.ticker}</b><span>{escape(h.company)}</span></td>
            <td>{escape(h.sector)}</td>
            <td>{shares}</td><td>{money(h.avg_cost)}</td><td>{money(h.price)}</td>
            <td><b>{money(h.value)}</b></td>
            <td class="{tone(h.gain)}">{money(h.gain, True)}</td>
            <td><span class="pill {tone(h.gain)}">{pct(h.change, True)}</span></td>
            <td>{weight}</td>
          </tr>""")
    return f"""
    <div class="holdings-scroll">
      <table class="positions" aria-label="Holdings in US dollars">
        <thead><tr>
          <th>{labels[0]}</th><th>{labels[1]}</th><th>{labels[2]}</th><th>Avg. cost</th><th>Price</th>
          <th>Market value</th><th>Gain / loss</th><th>Return</th><th>Weight</th>
        </tr></thead>
        <tbody>{''.join(rows)}</tbody>
      </table>
    </div>"""
