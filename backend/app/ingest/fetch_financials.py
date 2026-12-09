import time
import yfinance as yf
from pathlib import Path
from datetime import datetime
from typing import Dict, Any, List

from app.config import UNIVERSE_TICKERS


def render_statement_to_text(df, statement_name: str, ticker: str) -> str:
    if df is None or df.empty:
        return ""

    lines = [f"{statement_name} for {ticker}"]
    lines.append("=" * 60)

    for idx, row in df.iterrows():
        row_parts = [str(idx)]
        for col in df.columns:
            val = row[col]
            if pd_not_null(val):
                row_parts.append(f"{col} | {val}")
        if len(row_parts) > 1:
            lines.append(" | ".join(row_parts))

    return "\n".join(lines)


def pd_not_null(val) -> bool:
    try:
        import pandas as pd
        return pd.notna(val)
    except Exception:
        return val is not None


def fetch_financials_for_ticker(ticker: str) -> List[Dict[str, Any]]:
    results = []
    try:
        tk = yf.Ticker(ticker)

        statements = [
            ("income_statement_annual", tk.income_stmt),
            ("income_statement_quarterly", tk.quarterly_income_stmt),
            ("balance_sheet_annual", tk.balance_sheet),
            ("balance_sheet_quarterly", tk.quarterly_balance_sheet),
            ("cash_flow_annual", tk.cashflow),
            ("cash_flow_quarterly", tk.quarterly_cashflow),
        ]

        for name, df in statements:
            if df is not None and not df.empty:
                text = render_statement_to_text(df, name.replace("_", " ").title(), ticker)
                if text:
                    latest_date = str(df.columns[0]) if len(df.columns) > 0 else datetime.now().strftime("%Y-%m-%d")
                    results.append({
                        "title": f"{ticker} {name}",
                        "text": text,
                        "published_at": latest_date,
                        "source_type": "financials",
                        "trust": 2,
                        "source_name": "Yahoo Finance via yfinance",
                        "url": f"https://finance.yahoo.com/quote/{ticker}/financials",
                        "declared_type": name,
                    })

        info = getattr(tk, "info", {})
        if info:
            lines = [f"Company Info for {ticker}", "=" * 60]
            for k, v in info.items():
                if v is not None:
                    lines.append(f"{k}: {v}")
            results.append({
                "title": f"{ticker} Company Info",
                "text": "\n".join(lines),
                "published_at": datetime.now().strftime("%Y-%m-%d"),
                "source_type": "financials",
                "trust": 2,
                "source_name": "Yahoo Finance via yfinance",
                "url": f"https://finance.yahoo.com/quote/{ticker}/profile",
                "declared_type": "company_info",
            })

    except Exception as e:
        print(f"Error fetching financials for {ticker}: {e}")

    return results


def fetch_all_financials() -> List[Dict[str, Any]]:
    all_docs = []
    for ticker in UNIVERSE_TICKERS:
        print(f"Fetching financials for {ticker}...")
        docs = fetch_financials_for_ticker(ticker)
        all_docs.extend(docs)
        time.sleep(1)
    return all_docs


if __name__ == "__main__":
    docs = fetch_all_financials()
    print(f"Fetched {len(docs)} financial documents")