"""Dialogs for replacing a whole snapshot or just one section."""
from dataclasses import replace
from decimal import Decimal
from pathlib import Path

import pandas as pd
import streamlit as st

from accounts import (Book, CONTRACT_FIELDS, SECTIONS, contracts_from, decode,
                      encode, validate_settings)
from portfolio import FIELDS, validate
import views

state = st.session_state
HERE = Path(__file__).resolve().parent
SAMPLE = (HERE / "sample_all_accounts.csv").read_bytes()
NAMES = dict(zip(SECTIONS, ("stocks", "funds", "goods", "options")))
LABELS = {
    "Stocks": ("Ticker", "Company", "Sector", "Shares", "Avg. cost ($)", "Price ($)"),
    "401(k)": ("Fund ID", "Fund name", "Asset class", "Units", "Avg. cost ($)", "Price ($)"),
    "Commodities": ("Symbol", "Commodity", "Unit", "Quantity", "Avg. cost ($)", "Price ($)"),
    "Options": ("Ticker", "Type", "Expiry", "Strike ($)", "Contracts", "Multiplier", "Paid ($)", "Mark ($)"),
}


def commit(book, source=None, reset=False):
    state.book = book
    state.source = source or ("Sample · edited" if "Sample" in state.source else "My portfolio")
    state.revision += 1
    if reset:
        state.reset_filters = True
    if source in ("My portfolio", "Imported CSV", "Sample portfolio"):
        state.pop("lookup_map", None)
    st.rerun()


@st.dialog("Start a new portfolio")
def new_book():
    st.write("Clear the holdings, contributions and margin settings in this tab? Export CSV first to keep a copy.")
    if st.button("Start empty", type="primary"):
        commit(Book(), "My portfolio", True)


@st.dialog("Import portfolio", width="medium")
def import_dialog():
    st.write("Open an all-account export or your original stock CSV. All prices are in USD.")
    st.download_button("Download sample CSV", SAMPLE, "sample_all_accounts.csv", "text/csv",
                       on_click="ignore", icon=":material/download:")
    uploaded = st.file_uploader("Choose a UTF-8 CSV", type=["csv"], max_upload_size=2,
                                key=f"upload_{state.revision}")
    st.caption("Importing or restoring replaces all tabs, including debt. Stock-only files start with other sections empty. Export your edits first.")
    if uploaded is not None:
        try:
            book = decode(uploaded.getvalue())
        except ValueError as error:
            st.error(str(error))
        else:
            st.text("   ·   ".join(f"{name} ({len(rows)})" for name, rows in book.sections.items()))
            st.text(f"Net equity {views.money(book.equity)}    |    Borrowed {views.money(book.settings.debt)}")
            if st.button("Use this CSV", type="primary"):
                commit(book, "Imported CSV", True)
    if st.button("Restore sample portfolio"):
        commit(decode(SAMPLE), "Sample portfolio", True)


@st.dialog("Edit positions", width="large")
def edit_dialog(section):
    positions = state.book.sections[section]
    is_option = section == "Options"
    st.write(f"**{section}**  ·  Double-click to edit a cell. Use the bottom row to add a position or select rows to remove.")
    st.caption({
        "Stocks": "Enter USD per share. Removing a stock also removes it from margin collateral. The loan stays in place.",
        "401(k)": "Use a short fund ID and asset class. With a balance only, use one unit and enter total cost and balance as prices.",
        "Commodities": "Use units such as troy oz, barrels or fund shares. Enter cost and price per unit. No futures contracts.",
        "Options": "Purchased calls and puts only. Use YYYY-MM-DD and positive whole contracts. Paid and Mark are per underlying unit. Blank multiplier defaults to 100.",
    }[section])
    keys = CONTRACT_FIELDS if is_option else FIELDS
    uid = f"{NAMES[section]}_{state.revision}"
    start_empty = st.checkbox("Start with an empty table", key=f"empty_{uid}")
    data = [] if start_empty else [h.row() for h in positions]
    config = {key: st.column_config.TextColumn(label) for key, label in zip(keys, LABELS[section])}
    if is_option:
        config["OptionType"] = st.column_config.SelectboxColumn("Type", options=["Call", "Put"])
    with st.form(f"form_{uid}_{start_empty}", border=False, enter_to_submit=False):
        edited = st.data_editor(pd.DataFrame(data, columns=keys, dtype="string"), hide_index=True,
                                num_rows="dynamic", height=310, key=f"grid_{uid}_{start_empty}", column_config=config)
        allow_clear = st.checkbox(f"Allow clearing all {section} positions if the table is empty")
        st.caption("Save updates this tab. Export CSV to keep all accounts after closing the browser.")
        save = st.form_submit_button("Save changes", type="primary")
    if save:
        rows = edited.fillna("").to_dict(orient="records")
        rows = [r for r in rows if any(str(v).strip() for v in r.values())]
        try:
            if not rows and not allow_clear:
                raise ValueError("Enter a position or confirm clearing this section.")
            items = (contracts_from(rows) if is_option else validate(rows)) if rows else []
        except ValueError as exc:
            st.error(str(exc))
            return
        book = replace(state.book, **{NAMES[section]: items})
        if section == "Stocks":
            book.settings = replace(book.settings, pledged=tuple(h.ticker for h in items if h.ticker in book.settings.pledged))
        commit(book, reset=section == "Stocks")


def field(label, value, limit=999999999.99):
    return Decimal(str(st.number_input(label, min_value=0.0, max_value=limit,
                                      value=float(value), step=0.25 if limit == 100.0 else 50.0, format="%.2f")))


@st.dialog("401(k) contributions")
def contributions():
    s = state.book.settings
    st.caption("Enter current monthly amounts in USD. They are tracked separately from fund balances.")
    with st.form(f"monthly_{state.revision}", border=False):
        employee = field("Your monthly contribution ($)", s.employee)
        employer = field("Monthly employer contribution ($)", s.employer)
        if st.form_submit_button("Save contributions", type="primary"):
            commit(replace(state.book, settings=replace(s, employee=employee, employer=employer)))


@st.dialog("Margin account", width="medium")
def margin_dialog():
    book = state.book
    s = book.settings
    st.write("Select only stocks in this margin account. Other holdings stay outside the collateral calculation.")
    with st.form(f"margin_{state.revision}", border=False):
        eligible = st.multiselect("Stocks in margin account", [h.ticker for h in book.stocks], default=list(s.pledged))
        left, right = st.columns(2)
        with left:
            debt = field("Outstanding margin loan ($)", s.debt)
            maintenance = field("Maintenance requirement (%)", s.maintenance, 100.0)
        with right:
            cash = field("Cash in this account ($)", s.cash)
            apr = field("Annual interest rate (%)", s.apr, 100.0)
        st.caption("Use your broker's terms. The model applies one maintenance rate to the selected stocks and counts cash once.")
        if st.form_submit_button("Save margin settings", type="primary"):
            new = replace(s, debt=debt, cash=cash, maintenance=maintenance, apr=apr,
                          pledged=tuple(h.ticker for h in book.stocks if h.ticker in eligible))
            validate_settings(new)
            commit(replace(book, settings=new))


def topbar(book):
    with st.container(horizontal=True, vertical_alignment="center", key="topbar"):
        st.html(views.header(state.source))
        if st.button("New portfolio", icon=":material/add:"):
            new_book()
        if st.button("Import CSV", icon=":material/upload:"):
            import_dialog()
        st.download_button("Export CSV", encode(book), "folio_accounts.csv", "text/csv",
                           icon=":material/download:", type="primary", help="Save all accounts and settings.", on_click="ignore")
