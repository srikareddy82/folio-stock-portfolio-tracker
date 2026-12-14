# Continue building your portfolio tracker

Use these prompts individually on a copy of your app with fictional data. Ask the coding assistant to run the tests and explain its changes each time.

- **401(k)** — Add a 12-month contribution schedule with a separate row for each month. Keep the projection separate from current net equity. Check that $650 from me and $250 from my employer adds $10,800 over a year.
- **Commodities** — Add an optional price date per holding. Flag older quotes using a user-chosen age and keep old CSVs readable.
- **Options** — Draw a chart of the selected long option’s expiration P/L against the underlying price. Label the strike and break-even. Check that the sample MSFT call breaks even at $445.25.
- **Margin** — Show the maintenance cushion for three different user-entered house rates on the same selected stocks. Confirm that doubling the rate doubles required equity while leaving the actual loan unchanged.
- **Risk** — Let me save stress scenarios under custom names and compare their impact on equity and the maintenance cushion. Keep current holdings unchanged.

The original workshop below focuses on the Stocks tab. The supplied multi-account app also keeps other accounts and the portfolio risk view independent of stock filters.

## Build the stock tracker in six prompts

The supplied app already implements the core workflow. To **customize it**, start with the short prompt below. To **practice building from scratch**, make a second folder in VS Code and copy just `sample_portfolio.csv`, `pyproject.toml`, `uv.lock`, `.python-version` and `.streamlit` into it. Use the six prompts in order in the same AI coding chat.

## First change to try on the finished app

> Add a “Gainers / Losers / All” filter to Folio. Make it work together with the sector and stock filters. Update the total value, charts, holdings table and scenario together. Keep Export CSV for the full portfolio. Include this filter in Clear filters. Add a test and show me what changed in plain English.

**Check** — The sample should have five gainers and two losers. Selecting losers should leave JPM and JNJ with a combined value of $7,530.75 and a loss of $691.25.

## 1. Read the CSV

> I am a beginner using VS Code and uv on Windows ARM. Keep my existing Python pin and lockfile. Read sample_portfolio.csv and explain each field. Build portfolio.py to load UTF-8 CSVs and validate the input. Allow fractional shares, reject duplicate tickers, and explain invalid rows clearly. Calculate cost, market value, unrealized gain and return on cost. Use decimal arithmetic. Add tests and run them.

**Check** — Seven stocks, $30,445.25 cost, $34,456.75 value, $4,011.50 gain and 13.18% return. Use the total gain divided by total cost.

## 2. Generate the Streamlit app

> Create app.py using Streamlit. Load my sample by default and show four summary figures across the top. Add CSV import with a preview and explicit confirmation, plus an option to restore the sample. Use only local processing and make clear that prices are manually entered in USD. Tell me how to run the app in VS Code.

**Check** — Run `uv run --locked streamlit run app.py`. Try a CSV missing the Price column. The app should explain the problem and leave the previous holdings intact.

## 3. Add charts, filters and a table

> Add a donut chart for portfolio allocation, with a switch between stock and sector. Add a ranked horizontal bar chart for returns, switchable to dollar gains and losses. Show a sortable holdings table. Allow filtering by sector and ticker together, with Clear filters and an empty state. Update every total and chart when a filter changes.

**Check** — Technology should show two stocks worth $15,404.00. Add a V ticker filter to see the empty state. Clear both filters to get all seven rows back.

## 4. Improve the experience

> Keep the dashboard readable on a laptop. Make gains and losses distinguishable by signs as well as color. Add an editor for updating prices and adding or removing stocks. Give me a Save changes button and an Export CSV button. Explain how to keep edits between sessions. Make the exported file valid for reimport and test that round trip.

**Check** — Raise the sample MSFT price by $5. With 20 shares, the value should rise by $100. Export, reload and reimport. Restore the sample before the next step.

## 5. Explore a scenario

> Add a what-if section. Let me select one visible stock and move its price from minus 100% to plus 100%. Show the hypothetical price, change in value, new portfolio value and return. Keep the original prices, chart data and exports unchanged. Test a zero-price scenario.

**Check** — A 10% rise in MSFT adds $850, for a scenario value of $35,306.75. The main portfolio stays at $34,456.75.

## 6. Optional summary

> Add a brief plain-language summary of the filtered holdings. Show how many stocks are above and below cost, and name the largest holding and its weight. Use only calculated values. Keep it local, handle ties and zero values, and avoid predictions or buy/sell advice.

**Check** — The sample has five stocks above cost, two below and Microsoft at 24.7% of market value.

**Optional AI experiment** — For a writing exercise, give a coding assistant only these fictional figures.

> In two sentences, explain this example to a beginner. Seven stocks have a cost of $30,445.25 and a value of $34,456.75. Five are above cost and two below. The largest stock accounts for 24.7%. Use only these figures. Avoid forecasts and recommendations.

Compare the answer with the dashboard. The included app builds its summary directly from the calculations and requires no model or API key.

