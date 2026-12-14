"""Overview, dedicated account tabs, and scenario views."""
from datetime import date
from decimal import Decimal as D
from html import escape

import streamlit as st

from accounts import SECTIONS, margin, stress
from controls import edit_dialog, contributions, margin_dialog
from portfolio import totals, write_csv
from views import donut, money, pct, tone, table, performance, overview


def heading(title, details):
    st.html(f'<div class="section-heading"><h2>{escape(title)}</h2><div>{escape(details)}</div></div>')


def section_header(section, note):
    with st.container(horizontal=True, vertical_alignment="center"):
        heading(section, note)
        if section == "401(k)" and st.button("Contributions", icon=":material/savings:"):
            contributions()
        if section == "Stocks" and st.session_state.book.stocks:
            st.download_button("Stocks CSV", write_csv(st.session_state.book.stocks),
                               "stocks.csv", "text/csv", on_click="ignore", icon=":material/download:")
        label = {"Stocks": "Edit holdings", "401(k)": "Edit funds",
                 "Commodities": "Edit commodities", "Options": "Edit options"}[section]
        if st.button(label, icon=":material/edit:", type="primary"):
            edit_dialog(section)


def cards(*items, dark=True):
    blocks = []
    for title, value, *change in items:
        color = tone(change[0]) if change else ""
        blocks.append(f'<div><span>{escape(title)}</span><strong class="{color}">{escape(value)}</strong></div>')
    style = "summary" if dark else "summary light"
    st.html(f'<div class="{style}">{"".join(blocks)}</div>')


def report(columns, rows):
    headers = "".join(f"<th>{escape(x)}</th>" for x in columns)
    lines = []
    for row in rows:
        cells = []
        for x in row:
            text = escape(str(x))
            color = "negative" if text.startswith("−") else "positive" if text.startswith("+") else ""
            cells.append(f'<td class="{color}">{text}</td>')
        lines.append("<tr>" + "".join(cells) + "</tr>")
    st.html(f'<div class="holdings-scroll"><table class="positions report"><thead><tr>{headers}</tr></thead>'
            f'<tbody>{"".join(lines)}</tbody></table></div>')


def point(label, value, detail, level="info"):
    return (f'<div class="point {level}"><i></i><div><b>{escape(label)}</b>'
            f'<span>{escape(detail)}</span></div><strong>{escape(value)}</strong></div>')


def leverage(m):
    return "—" if m.leverage is None else f"{m.leverage:.2f}×"


def percentage(part, total):
    return pct(part * 100 / total) if total > 0 else "—"


def margin_status(book, m):
    if not book.settings.debt:
        return "No loan", "info"
    if m.equity <= 0:
        return "Equity depleted", "alert"
    if m.cushion < 0:
        return "Below maintenance", "alert"
    if m.cushion == 0:
        return "At maintenance", "watch"
    return "Above maintenance", "ok"


def expiry_note(book):
    expired = [o for o in book.options if o.expiry < date.today()]
    if expired:
        st.warning(f"{len(expired)} option position(s) past expiry. Their last marks are still included. Update or remove them after settlement.")


def main_overview(book):
    heading("Portfolio overview", "All accounts · USD · Saved prices · See Performance for Yahoo Finance quotes")
    cards(("Net equity", money(book.equity)), ("Total assets", money(book.assets)),
          ("Margin debt", money(book.settings.debt)), ("Unrealized gain / loss", money(book.gain, True), book.gain))
    expiry_note(book)
    if not book.assets and not book.settings.debt and not any(book.sections.values()):
        st.info("Start in Stocks, 401(k), Commodities or Options to enter holdings. Use Import CSV to load a saved portfolio or restore the sample.")
    a, b = st.columns(2, gap="medium")
    with a, st.container(border=True, key="mix"):
        st.html("<h2>Asset allocation</h2>")
        amounts = {**book.values, "Cash": book.settings.cash}
        st.html(donut({k: v for k, v in amounts.items() if v}, "category"))
    with b, st.container(border=True, key="health"):
        st.html("<h2>Risk snapshot</h2>")
        m = margin(book)
        status, color = margin_status(book, m)
        stock = max(book.stocks, key=lambda h: h.value, default=None)
        stock_share = percentage(stock.value, book.values["Stocks"]) if stock else "—"
        summary = point("Largest direct stock", stock_share, f"{stock.ticker} · share of Stocks" if stock else "No direct stocks")
        summary += point("Margin account", leverage(m), status, color)
        summary += point("Options at risk", money(book.values["Options"]), "Value lost if every purchased option falls to zero")
        near = sum(0 <= (o.expiry - date.today()).days <= 30 for o in book.options)
        summary += point("Expiring within 30 days", str(near), "Open option positions", "watch" if near else "info")
        st.html(f'<div class="points">{summary}</div>')
    with st.container(border=True, key="balances"):
        st.html("<h2>Balances by section</h2>")
        rows = []
        for section, positions in book.sections.items():
            cost = sum((p.cost for p in positions), D(0))
            value = book.values[section]
            rows.append([section, len(positions), money(cost), money(value), money(value-cost, True),
                         pct(100*(value-cost)/cost, True) if cost else "—", percentage(value, book.assets)])
        rows.append(["Margin cash", "—", "—", money(book.settings.cash), "—", "—", percentage(book.settings.cash, book.assets)])
        report(["Section", "Positions", "Cost", "Value", "Gain / loss", "Return", "Weight"], rows)
        st.caption("Weights use assets before debt. Equity subtracts the margin loan once. Position gains exclude interest, taxes and distributions.")


