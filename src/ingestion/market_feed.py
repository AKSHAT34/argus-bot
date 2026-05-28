"""
Market Feed — Fetches OHLCV data for all Nifty 100 tickers.
Source: yfinance (free, reliable baseline)
Fallback: per-ticker retry when batch download fails
Stores to SQLite table `ohlcv`.
"""
import logging
import sqlite3
import time
from datetime import datetime, timedelta
from typing import Optional

import pandas as pd
import yfinance as yf

from config.settings import DB_PATH
from config.stocks import NIFTY_100, INDEX_TICKERS

logger = logging.getLogger("ingestion.market_feed")


def fetch_ohlcv(
    tickers: list = None,
    period: str = "5d",
    interval: str = "5m",
) -> pd.DataFrame:
    """
    Fetch OHLCV data for the given tickers.

    Args:
        tickers: List of ticker symbols. Defaults to NIFTY_100.
        period: yfinance period string (e.g. '5d', '1mo').
        interval: Candle interval (e.g. '5m', '1d').

    Returns:
        DataFrame with columns: ticker, timestamp, open, high, low, close, volume
    """
    if tickers is None:
        tickers = NIFTY_100

    logger.info("Fetching OHLCV for %d tickers (period=%s, interval=%s)",
                len(tickers), period, interval)

    all_rows = []

    # Batch download — yfinance supports multiple tickers at once
    try:
        data = yf.download(
            tickers=tickers,
            period=period,
            interval=interval,
            group_by="ticker",
            progress=False,
            threads=True,
        )

        if data.empty:
            logger.warning("No OHLCV data returned")
            return pd.DataFrame()

        for ticker in tickers:
            try:
                if len(tickers) == 1:
                    df = data.copy()
                else:
                    df = data[ticker].copy()

                if isinstance(df.columns, pd.MultiIndex):
                    df.columns = df.columns.get_level_values(0)

                df = df.dropna(subset=["Close"])
                if df.empty:
                    continue

                for ts, row in df.iterrows():
                    all_rows.append({
                        "ticker": ticker,
                        "timestamp": ts.isoformat(),
                        "open": float(row.get("Open", 0)),
                        "high": float(row.get("High", 0)),
                        "low": float(row.get("Low", 0)),
                        "close": float(row.get("Close", 0)),
                        "volume": float(row.get("Volume", 0)),
                    })
            except Exception as e:
                logger.debug("Skipping %s: %s", ticker, e)
                continue

    except Exception as e:
        logger.error("Batch OHLCV fetch failed: %s", e)

    # ── Per-ticker fallback for missing tickers ────────────────────
    fetched_tickers = set(r["ticker"] for r in all_rows)
    missing_tickers = [t for t in tickers if t not in fetched_tickers]

    if missing_tickers:
        logger.warning(
            "Batch download missed %d/%d tickers — retrying individually",
            len(missing_tickers), len(tickers),
        )
        for ticker in missing_tickers:
            for attempt in range(1, 4):  # up to 3 attempts
                try:
                    single = yf.download(
                        ticker,
                        period=period,
                        interval=interval,
                        progress=False,
                    )
                    if single.empty:
                        raise ValueError("empty result")

                    if isinstance(single.columns, pd.MultiIndex):
                        single.columns = single.columns.get_level_values(0)

                    single = single.dropna(subset=["Close"])
                    if single.empty:
                        raise ValueError("no valid rows after dropna")

                    for ts, row in single.iterrows():
                        all_rows.append({
                            "ticker": ticker,
                            "timestamp": ts.isoformat(),
                            "open": float(row.get("Open", 0)),
                            "high": float(row.get("High", 0)),
                            "low": float(row.get("Low", 0)),
                            "close": float(row.get("Close", 0)),
                            "volume": float(row.get("Volume", 0)),
                        })
                    break  # success — move to next ticker

                except Exception as e:
                    logger.debug(
                        "Individual fetch %s attempt %d failed: %s",
                        ticker, attempt, e,
                    )
                    if attempt < 3:
                        time.sleep(2)

            else:
                logger.warning("Ticker %s failed after 3 individual attempts", ticker)

    result = pd.DataFrame(all_rows)
    logger.info("Fetched %d OHLCV rows for %d tickers",
                len(result), result["ticker"].nunique() if not result.empty else 0)
    return result


def fetch_index_data(period: str = "5d", interval: str = "5m") -> pd.DataFrame:
    """Fetch OHLCV for index tickers (Nifty 50, Bank Nifty, etc.)."""
    index_tickers = list(INDEX_TICKERS.values())
    return fetch_ohlcv(tickers=index_tickers, period=period, interval=interval)


def store_ohlcv(df: pd.DataFrame) -> int:
    """
    Store OHLCV data to SQLite. Upserts (INSERT OR REPLACE).

    Returns:
        Number of rows inserted.
    """
    if df.empty:
        return 0

    conn = sqlite3.connect(DB_PATH)
    rows_written = 0

    try:
        for _, row in df.iterrows():
            conn.execute(
                """INSERT OR REPLACE INTO ohlcv
                   (ticker, timestamp, open, high, low, close, volume)
                   VALUES (?, ?, ?, ?, ?, ?, ?)""",
                (row["ticker"], row["timestamp"],
                 row["open"], row["high"], row["low"],
                 row["close"], row["volume"]),
            )
            rows_written += 1
        conn.commit()
    finally:
        conn.close()

    logger.info("Stored %d OHLCV rows to DB", rows_written)
    return rows_written


def run_market_feed():
    """Full market feed cycle: fetch + store."""
    df = fetch_ohlcv(period="1d", interval="5m")
    stored = store_ohlcv(df)

    idx_df = fetch_index_data(period="1d", interval="5m")
    idx_stored = store_ohlcv(idx_df)

    logger.info("Market feed complete: %d stock rows, %d index rows",
                stored, idx_stored)
    return stored + idx_stored
