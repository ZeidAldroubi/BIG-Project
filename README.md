# Brown Investment Group Portfolio Management Tool

An intelligent, Streamlit-powered portfolio management workstation for tracking multiple investment books, valuing long and short positions, understanding performance, and turning an investment thesis into an evidence-backed monitoring workflow.

The application combines a transparent CSV ledger with live Yahoo Finance data, portfolio accounting, risk analytics, dividend estimates, and an optional GPT-powered advisor. It is designed to make an investment portfolio easier to inspect, explain, and manage from one browser-based dashboard.

## What It Offers

### Multi-portfolio oversight

- Manage any number of named portfolios from one application.
- See an all-portfolio overview with total cash, total P&L, aggregate NAV, and estimated dividends.
- Open a dedicated tab for every portfolio.
- Compare portfolio growth against SPY on a normalized, indexed-to-100 chart.
- Switch charts between weekly Monday observations and daily observations.
- Review aggregate growth and aggregate drawdown across all portfolios.

### Complete portfolio accounting

- Track starting cash, current cash, signed market value, and net asset value (NAV).
- Calculate realized and unrealized P&L.
- Maintain transaction history with dates, tickers, share counts, prices, and amounts.
- Support the full trade lifecycle:
	- `buy` opens or increases a long position.
	- `sell` reduces or closes a long position.
	- `short` opens or increases a short position.
	- `cover` buys back and reduces or closes a short position.
	- `dividend` records a cash dividend.
- Track open lots and realized lot-level matches.
- Select FIFO or LIFO matching for realized P&L calculations.
- Display average cost, current price, market value, unrealized P&L, position side, and net shares by ticker.
- Represent short exposure explicitly with negative shares and signed market value.

### Two ways to establish a portfolio

**Ledger-complete mode** is for portfolios with full historical activity. Enter the opening cash balance and all subsequent trades and dividends.

**Snapshot-start mode** is for portfolios where historical transactions are unavailable. Set an as-of date and opening cash, then establish current holdings through baseline lots. Baseline lots support both long and short positions, entry price, acquisition date, and open share count. Only transactions after the snapshot boundary affect the tracked activity.

### Data quality and accounting controls

- Prevent negative cash balances, keeping the model free of margin loans.
- Reject sells when there are not enough long shares.
- Reject covers when there are not enough short shares.
- Prevent snapshot portfolios from accepting transactions before their as-of date.
- Normalize ticker symbols, dates, numeric fields, and supported transaction types when loading data.
- Validate new manual transactions and bulk imports before they are saved.
- Keep public views read-only while reserving edits for authenticated administrators.

### Performance and risk analytics

For each portfolio, the dashboard can provide:

- Daily or weekly NAV history built from cash flows, open positions, and historical prices.
- Relative performance versus SPY, indexed to 100 at the start of each series.
- Drawdown from the running NAV peak.
- Beta versus SPY.
- Annualized alpha versus SPY.
- R-squared and observation count for the benchmark comparison.
- Rolling 26-period beta.
- Rolling 26-period annualized alpha.
- Holdings and open-lot tables for audit-friendly inspection.

### Exposure and attribution analysis

- Allocation by sector using Yahoo Finance metadata.
- Allocation by sector and industry.
- Exposure weights based on absolute exposure, which keeps long and short portfolios interpretable.
- Cash included as its own allocation category.
- A ticker-level contribution table combining:
	- unrealized P&L,
	- realized P&L,
	- recorded dividends,
	- total contribution.
- Visual contribution charts and sector allocation charts.

### Dividend intelligence

- Pull historical dividend-per-share events from Yahoo Finance.
- Estimate dividend cash accrual using long shares held on each dividend date.
- Roll dividend events up by quarter.
- Show estimated dividend totals per portfolio and across the entire platform.
- Display dividend event and quarterly summary tables.

### Manual transaction management

- Add trades and dividends through guided forms.
- Automatically suggest the Yahoo Finance closing price on or before a selected transaction date.
- Keep the suggested price editable.
- Refresh the recommended historical close on demand.
- Delete selected transactions after validation.
- Use an optional ticker for dividend records and enter the cash amount directly.

### Bulk CSV importing

- Upload historical transactions for the active portfolio.
- Preview parsed rows before importing.
- Choose `Append` to add imported activity or `Replace` to replace that portfolio's transaction history.
- Automatically fill missing trade prices using Yahoo Finance's close on or before the transaction date.
- Accept comma-formatted numbers and parenthesized values such as `(30)`.
- Show invalid or unpriced rows separately with a reason.
- Validate the complete candidate portfolio before committing the import.

Expected upload columns:

| Column | Required | Description |
| --- | --- | --- |
| `TICKER` | Yes | Security symbol, such as `AAPL` or `SPY` |
| `TRANSACTION TYPE` | Yes | `buy`, `sell`, `short`, or `cover` |
| `DATE` | Yes | Transaction date |
| `SHARE COUNT` | Yes | Positive share count |
| `PRICE` | No | Trade price; filled from Yahoo Finance when blank |

### Thesis-driven AI monitoring

The optional AI Advisor connects a portfolio's stated investment thesis with current portfolio and market context. For each portfolio, an administrator can configure:

- An investment thesis, including catalysts and invalidation conditions.
- Risk posture: `conservative`, `balanced`, or `aggressive`.
- Investment horizon from 1 to 3,650 days.
- Monitoring interval from 5 minutes to 24 hours.
- A local timezone.
- A local end-of-day summary hour.
- Monitoring enabled or disabled.

Each analysis gives the advisor access to:

- Current cash, NAV, signed market value, realized P&L, and unrealized P&L.
- Five-day and twenty-day portfolio NAV returns.
- The largest holdings by absolute market value.
- Recent one-day, five-day, and twenty-day ticker returns.
- Recent news for the most relevant holdings.
- The configured risk level, horizon, and thesis.

The advisor returns a normalized decision with:

- `ADD`, `HOLD`, `REDUCE`, or `SELL` action.
- Confidence score.
- Thesis alignment: supports, neutral, or contradicts.
- A detailed summary and decision rationale.
- At least five thesis-linked reasons when supplied by the model.
- Key risks.
- Items to watch next.
- Evidence with source type, ticker, detail, and direct URLs where available.

Monitoring can be run manually or automatically. The dashboard creates alerts on the first run, when the recommended action changes, and once per local end-of-day after the configured hour when the action is unchanged. The latest recommendation, rationale, evidence, position entry-versus-current pricing, relevant news, and an alerts feed are all visible inside Streamlit.

The AI integration also records the last run, last action, confidence, decision payload, summary, next eligible run, and error or cooldown information. API rate-limit and authentication failures receive cooldown handling instead of repeatedly retrying immediately.

### Access control and backup

- Single-password administrator login using a Streamlit secret.
- Public mode is explicitly read-only.
- Admin mode unlocks portfolio, transaction, baseline-lot, and AI settings management.
- Optional logo branding from `biglogo-white.png`.
- Download a ZIP backup containing portfolio definitions, transactions, baseline lots, AI theses, AI alerts, and AI advisor state.

## How to Run

### Requirements

- Python 3.10 or newer recommended.
- Internet access for Yahoo Finance market data and optional OpenAI analysis.
- A Streamlit-compatible environment.

Install the dependencies:

```bash
pip install -r requirements.txt
```

Start the website:

```bash
streamlit run app.py
```

Streamlit will print a local URL, normally `http://localhost:8501`.

## Streamlit Secrets

Create `.streamlit/secrets.toml` for administrator access and optional AI analysis:

```toml
ADMIN_PASSWORD = "replace-with-a-strong-password"
OPENAI_API_KEY = "replace-with-your-openai-api-key"
OPENAI_MODEL = "gpt-5"
```

`ADMIN_PASSWORD` enables the protected editing mode. `OPENAI_API_KEY` is only required for the AI Advisor. The model defaults to `gpt-5` if `OPENAI_MODEL` is not supplied.

## Data Files

The app stores its state as CSV files beside `app.py`:

- `portfolios.csv`: portfolio names, start modes, as-of dates, and starting cash.
- `transactions.csv`: trades and dividend records.
- `baseline_lots.csv`: opening long or short lots for snapshot portfolios.
- `ai_theses.csv`: thesis and monitoring configuration per portfolio.
- `ai_alerts.csv`: generated AI alerts and evidence.
- `ai_advisor_state.csv`: latest decision, run state, cooldowns, and errors.

Missing files are created logically with the expected columns, and the built-in backup tool packages the complete set for portability.

## Recommended Workflow

1. Start the Streamlit app and log in as an administrator.
2. Create a portfolio with its starting cash and tracking mode.
3. Use ledger-complete mode for full history, or snapshot-start mode with baseline lots for an existing account.
4. Add transactions manually or import a validated CSV.
5. Review NAV, P&L, exposures, attribution, dividends, drawdown, and benchmark statistics in the public tabs.
6. Add a thesis and enable AI monitoring when an OpenAI key is configured.
7. Run a manual analysis or leave the AI Advisor tab open for interval-based monitoring and alerts.
8. Download periodic ZIP backups from the admin area.

## Important Modeling Notes

- Market prices and security metadata come from Yahoo Finance and depend on third-party availability.
- Prices are adjusted daily closes; the dashboard is not a real-time trading terminal.
- The application does not connect to a brokerage and does not place, modify, or execute orders.
- Dividend accrual estimates use long shares only. Short borrow costs and dividends-in-lieu are not modeled.
- The no-negative-cash rule means margin borrowing is not represented.
- AI recommendations are analytical outputs, not financial advice or automatically executed trade instructions.
- Automatic AI checks run while the Streamlit dashboard page is open and auto-refresh is active.
- CSV files are the source of truth, so protect them and use the backup download before making major changes.

## Technology

- [Streamlit](https://streamlit.io/) for the interactive web application.
- [Pandas](https://pandas.pydata.org/) and [NumPy](https://numpy.org/) for data processing and accounting.
- [yfinance](https://github.com/ranaroussi/yfinance) for market prices, dividends, news, and sector metadata.
- Matplotlib and Streamlit charts for visualization.
- OpenAI Responses API for optional thesis-aware monitoring.