def real_assets(book, section):
    retirement = section == "401(k)"
    section_header(section, "Retirement funds · USD per unit" if retirement else
                   "Physical holdings or fund shares · USD per stated unit · Excludes futures")
    rows = book.sections[section]
    if retirement:
        s = book.settings
        cards(("Plan balance", money(book.values[section])), ("You / month", money(s.employee)),
              ("Employer / month", money(s.employer)), ("Annual contributions", money(12*(s.employee+s.employer))))
        st.caption("The annual figure assumes 12 identical monthly deposits. Future contributions are excluded from current balances.")
    elif rows:
        st.html(overview(rows))
    if not rows:
        st.info("Use the edit button above to add the first position.")
        return
    left, right = st.columns(2, gap="medium")
    with left, st.container(border=True, key="mix_funds" if retirement else "mix_goods"):
        st.html("<h2>Fund allocation</h2>" if retirement else "<h2>Commodity allocation</h2>")
        st.html(donut({h.ticker: h.value for h in rows}, "fund" if retirement else "holding"))
    with right, st.container(border=True, key="change_funds" if retirement else "change_goods"):
        st.html("<h2>Return on cost</h2>")
        st.html(performance(rows, "Return %"))
    with st.container(border=True, key="fund_table" if retirement else "goods_table"):
        cost, _, gain, change = totals(rows)
        heading("Fund holdings" if retirement else "Commodity holdings",
                f"Cost {money(cost)}  ·  Gain / loss {money(gain,True)}  ·  Return {pct(change,True)}")
        labels = ("Fund", "Asset class", "Units") if retirement else ("Commodity", "Unit", "Quantity")
        st.html(table(rows, "Market value", labels))


def option_page(book):
    section_header("Options", "Long calls and puts · Premium and mark per underlying unit · No short positions")
    options = book.options
    if not options:
        st.info("Use Edit options to add purchased calls or puts.")
        return
    cost, value, gain, _ = totals(options)
    cards(("Market value", money(value)), ("Premium paid", money(cost)),
          ("Unrealized gain / loss", money(gain, True), gain), ("Open contracts", f"{sum(o.contracts for o in options):,}"))
    expiry_note(book)
    with st.container(border=True, key="options_table"):
        heading("Open positions", "Earliest expiry first · Break-even at expiration, before fees")
        report(["Underlying", "Type", "Expiry", "Days left", "Strike", "Qty × units", "Paid", "Mark", "Value", "Gain / loss", "Break-even"],
               [[o.ticker, o.kind, str(o.expiry), max(0, (o.expiry-date.today()).days), money(o.strike),
                 f"{o.contracts} × {o.multiplier}", money(o.premium), money(o.mark), money(o.value),
                 money(o.gain, True), money(o.breakeven) if o.breakeven >= 0 else "Unreachable"]
                for o in sorted(options, key=lambda o: o.expiry)])
    with st.container(border=True, key="payoff"):
        heading("Expiration payoff", "Choose a contract and enter a hypothetical underlying price at expiry.")
        a, b = st.columns(2)
        selected = a.selectbox("Position", [o.label for o in options], key="option_choice")
        o = next(x for x in options if x.label == selected)
        spot = next((s.price for s in book.stocks if s.ticker == o.ticker), o.strike)
        price = D(str(b.number_input("Underlying at expiration ($)", min_value=0.0, value=float(spot),
                                     step=1.0, key=f"spot_{selected}_{st.session_state.revision}")))
        pl = o.profit_at_expiry(price)
        cards(("Expiration P/L", money(pl, True), pl), ("Position value", money(pl+o.cost)),
              ("Max loss from entry", money(o.cost)), ("Mark at risk today", money(o.value)), dark=False)
        st.caption("The initial price uses the matching stock price, or the strike if absent. Intrinsic value less premium gives expiration P/L. "
                   "The scenario excludes fees, exercise and any subsequent stock position.")
        with st.expander("Compare expiration prices"):
            levels = sorted({price, *(o.strike * k / 100 for k in (70, 85, 100, 115, 130))})
            report(["Underlying price", "Contract value", "Gain / loss"],
                   [[money(x), money(o.profit_at_expiry(x)+o.cost), money(o.profit_at_expiry(x), True)] for x in levels])
    st.markdown("Options Industry Council guides · [Long calls](https://www.optionseducation.org/strategies/all-strategies/long-call) · [Long puts](https://www.optionseducation.org/strategies/all-strategies/long-put)")

