# Folio · Your portfolio across accounts

Folio runs locally in Streamlit. Portfolio balances use saved USD prices, and Performance retrieves market data from Yahoo Finance. Start with the sample, then choose **New portfolio → Start empty** to enter your own balances, or **Import CSV** to open a saved file. Export any edits before replacing your data.

## Open the app on Windows

1. Extract the ZIP and open the **portfolio-tracker** folder. Keep `.python-version` and the `.streamlit` folder in place.
2. Double-click **Start tracker.cmd**, or open this folder in VS Code and select **Terminal → New Terminal**.
3. If you use VS Code, run the following command.

```powershell
uv run --locked streamlit run app.py
```

The launcher uses uv and a separate x64 Python 3.14 environment on Windows ARM to support PyArrow. The first run needs internet access for these dependencies. If the browser doesn't open, use the local URL printed in the terminal. Stop the app with **Ctrl+C**.

**Save before you reload.** The dashboard stores edits in the current session. Use **Export CSV** to save all accounts and financial settings, then **Import CSV → Use this CSV** to reopen them. Files are plain text. Keep account numbers, credentials and identifying information out of the CSV. The app has no brokerage connection or order entry.

## Try the eight tabs

| Tab | What to try |
| --- | --- |
| Overview | Check the sample. $72,861.75 of assets minus $8,500 of margin debt leaves $64,361.75 of equity. |
| Stocks | Choose Technology. Microsoft and Apple total $15,404. Filters affect only this tab. **Stocks CSV** exports the original stock-only format. |
| Performance | Choose 3M, 6M, 1Y, 3Y or 5Y. Compare stocks, switch between Fundamentals and Returns, and sort by P/E, quarterly revenue growth or return. |
| 401(k) | Use **Edit funds** for balances and **Contributions** for monthly payroll and employer deposits. The example totals $10,800 over 12 months. Future deposits stay separate from current equity. |
| Commodities | Enter one row per physical asset or fund. Match the price and cost to the unit, such as a troy ounce or fund share. Futures are excluded. |
| Options | Enter purchased calls and puts. Select the sample MSFT call and set the underlying price at expiration to $450. The example yields a $475 gain before fees. |
| Margin & leverage | Choose **Edit margin account**. Select the stocks held in this account, then enter its cash, loan, interest rate and maintenance requirement. The sample has 1.41× stock exposure relative to account equity. |
| Risk assessment | Change the review thresholds and stress sliders. The sample starts at $64,361.75 and falls to $52,419.90 under the default shocks. |

Enter each asset only once. For example, a commodity fund in your 401(k) belongs on the 401(k) tab. Adding it under Commodities too would double its value.

## Performance and Yahoo Finance

