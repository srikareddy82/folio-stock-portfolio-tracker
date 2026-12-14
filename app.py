"""Launch with uv run --locked streamlit run app.py."""
from decimal import Decimal
from pathlib import Path
import streamlit as st
import views

# A running stock-only session can retain the original chart module across upgrades.
if not hasattr(views, "donut"):
    from importlib import reload
    reload(views)

from accounts import Book, decode
from portfolio import totals
from controls import SAMPLE, topbar
from panels import main_overview, section_header, real_assets, option_page
from performance import performance_page
from risk import margin_page, risk_page

HERE = Path(__file__).resolve().parent
st.set_page_config(page_title="Folio · Portfolio tracker", page_icon="📊", layout="wide")
st.html(HERE / "styles.css")
state = st.session_state


def clear_filters():
    state.sectors = []
    state.tickers = []


def scenario(holdings):
    """A hypothetical change stays separate from saved prices and exports."""
    with st.expander("What if a stock price changes?", icon=":material/tune:"):
        st.caption("This scenario changes one price in the filtered view. Your holdings and CSV stay unchanged.")
        left, right = st.columns([1, 2])
        ticker = left.selectbox("Stock", [h.ticker for h in holdings], key="scenario_stock")
        move = right.slider("Hypothetical price change (%)", -100, 100, 10, step=1, key="move")
        stock = next(h for h in holdings if h.ticker == ticker)
        delta = stock.value * Decimal(move) / 100
        new_price = stock.price * (1 + Decimal(move) / 100)
        cost, value, gain, _ = totals(holdings)
        a, b, c = st.columns(3)
        a.metric(f"{ticker} price", views.money(new_price))
        b.metric("Scenario value", views.money(value + delta), views.money(delta, True))
        c.metric("Scenario return", views.pct(100 * (gain + delta) / cost, True))


def stock_page(portfolio):
    with st.container(horizontal=True, vertical_alignment="center", key="filters"):
        sectors = st.multiselect("Filter by sector", sorted({h.sector for h in portfolio}),
                                 placeholder="All sectors", key="sectors", label_visibility="collapsed")
        tickers = st.multiselect("Filter by stock", sorted(h.ticker for h in portfolio),
                                 placeholder="All stocks", key="tickers", label_visibility="collapsed")
        if sectors or tickers:
            st.button("Clear filters", on_click=clear_filters, icon=":material/filter_alt_off:")
        selected = [h for h in portfolio if (not sectors or h.sector in sectors)
                    and (not tickers or h.ticker in tickers)]
        prices = "Illustrative prices" if state.source == "Sample portfolio" else "Saved prices"
        st.html(f'<div class="status">{len(selected)} of {len(portfolio)} stocks &nbsp;·&nbsp; {prices}</div>')

    if not selected:
        st.info("No stocks match both filters. Clear the filters or choose a different combination.")
        return

    st.html(views.overview(selected))
    left_panel, right_panel = st.columns(2, gap="medium")
    with left_panel, st.container(border=True, key="allocation"):
        with st.container(horizontal=True, vertical_alignment="center"):
            st.html("<h2>Allocation</h2>")
            group = st.segmented_control("Group allocation by", ["Stock", "Sector"], default="Stock",
                                         required=True, label_visibility="collapsed")
        st.html(views.allocation(selected, group))

    with right_panel, st.container(border=True, key="performance"):
        with st.container(horizontal=True, vertical_alignment="center"):
            st.html("<h2>Performance</h2>")
            mode = st.segmented_control("Measure", ["Return %", "Gain / loss"], default="Return %",
                                        required=True, label_visibility="collapsed")
        st.html(views.performance(selected, mode))

    with st.container(border=True, key="positions"):
        with st.container(horizontal=True, vertical_alignment="center"):
            st.html(f'<h2>Holdings <span class="count">{len(selected)}</span></h2>')
            sort_by = st.selectbox("Sort holdings by", ["Market value", "Ticker", "Highest return", "Lowest return"],
                                   label_visibility="collapsed", width=184, format_func=lambda s: "Sort · " + s)
        st.html(views.table(selected, sort_by))

    _, market_value, _, _ = totals(selected)
    largest = max(selected, key=lambda h: h.value)
    gainers = sum(h.gain > 0 for h in selected)
    losers = sum(h.gain < 0 for h in selected)
    insight = (f"<b>{largest.ticker}</b> accounts for {largest.value / market_value:.1%} of the displayed value."
               if market_value and len(selected) > 1 else "")
    st.html(f'<div class="insight"><b>At a glance</b> &nbsp; {gainers} above cost · {losers} below cost · '
            f'{len(selected)-gainers-losers} unchanged. &nbsp; {insight}</div>')
    scenario(selected)


if "book" not in state:
    # Preserve any prior stock edits if the app upgrades while a session is open.
    if "holdings" in state and state.get("source") != "Sample portfolio":
        state.book = Book(stocks=state.holdings)
    else:
        state.book = decode(SAMPLE)
        state.source = "Sample portfolio"
    state.revision = state.get("revision", 0)
if state.pop("reset_filters", False):
    clear_filters()

book = state.book
topbar(book)
home, stocks, performance, retirement, goods, options, loans, risk = st.tabs(
    ["Overview", "Stocks", "Performance", "401(k)", "Commodities", "Options", "Margin & leverage", "Risk assessment"],
    key="portfolio_tab", on_change="rerun")
with home:
    main_overview(book)
with stocks:
    section_header("Stocks", "Direct holdings · Filters affect this tab only")
    if book.stocks:
        stock_page(book.stocks)
    else:
        st.info("Use Edit holdings to add your first stock.")
if performance.open:
    with performance:
        performance_page(book)
with retirement:
    real_assets(book, "401(k)")
with goods:
    real_assets(book, "Commodities")
with options:
    option_page(book)
with loans:
    margin_page(book)
with risk:
    risk_page(book)
st.caption("USD snapshot · Performance uses Yahoo Finance · Export CSV saves holdings and account settings. Reloading resets the session.")
