"""Yahoo Finance comparison, screening, and optional updates to saved stock prices."""
import csv
from dataclasses import replace
from datetime import datetime, timezone, date
from decimal import Decimal
from html import escape
from io import StringIO

import streamlit as st

from controls import commit
from market import (PERIODS, LABELS, classify, curves, fetch_all, load_snapshot,
                    merge, price_window, yahoo_link, yahoo_symbol)
from panels import heading
from views import money, pct, tone

state = st.session_state
BASKET = "Stock basket"
COLORS = ["#173874", "#089b80", "#8a5ce0", "#ef9428", "#3679ec", "#d95777", "#449bbb", "#9a652c", "#6a7a90"]
DEMO_FUNDS = {("USIDX", "US stock index"), ("INTL", "International index"), ("BOND", "Core bond fund")}


def identifiers(book):
    """Only use securities as lookups. Plan IDs and physical units may lack an exchange symbol."""
    rows = {}
    for section, positions in book.sections.items():
        for item in positions:
            symbol = yahoo_symbol(item.ticker)
            if section == "401(k)" and ((item.ticker, item.company) in DEMO_FUNDS or
                                         not item.ticker[0].isalpha() or len(item.ticker) > 7):
                symbol = ""
            if section == "Commodities" and not any(k in item.sector.lower() for k in ("share", "fund", "etf")):
                symbol = ""
            key = (section, item.ticker)
            rows[key] = symbol
    return rows


def current_map(book):
    defaults = identifiers(book)
    custom = state.get("lookup_map", {})
    return {k: custom.get(k, v) for k,v in defaults.items()}


@st.dialog("Yahoo Finance symbols", width="medium")
def mapping_dialog(book):
    import pandas as pd
    st.write("Check the exchange ticker for each holding. Leave local plan IDs and physical commodities blank unless you have a matching Yahoo symbol.")
    st.caption("Options use their underlying stock. Symbols are sent to Yahoo without quantities, account names or balances. Overrides last for this session.")
    mappings = current_map(book)
    with st.form("map_form", border=False):
        frame = pd.DataFrame([{"Section": k[0], "Holding": k[1], "Yahoo ticker": v} for k,v in mappings.items()])
        edits = st.data_editor(frame, hide_index=True, disabled=["Section","Holding"], key=f"lookup_{state.revision}")
        if st.form_submit_button("Save symbols", type="primary"):
            try:
                symbols = [yahoo_symbol(s) if s else "" for s in edits.fillna("")["Yahoo ticker"].str.strip()]
                state.lookup_map = dict(zip(mappings, symbols))
            except ValueError as exc:
                st.error(str(exc))
                return
            st.rerun()


def prepared_prices(book, mappings, records):
    updates = {}
    for item in book.stocks:
        symbol = mappings[("Stocks", item.ticker)]
        row = records.get(symbol, {})
        quote = row.get("stats", {})
        if quote.get("currency") != "USD" or "stats" in row.get("errors", {}):
            continue
        if not quote.get("quoted") or (date.today()-date.fromisoformat(quote["quoted"])).days > 5:
            continue
        if not 0 < (quote.get("price") or 0) < 1_000_000_000:
            continue
        price = Decimal(str(quote["price"])).quantize(Decimal("0.00000001")).normalize()
        if price != item.price:
            updates[item.ticker] = price
    return updates


@st.dialog("Apply Yahoo prices", width="medium")
def apply_dialog(book, mappings, records):
    updates = prepared_prices(book, mappings, records)
    if not updates:
        st.info("No changed USD stock quotes from the last five calendar days. Refresh Yahoo or check the ticker mapping.")
        return
    st.write("This updates the stock prices used for balances, margin and risk. Other holdings, share counts and costs stay unchanged.")
    changes = []
    for h in book.stocks:
        if h.ticker in updates:
            ticker = mappings[("Stocks",h.ticker)]
            changes.append({"Stock": h.ticker, "Yahoo": ticker, "Quote date": records[ticker]["stats"]["quoted"],
                            "Saved price": money(h.price), "New price": money(updates[h.ticker])})
    st.dataframe(changes, hide_index=True)
    st.caption("Only changed USD quotes up to five days old with no retrieval error are included. Export CSV after applying to retain them.")
    if st.button("Apply listed prices", type="primary"):
        stocks = [replace(h, price=updates.get(h.ticker,h.price)) for h in book.stocks]
        commit(replace(book, stocks=stocks), "Sample · Yahoo prices" if "Sample" in state.source else "Portfolio · Yahoo prices")


