# Stock Analyzer

A local dashboard for Indian (NSE/BSE) and global shares, using free Yahoo Finance data. The Nifty 50 list comes from NSE. No API key needed.

## Run

    cd F:\Tutorial\stock-analyzer
    .\.venv\Scripts\python.exe -m streamlit run app.py

First-time setup on another computer:

    py -m venv .venv
    .\.venv\Scripts\python.exe -m pip install -r requirements.txt

## Files

- `data.py`: fetches data. Change only this file to switch source.
- `analysis.py`: indicators, risk figures and the checklist limits.
- `app.py`: starts the app and its two pages.
- `views/stock.py`: full analysis of one stock.
- `views/screener.py`: ranks all Nifty 50 companies by the checklist.
- `tests/`: run with `.\.venv\Scripts\python.exe -m pytest`.

## Limits

- `yfinance` is an unofficial library. Yahoo can delay, limit or change the data, and its terms
  are for personal use. Use a licensed feed for a public or commercial product.
- The checklist uses general rules of thumb. It is not investment advice.
