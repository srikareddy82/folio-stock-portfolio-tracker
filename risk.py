"""Transparent diagnostics and user-controlled stress tests, calculated locally."""
from collections import defaultdict
from datetime import date
from decimal import Decimal as D

import streamlit as st

from accounts import SECTIONS, margin, stress
from controls import margin_dialog
from panels import cards, heading, leverage, margin_status, percentage, point, report, expiry_note
from views import money, pct


def margin_page(book):
    s = book.settings
    m = margin(book)
    with st.container(horizontal=True, vertical_alignment="center"):
        heading("Margin & leverage", "One long-stock account · Cash and loan balance in USD")
        if st.button("Edit margin account", icon=":material/tune:", type="primary"):
            margin_dialog()
    cards(("Account equity", money(m.equity)), ("Margin loan", money(s.debt)),
          ("Stock leverage", leverage(m)), ("Maintenance cushion", money(m.cushion, True), m.cushion))
    if s.debt and not s.pledged:
        st.warning("Loan entered with no stocks selected. Check which stocks belong in this account.")
    a, b = st.columns(2, gap="medium")
    with a, st.container(border=True, key="loan"):
        heading("Account breakdown", ", ".join(s.pledged) if s.pledged else "No stocks selected")
        report(["Balance", "Amount"], [
            ["Selected stock value", money(m.securities)], ["Cash", money(s.cash)],
            ["Outstanding loan", money(s.debt)], [f"Required equity at {s.maintenance:f}%", money(m.required)],
            [f"Annual interest at {s.apr:f}%", money(m.yearly_interest)], ["Average monthly interest", money(m.yearly_interest / 12)]])
        st.caption("Simple interest assumes constant debt and rate. Estimates exclude fees and compounding.")
    with b, st.container(border=True, key="sensitivity"):
        heading("Collateral stress test", "Move all selected stock prices together. Debt and cash stay fixed.")
        drop = st.slider("Change in selected stocks (%)", -100, 50, -20, step=1, key="margin_shock")
        test = margin(book, drop)
        status, level = margin_status(book, test)
        summary = point("Stressed equity", money(test.equity), f"Stock leverage {leverage(test)}")
        summary += point("Stressed cushion", money(test.cushion, True), status, level)
        if m.boundary is not None and m.securities:
            move = pct(100 * (m.boundary/m.securities-1), True)
            summary += point("Maintenance boundary", money(m.boundary), f"Stock value at zero cushion · {move} from today")
        else:
            summary += point("Maintenance boundary", "—", "No unique positive price threshold in this model")
        st.html(summary)
        if test.cushion < 0:
            st.warning(f"Modeled shortfall of {money(-test.cushion)} under this scenario.")
    status, _ = margin_status(book, m)
    st.html(point("Current account", status, "Only the selected stocks and margin cash count toward this model."))
    with st.expander("How leverage and maintenance work"):
        st.write("Account equity equals the selected stocks plus cash minus debt. Stock leverage divides stock value by positive account equity. "
                 "The cushion subtracts required equity from account equity. A negative cushion is a modeled shortfall. "
                 "The zero-cushion stock value equals net debt divided by one minus the maintenance rate, when this produces a positive threshold.")
        st.write("The 401(k), commodities, options and unselected stocks are excluded. This calculator does not determine initial margin, buying power, "
                 "short exposure or an actual liquidation price. Brokers may change requirements or sell securities without prior notice.")
        st.markdown("[SEC margin examples](https://www.investor.gov/introduction-investing/general-resources/news-alerts/alerts-bulletins/investor-bulletins-29)"
                    " · [FINRA margin risks](https://syndication.finra.org/content/margin-debt-record-levels-know-risks)")