def _refresh(symbols):
    progress = st.progress(0, text="Getting prices and company statistics from Yahoo Finance…")
    def update(count, total):
        progress.progress(count/total, text=f"Yahoo Finance · {count} of {total} symbols")
    fresh = fetch_all(symbols, update)
    state.market_records = merge(state.market_records, fresh)
    progress.empty()
    now = datetime.now(timezone.utc)
    for t in symbols:
        state.market_attempts[t] = now


def available_data(symbols, forced):
    if "market_records" not in state:
        state.market_records = load_snapshot()
        state.market_attempts = {}
    now = datetime.now(timezone.utc)
    pending = []
    for symbol in symbols:
        if forced:
            pending.append(symbol)
            continue
        last = state.market_attempts.get(symbol)
        if last and (now-last).total_seconds() < 900:
            continue
        rec = state.market_records.get(symbol, {})
        stamps = [rec.get(kind, {}).get("fetched") for kind in ("prices", "stats")]
        if not all(stamps) or (now-datetime.fromisoformat(min(stamps))).total_seconds() >= 6*3600:
            pending.append(symbol)
    if pending:
        _refresh(pending)
    return {t:state.market_records.get(t,{}) for t in symbols}


def as_rows(records, end):
    rows = []
    for symbol, rec in records.items():
        stats = rec.get("stats", {})
        equity = stats.get("kind") == "EQUITY"
        category = classify(stats.get("pe"), stats.get("growth")) if equity else LABELS[-1]
        row = {**stats, "symbol":symbol, "category":category, "equity":equity}
        for period, months in PERIODS.items():
            window = price_window(rec, end, months)
            row[period] = window[1] if window else None
        rows.append(row)
    return rows


def ranked(rows, col):
    def sort_key(r):
        n = r.get(col)
        if n is None or (col == "pe" and n <= 0):
            return (1, 0, r["symbol"])
        return (0, n if col == "pe" else -n, r["symbol"])
    return sorted(rows, key=sort_key)


def summary(rows, basket, period):
    stocks = [r for r in rows if r["equity"]]
    def best(key):
        candidates = [r for r in ranked(stocks, key) if r.get(key) is not None and (key != "pe" or r[key]>0)]
        if not candidates:
            return "—", ""
        first = candidates[0]
        val = first[key]
        return first["symbol"], f"{val:.2f}×" if key=="pe" else pct(val, True)
    cards = []
    for label, key in ((f"Top stock · {period}",period), ("Lowest trailing P/E","pe"), ("Top revenue growth","growth")):
        sym, value = best(key)
        cards.append(f'<div><span>{label}</span><strong>{escape(sym)} <small>{value}</small></strong></div>')
    val = list(basket.values())[-1] if basket else None
    value = pct(val, True) if val is not None else "—"
    cards.insert(0, f'<div><span>Stock basket · {period}</span><strong class="{tone(val or 0)}">{value}</strong></div>')
    st.html('<div class="summary market-summary">'+"".join(cards)+'</div>')