1. Open **Performance**. The tracker queries [Yahoo Finance](https://finance.yahoo.com/) by ticker only for new symbols and data more than six hours old. Holdings, quantities, costs and debt stay local. **Refresh Yahoo** requests another update immediately. Quotes can be delayed. If an update fails, the app flags the error and keeps the last usable data where available.
2. Open **Symbols** to check matching. Stocks and option underlyings share data by ticker. The included 401(k) plan IDs and physical gold and silver units have no stock ticker in the sample. For your own exchange-traded securities, enter their actual Yahoo symbols. Leave private identifiers blank. Overrides apply to the current session.
3. Select a time range and compare up to eight lines at once. **Returns** shows every mapped security across all five periods. The **Stock basket** illustrates buying today's share counts at starting prices and reinvesting distributions. It cannot reconstruct actual trades, cash flows or a historical account balance. The basket covers direct USD stock positions with complete start and end data, with starting values based on closing price times shares. Individual security returns use their trading currency.
4. Use **Fundamentals** to review trailing and forward P/E, EPS, market cap, dividend yield and beta. Click a ticker for its Yahoo page. The screen uses a positive trailing P/E and Yahoo's latest quarterly revenue growth compared with the same quarter a year earlier. See **Source dates, coverage and calculation details** for the reporting periods.
5. **Download metrics** saves the analysis for all symbols, including the five return periods. **Use prices** previews recent USD quotes before you apply any changes to your stock balances. The 401(k), option marks and commodities stay unchanged. Use **Export CSV** afterward to keep new balances.

| Screen | Trailing P/E | Revenue growth year over year |
| --- | --- | --- |
| High quality | Above 0 and below 15 | At least 15% |
| Growth | Above 15 and below 25 | At least 30% |
| Speculative · high risk | Above 25 | Above 30% |

**Other** includes exact P/E values of 15 and 25 and stocks outside those combinations. **Unavailable** covers missing inputs, nonpositive P/E and non-equity instruments. The labels express the chosen rules only. They do not evaluate management quality, debt, earnings stability or the suitability of an investment.

Daily history uses Yahoo adjusted closing prices. Each return is cumulative, measured from the latest session on or before the target calendar date within seven days through the latest session. A dash marks incomplete history. A CSV of balances has no trade dates, so the historical estimates will differ from an actual account statement.

The bundled snapshot contains Yahoo data for the seven sample equities through December 11, 2026. It is independent of the fictional sample portfolio balances. Data formats and access can change. Use the individual ticker links to verify figures. Edit `market.py` for source parsing and classification, `performance.py` for charts and filtering, and `test_market.py` for the boundary tests.

## CSV format

- [All-account example](sample_all_accounts.csv) contains one row per holding and a Settings row. Use it as a template, or use the editors in each tab and export the result.
- [Original stock example](sample_portfolio.csv) still works. Importing a file without a Section column loads Stocks only and clears other positions, cash, debt and contributions. Import always replaces the whole snapshot.
- Save as UTF-8 CSV, up to 2 MB and 250 positions per section. Use plain numbers without currency signs or thousands separators. Put double quotes around names containing commas. Extra columns are ignored.
- For **Stocks**, **401(k)** and **Commodities**, use a unique Ticker in each section. Company stores the display name. Sector stores the sector, asset class or commodity unit, respectively. Shares holds the quantity. AvgCost and Price are cost and current price per unit. Quantity and cost must be positive. The current price may be zero. For a balance-only fund with known total cost, enter 1 unit, total cost and current balance.
- For **Options**, Ticker identifies the underlying. Use Call or Put for OptionType and YYYY-MM-DD for Expiry. Enter Strike, whole Contracts and the actual contract Multiplier. A blank multiplier defaults to 100. Premium and Mark are per underlying unit. Update or remove expired positions after settlement. The app flags old marks and keeps them in totals until edited.
- Only Stocks may have InMargin set to yes. The single Settings row stores Cash, Debt, MaintenancePct, APR, EmployeeMonthly and EmployerMonthly. A rate of 35 means 35%. Stress sliders, review thresholds and filters are temporary.

## Read the analysis

**Portfolio.** Market value is units times price. Total assets add all position values and margin cash. Net equity subtracts the loan once. Gains measure current value minus entry cost for open positions, before interest, taxes, dividends, fees or realized trades.

**Margin.** The model covers one long-stock account. Account equity is the selected stock value plus margin cash minus debt. Stock leverage divides selected stock value by positive account equity. The cushion is equity minus the flat maintenance requirement applied to those stocks. A negative result signals a modeled shortfall. Interest assumes a constant loan and rate. Other assets do not secure this model. Check actual broker terms because rates and collateral rules vary, and brokers can liquidate positions. See the [SEC margin examples](https://www.investor.gov/introduction-investing/general-resources/news-alerts/alerts-bulletins/investor-bulletins-29) and [FINRA margin risks](https://syndication.finra.org/content/margin-debt-record-levels-know-risks).

**Options.** A purchased option's current value equals mark times contracts times multiplier. Expiration P/L uses intrinsic value less the premium paid, multiplied by the underlying units. The examples exclude fees and any subsequent exercise or stock position. The tracker excludes written options, spreads and adjusted deliverables. See the Options Industry Council's [long call](https://www.optionseducation.org/strategies/all-strategies/long-call) and [long put](https://www.optionseducation.org/strategies/all-strategies/long-put) examples.

**Risk.** Single-position weights use gross assets. Sector weights use direct stocks only. A fund counts as a single position, and the app cannot see overlapping securities inside funds. The default 20% and 40% review levels are editable examples. See [FINRA's concentration guide](https://syndication.finra.org/content/concentrate-concentration-risk-0).

The default hypothetical changes are −20% to stocks, −10% to all 401(k) funds, −15% to commodities and −100% to option marks. Adjust each independently. The scenarios hold cash and debt constant and give no probability, volatility forecast or trading recommendation. Options use a separate mark shock, so changes to their underlying stocks do not automatically change the option prices.

## Continue vibe coding

Use [the prompt workshop](PROMPTS.md) with the sample data. The main app is in `app.py`. Edit `accounts.py` for account math, `portfolio.py` for holding validation, `controls.py` for dialogs, `risk.py` for stress scenarios and `panels.py`, `views.py` or `styles.css` for presentation.

Run the checks from the project folder.

```powershell
uv run --locked python -m unittest -v
```
