"""
Fundamentals — Fetches quarterly results, financial ratios, and filings.
Sources: yfinance (free tier), with structure ready for Screener.in/Tickertape.
Stores to SQLite table `fundamentals`.
"""
import logging
import sqlite3
from datetime import datetime
from typing import Dict, List, Optional

import yfinance as yf

from config.settings import DB_PATH
from config.stocks import NIFTY_100

logger = logging.getLogger("ingestion.fundamentals")


def fetch_fundamentals(tickers: list = None) -> List[dict]:
    """
    Fetch fundamental data for each stock.
    Uses yfinance .info for ratios and .quarterly_financials for earnings.

    Returns:
        List of dicts with fundamental metrics per stock.
    """
    if tickers is None:
        tickers = NIFTY_100

    results = []
    today = datetime.now().strftime("%Y-%m-%d")

    for ticker_symbol in tickers:
        try:
            ticker = yf.Ticker(ticker_symbol)
            info = ticker.info or {}

            record = {
                "ticker": ticker_symbol,
                "report_date": today,
                "pe": info.get("trailingPE") or info.get("forwardPE"),
                "pb": info.get("priceToBook"),
                "roe": info.get("returnOnEquity"),
                "roce": info.get("returnOnAssets"),  # Proxy — true ROCE needs manual calc
                "debt_eq": info.get("debtToEquity"),
                "rev_growth_qoq": info.get("revenueGrowth"),
                "rev_growth_yoy": info.get("revenueGrowth"),
                "pat_margin": info.get("profitMargins"),
                "ebitda_margin": info.get("ebitdaMargins"),
                "ev_ebitda": info.get("enterpriseToEbitda"),
                "current_ratio": info.get("currentRatio"),
                "promoter_holding": None,  # Requires NSE data
                "fii_holding": info.get("heldPercentInstitutions"),
                "pledge_pct": None,  # Requires NSE data
                "earnings_surprise": info.get("earningsQuarterlyGrowth"),
            }

            # Convert percentages (yfinance returns as decimals like 0.15)
            for key in ["roe", "roce", "rev_growth_qoq", "rev_growth_yoy",
                        "pat_margin", "ebitda_margin"]:
                if record[key] is not None:
                    record[key] = round(record[key] * 100, 2)

            if record["debt_eq"] is not None:
                record["debt_eq"] = round(record["debt_eq"] / 100, 2)

            results.append(record)
            logger.debug("Fundamentals fetched for %s", ticker_symbol)

        except Exception as e:
            logger.debug("Fundamentals failed for %s: %s", ticker_symbol, e)
            continue

    logger.info("Fetched fundamentals for %d / %d stocks", len(results), len(tickers))
    return results


def store_fundamentals(records: List[dict]) -> int:
    """Store fundamental records to SQLite. Upserts."""
    if not records:
        return 0

    conn = sqlite3.connect(DB_PATH)
    rows = 0

    try:
        for r in records:
            conn.execute(
                """INSERT OR REPLACE INTO fundamentals
                   (ticker, report_date, pe, pb, roe, roce, debt_eq,
                    rev_growth_qoq, rev_growth_yoy, pat_margin, ebitda_margin,
                    ev_ebitda, current_ratio, promoter_holding, fii_holding,
                    pledge_pct, earnings_surprise)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (r["ticker"], r["report_date"], r["pe"], r["pb"], r["roe"],
                 r["roce"], r["debt_eq"], r["rev_growth_qoq"],
                 r["rev_growth_yoy"], r["pat_margin"], r["ebitda_margin"],
                 r["ev_ebitda"], r["current_ratio"], r["promoter_holding"],
                 r["fii_holding"], r["pledge_pct"], r["earnings_surprise"]),
            )
            rows += 1
        conn.commit()
    finally:
        conn.close()

    logger.info("Stored %d fundamental records", rows)
    return rows


def run_fundamentals_feed():
    """Full fundamentals cycle: fetch + store."""
    records = fetch_fundamentals()
    stored = store_fundamentals(records)
    return stored