def plot(series, basket, visible):
    chosen = ({BASKET:basket} if basket and BASKET in visible else {})
    chosen.update({t: series[t] for t in visible if t in series})
    if not chosen:
        st.info("Choose a symbol with enough history or switch to a shorter period.")
        return
    days = sorted({d for line in chosen.values() for d in line})
    # Keep the full daily series, including the two boundary trading sessions.
    data = [{"day":day, "ticker":t, "change":line[day]/100}
            for t,line in chosen.items() for day in days if day in line]
    palette = COLORS if BASKET in chosen else COLORS[1:]
    spec = {
        "height":270, "background":"transparent",
        "config":{"view":{"stroke":None},"axis":{"labelColor":"#576d89","domain":False,"tickSize":0,"labelPadding":9,
                                                   "gridColor":"#e9eef6","labelFontSize":12}},
        "encoding":{"x":{"field":"day","type":"temporal","title":None,"scale":{"type":"utc"},
                         "axis":{"grid":False,"tickCount":7,"format":"%b %d, %y"}},
                    "y":{"field":"change","type":"quantitative","title":None,"axis":{"format":".0%","tickCount":6}}},
        "layer":[
            {"mark":{"type":"line","clip":True,"strokeJoin":"round"},
             "encoding":{"color":{"field":"ticker","type":"nominal",
                       "scale":{"domain":list(chosen),"range":palette[:len(chosen)]},
                       "legend":{"title":None,"orient":"bottom","direction":"horizontal","labelFontSize":12,
                                 "symbolStrokeWidth":4,"columnPadding":18}},
                         "strokeWidth":{"condition":{"test":"datum.ticker === 'Stock basket'","value":3.2},"value":1.8}}},
            {"params":[{"name":"focusquote","select":{"type":"point","nearest":True,"on":"pointerover",
                       "clear":"pointerout","fields":["ticker","day"]}}],
             "mark":{"type":"point","filled":True,"size":64,"color":"#142849"},
             "encoding":{"opacity":{"condition":{"param":"focusquote","empty":False,"value":1},"value":0},
                         "tooltip":[{"field":"ticker","type":"nominal","title":"Series"},
                                    {"field":"day","type":"temporal","title":"Day","format":"%b %d, %Y","formatType":"utc"},
                                    {"field":"change","type":"quantitative","title":"Return","format":"+.2%"}]}}]}
    st.vega_lite_chart(data, spec, width="stretch", theme=None, alt="Cumulative returns using Yahoo adjusted closing prices")


def compact_cap(n):
    if not n:
        return "—"
    for size, suffix in ((1e12,"T"),(1e9,"B"),(1e6,"M")):
        if n >= size:
            return f"{n/size:.2f}{suffix}"
    return f"{n:,.0f}"


def as_number(num, digits=2, suffix=""):
    return "—" if num is None else f"{num:,.{digits}f}{suffix}"


def quote_table(rows, mode, sort):
    lines = []
    returns = mode == "Returns"
    if returns:
        heads = ["Symbol", *PERIODS]
    else:
        heads = ["Symbol","Price","P/E · TTM","Revenue YoY","Category","Fwd P/E","EPS · TTM","Beta","Yield","Market cap"]
    for r in ranked(rows, sort):
        symbol = r["symbol"]
        url = yahoo_link(symbol)
        name = f'<a href="{url}" target="_blank" rel="noopener noreferrer">{escape(symbol)} ↗</a>'
        cells = [f"<td>{name}</td>"]
        if returns:
            for k in PERIODS:
                val = r[k]
                display = pct(val,True) if val is not None else "—"
                cells.append(f'<td class="{tone(val or 0)}">{display}</td>')
        else:
            pe, growth, div = r.get("pe"), r.get("growth"), r.get("dividend")
            category = r["category"]
            pe_str = as_number(pe,suffix="×") if pe and pe>0 else "—"
            price = as_number(r.get("price"))
            if price!="—":
                price = ("$" if r.get("currency")=="USD" else escape(r.get("currency") or "")+" ")+price
            cells.extend([f"<td>{price}</td>",f"<td><b>{pe_str}</b></td>",
                          f'<td class="{tone(growth or 0)}">{pct(growth,True) if growth is not None else "—"}</td>',
                          f'<td><span class="tag tag{LABELS.index(category)}">{category}</span></td>'])
            for val in (as_number(r.get("forward")),as_number(r.get("eps")),as_number(r.get("beta")),
                        as_number(div*100 if div is not None else None,suffix="%"),compact_cap(r.get("cap"))):
                cells.append(f"<td>{val}</td>")
        lines.append("<tr>"+"".join(cells)+"</tr>")
    st.html('<div class="holdings-scroll"><table class="positions quote-table"><thead><tr>'+
            "".join(f'<th class="{"sorted-period" if head==sort else ""}">{head}</th>' for head in heads)+
            "</tr></thead><tbody>"+"".join(lines)+"</tbody></table></div>")


