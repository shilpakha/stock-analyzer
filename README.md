# Stock Analyzer

A local dashboard for Indian (NSE/BSE) and global shares, using free Yahoo Finance data. The Nifty lists come from NSE. No API key is needed, except for the optional AI summaries.

## Run

    cd F:\Tutorial\stock-analyzer
    .\.venv\Scripts\python.exe -m streamlit run app.py

First-time setup on another computer:

    py -m venv .venv
    .\.venv\Scripts\python.exe -m pip install -r requirements.txt

## Files

- `data.py`: fetches data. Change only this file to switch source.
- `analysis.py`: indicators, risk figures, checklist rules and default limits.
- `app.py`: starts the app and its five pages.
- `views/my_portfolio.py`: holdings, profit or loss, and watchlist.
- `portfolio.py`: portfolio calculations. `export.py`: Excel files.
- `store.py`: saves your purchases, watchlist, alerts and checklist limits in `user_data/portfolio.json`.
  That file stays on this computer and is not uploaded to GitHub, so back it up yourself.
- `cached.py`, `panels.py`: cached data and controls shared by the pages.
- `ui.py`, `assets/` and `.streamlit/config.toml`: the look (colours, fonts, cards, light and dark themes).
- `views/stock.py`: full analysis of one stock.
- `views/screener.py`: ranks the Nifty 50, 100, 200 or 500 by the checklist. `scans.py` keeps each day's figures.
- `views/strategy.py` and `backtest.py`: test a price rule on past prices.
- `views/my_alerts.py`, `alerts.py` and `check_alerts.py`: alerts, and the script that sends them to Telegram.
- `valuation.py`: P/E history and fair value. `ai.py`: AI summaries.
- `tests/`: run with `.\.venv\Scripts\python.exe -m pytest`.

## Alerts

Alerts are checked when you open the Alerts page, or when this runs:

    .\.venv\Scripts\python.exe check_alerts.py

The Alerts page explains how to have them sent to Telegram. Keep the bot token in the
`TELEGRAM_BOT_TOKEN` environment variable, never in a file here.

## AI summaries

These use Claude (model `claude-opus-5-6`), which is paid for through a Claude Console account.
Anthropic keeps requests to this model for 30 days. To sign in, once:

    ant auth login   # or set ANTHROPIC_API_KEY, ant CLI: https://platform.claude.com/docs/en/cli-sdks-libraries/cli/quickstart

## Limits

- `yfinance` is an unofficial library. Yahoo can delay, limit or change the data, and its terms
  are for personal use. Use a licensed feed for a public or commercial product.
- The checklist uses general rules of thumb. It is not investment advice.