def risk_page(book):
    heading("Risk assessment", "All holdings · Stock filters do not change this assessment")
    expiry_note(book)
    if not book.assets and not book.settings.debt:
        st.info("Add positions with a positive market value to assess concentration and stress losses.")
        return
    s = book.settings
    m = margin(book)
    values = book.values
    positions = [(h.value, h.ticker, name) for name, rows in book.sections.items() for h in rows]
    peak, symbol, bucket = max(positions, default=(D(0), "None", ""))
    sectors = defaultdict(D)
    for h in book.stocks:
        sectors[h.sector] += h.value
    sector, sector_value = max(sectors.items(), key=lambda x:x[1], default=("No stocks", D(0)))
    near = [o for o in book.options if 0 <= (o.expiry-date.today()).days <= 30]
    cards(("Largest position", percentage(peak, book.assets)), ("Debt / assets", percentage(s.debt, book.assets)),
          ("Options at risk", money(values["Options"])), ("Stock leverage", leverage(m)))
    with st.container(border=True, key="review"):
        heading("What stands out", "Review levels are adjustable examples. They are independent of your broker’s maintenance terms.")
        a, b = st.columns(2)
        line = a.slider("Single position review level (% of assets)", 1, 100, 20, key="line_threshold")
        sector_line = b.slider("Sector review level (% of direct stocks)", 1, 100, 40, key="sector_threshold")
        flagged = [(ticker, group) for value, ticker, group in sorted(positions, reverse=True)
                   if book.assets and value * 100 >= line * book.assets]
        concentrated = [k for k, v in sectors.items() if values["Stocks"] and v * 100 >= sector_line * values["Stocks"]]
        status, color = margin_status(book, m)
        note = point("Largest position", percentage(peak, book.assets),
                     f"{symbol} in {bucket} · {len(flagged)} at or above {line}%" if peak else "No positions with positive value",
                     "watch" if flagged else "info")
        note += point("Largest direct stock sector", percentage(sector_value, values["Stocks"]),
                      f"{sector} · {len(concentrated)} at or above {sector_line}%", "watch" if concentrated else "info")
        note += point("Maintenance cushion", money(m.cushion) if s.debt else "—", status, color)
        note += point("Options expiring within 30 days", money(sum(o.value for o in near)),
                      f"{len(near)} positions · current value exposed to expiration", "watch" if near else "info")
        st.html(note)
        if flagged or concentrated:
            labels = [f"{name} ({group})" for name, group in flagged] + concentrated
            st.text("Review level reached  ·  " + ", ".join(labels))
        st.caption("Funds count as single line items. Holdings within funds and overlap across accounts are unknown. "
                   "Sector weights cover direct stocks only. Options use current marks and exclude underlying notional exposure.")
    with st.container(border=True, key="stress"):
        heading("Portfolio stress test", "Adjust each section independently. Cash and borrowing stay fixed.")
        cols = st.columns(4)
        moves = {name: col.slider(name + " change (%)", -100, 100, start, key=f"stress_{i}")
                 for i, (col, name, start) in enumerate(zip(cols, SECTIONS, (-20, -10, -15, -100)))}
        changes, equity, after = stress(book, moves)
        diff = equity - book.equity
        percent = pct(100 * diff / book.equity, True) if book.equity > 0 else "—"
        cards(("Stressed net equity", money(equity)), ("Equity change", money(diff, True), diff),
              ("Equity change %", percent, diff), ("Margin cushion", money(after.cushion, True), after.cushion), dark=False)
        if after.cushion < 0:
            st.warning(f"The selected margin account falls below modeled maintenance by {money(-after.cushion)}.")
        if equity <= 0:
            st.warning("This scenario leaves zero or negative portfolio equity.")
        report(["Section", "Today", "Move", "Change", "After shock"],
               [[name, money(values[name]), pct(moves[name], True), money(changes[name], True),
                 money(values[name]+changes[name])] for name in SECTIONS])
        st.caption("Option changes apply to option marks directly. A −100% move makes the options worthless. "
                   "The scenario does not reprice options from the underlying stocks. These results are hypothetical and carry no probability estimate.")
    st.markdown("[FINRA guide to concentration risk](https://syndication.finra.org/content/concentrate-concentration-risk-0)")