def csv_report(rows, end):
    buf = StringIO(newline="")
    cols = ["symbol","quoted","currency","price","pe","forward","eps","growth","quarter","category","beta","cap"]
    writer = csv.writer(buf)
    writer.writerow(["Ticker","QuoteDate","Currency","Price","TrailingPE","ForwardPE","TrailingEPS","RevenueYoYPct",
                     "QuarterEnd","Screen","Beta","MarketCap","DividendYieldPct","HistoryEnd",*[p+"ReturnPct" for p in PERIODS]])
    for r in rows:
        writer.writerow([*[r.get(k) for k in cols], round(100*r["dividend"],6) if r.get("dividend") is not None else None,
                         end,*[round(r[p],6) if r[p] is not None else None for p in PERIODS]])
    return buf.getvalue().encode("utf-8-sig")

def performance_page(book):
    mappings = current_map(book)
    symbols = list(dict.fromkeys(t for t in mappings.values() if t))
    with st.container(horizontal=True, vertical_alignment="center"):
        heading("Performance summary", "Yahoo Finance · Adjusted returns and company fundamentals")
        if mappings and st.button("Symbols", icon=":material/manage_search:"):
            mapping_dialog(book)
        can_apply = any(name == "Stocks" and t for (name, _), t in mappings.items())
        use = can_apply and st.button("Use prices", icon=":material/price_check:")
        force = st.button("Refresh Yahoo", type="primary", icon=":material/refresh:", disabled=not symbols)
    if not symbols:
        st.info("Add a stock, or open Symbols to map a fund or other security to Yahoo Finance.")
        return
    records = available_data(symbols, force)
    if use:
        apply_dialog(book, mappings, records)
    end = max((max(rec["prices"]["daily"]) for rec in records.values() if rec.get("prices")), default=None)
    rows = as_rows(records, end)
    missing = [f'{t} {key} ({reason})' for t, rec in records.items() for key,reason in rec.get("errors",{}).items()]
    if missing:
        st.warning("Some Yahoo data could not be refreshed. Older values, if available, are retained. " + " · ".join(missing[:8]))
    stale = [t for t,r in records.items() if r.get("stats",{}).get("quoted") and
             (date.today()-date.fromisoformat(r["stats"]["quoted"])).days > 5]
    if stale:
        st.warning("Quotes over five days old · "+", ".join(stale))
    shares = {}
    for h in book.stocks:
        t = mappings["Stocks",h.ticker]
        if t:
            shares[t] = shares.get(t, 0) + h.shares
    if end:
        with st.container(horizontal=True, vertical_alignment="center"):
            st.html(f'<div class="source">Daily history through <b>{end}</b> &nbsp; · &nbsp; {len(symbols)} symbols</div>')
            period = st.segmented_control("Performance period", list(PERIODS), default="1Y", required=True,
                                          label_visibility="collapsed", key="market_period")
        series, basket, weights = curves(records, symbols, end, period, shares)
    else:
        period, series, basket, weights = "1Y", {}, {}, {}
    summary(rows,basket,period)
    if series:
        with st.container(border=True, key="pricechart"):
            with st.container(horizontal=True, vertical_alignment="center"):
                st.html("<h2>Return comparison</h2>")
                choices = ([BASKET] if basket else []) + [r["symbol"] for r in ranked(rows, "pe") if r["symbol"] in series]
                selected = st.multiselect("Compare up to eight series", choices, default=choices[:4],
                                          key="market_compare", label_visibility="collapsed", max_selections=8,
                                          placeholder="Choose up to eight series")
            plot(series, basket, selected)
            st.caption(f"Adjusted returns from each starting session. The basket uses {len(weights)} of {len(shares)} mapped stocks "
                       "and today’s share counts. It excludes purchases, sales and other accounts.")
    elif end:
        st.info("No complete history for this period. Choose a shorter range.")
    unavailable = [s for s in symbols if s not in series]
    if unavailable:
        st.caption("Missing a full period or the latest session · " + ", ".join(unavailable))
    with st.container(border=True, key="markettable"):
        with st.container(horizontal=True, vertical_alignment="center"):
            st.html("<h2>Stock rankings</h2>")
            st.download_button("Download metrics", csv_report(rows, end), "folio_performance.csv", "text/csv",
                               on_click="ignore", icon=":material/download:")
        with st.container(horizontal=True, vertical_alignment="center"):
            mode = st.segmented_control("Table", ["Fundamentals","Returns"], default="Fundamentals", required=True,
                                         label_visibility="collapsed", key="market_table")
            category = st.selectbox("Category", ["All categories", *LABELS], key="market_category", label_visibility="collapsed")
            order = {"Lowest P/E":"pe", "Highest revenue growth":"growth", **{f"Best {p} return":p for p in PERIODS}}
            if mode == "Returns":
                order = {k:v for k,v in order.items() if v in PERIODS}
            sort = st.selectbox("Sort by", list(order), index=0 if mode=="Fundamentals" else list(PERIODS).index(period),
                                label_visibility="collapsed", key="rank_"+mode+("" if mode=="Fundamentals" else period))
        filtered = [r for r in rows if category == "All categories" or r["category"] == category]
        if filtered:
            quote_table(filtered, mode, order[sort])
        else:
            st.info("No stocks meet this category in the current data.")
        if mode=="Fundamentals":
            st.caption("P/E ranks valuation, while Returns ranks historical performance. Revenue YoY compares the latest quarter with the same quarter one year earlier. "
                       "Price and market cap use the quoted currency. Select any symbol to view Yahoo Finance.")
        else:
            st.caption("Cumulative returns from adjusted prices, in each security’s trading currency. A dash indicates insufficient history.")
        st.html('<div class="rule-grid"><div><b>High quality</b>0 &lt; P/E &lt; 15 · growth ≥ 15%</div>'
                '<div><b>Growth</b>15 &lt; P/E &lt; 25 · growth ≥ 30%</div>'
                '<div><b>Speculative · high risk</b>P/E &gt; 25 · growth &gt; 30%</div></div>')
        st.caption("These are your screening rules. Other includes exact P/E values of 15 or 25 and unmatched stocks. "
                   "Unavailable covers non-equities, missing inputs and nonpositive P/E. Filters affect only the table.")
    excluded = [name+" · "+identifier for (name,identifier), sym in mappings.items() if not sym]
    if excluded:
        st.caption("Unmapped account IDs or physical units · " + ", ".join(excluded) + ". Use Symbols to add exchange tickers.")
    with st.expander("Source dates, coverage and calculation details"):
        coverage = []
        for r in rows:
            t = r["symbol"]
            rec = records[t]
            latest = rec.get("prices",{}).get("daily",{})
            stamp = rec.get("stats",{}).get("fetched")
            coverage.append({"Ticker":t, "Quote":r.get("quoted") or "—", "Revenue quarter":r.get("quarter") or "—",
                "Latest price bar":max(latest,default="—"), "First price bar":min(latest,default="—"),
                "Stats retrieved (UTC)":stamp[:16].replace("T"," ") if stamp else "—",
                "Price data retrieved (UTC)":rec.get("prices",{}).get("fetched","—")[:16].replace("T"," "),
                "Coverage":" · ".join(rec.get("errors",{}).values()) or "Retrieved"})
        st.dataframe(coverage, hide_index=True)
        st.write("The Performance tab checks Yahoo Finance for new symbols or data older than six hours. "
                 "Refresh Yahoo requests another update. Only public symbols are queried. The service can delay quotes or limit access. "
                 "Saved portfolio valuations change only if you apply the USD prices.")
        st.write("Each period uses the last trading session on or before its calendar boundary, within seven days. "
                 "An incomplete period is omitted. The chart divides each daily adjusted close by the starting adjusted close and subtracts one. "
                 "Basket weights use starting unadjusted-for-dividends close times current shares for eligible USD stocks, "
                 "then the adjusted returns of those positions. This hypothetical comparison cannot reproduce a trading history.")
        st.write("The screen compares Yahoo’s unrounded trailing P/E and year-over-year quarterly revenue growth. "
                 "The highest return and growth cards and the lowest P/E card compare equities only. "
                 "The stock basket excludes separate funds, commodities, contracts, cash and borrowing.")

