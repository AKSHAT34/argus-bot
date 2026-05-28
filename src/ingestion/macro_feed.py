"""
Macro Feed — FII/DII data, India VIX, Nifty index levels, USD/INR, crude oil.
Fetches from NSE with yfinance fallbacks. Caches FII/DII when NSE is blocked.
Stores to SQLite table `macro`.
"""
import logging
import sqlite3
from datetime import datetime, timedelta
from typing import Dict, Optional

import pandas as pd
import yfinance as yf

from config.settings import DB_PATH
from config.stocks import INDEX_TICKERS

logger = logging.getLogger("ingestion.macro_feed")


def _yf_close(symbol: str) -> Optional[float]:
    """Helper: fetch latest close price from yfinance for a single symbol."""
    try:
        data = yf.download(symbol, period="5d", progress=False)
        if data.empty:
            return None
        if isinstance(data.columns, pd.MultiIndex):
            data.columns = data.columns.get_level_values(0)
        return round(float(data["Close"].dropna().iloc[-1]), 2)
    except Exception as e:
        logger.debug("yfinance fetch for %s failed: %s", symbol, e)
        return None


def _cached_fii_dii() -> Dict[str, Optional[float]]:
    """Fetch last known non-NULL FII/DII values from the DB."""
    result = {"fii_net": None, "dii_net": None}
    try:
        conn = sqlite3.connect(DB_PATH)
        row = conn.execute(
            "SELECT fii_net, dii_net FROM macro "
            "WHERE fii_net IS NOT NULL ORDER BY date DESC LIMIT 1"
        ).fetchone()
        conn.close()
        if row:
            result["fii_net"] = row[0]
            result["dii_net"] = row[1]
            logger.info("Using cached FII/DII: FII=%.2f, DII=%.2f",
                        result["fii_net"] or 0, result["dii_net"] or 0)
    except Exception as e:
        logger.debug("FII/DII cache lookup failed: %s", e)
    return result


def fetch_macro_data() -> Optional[dict]:
    """
    Fetch macro indicators from REAL sources:
    - India VIX from NSE
    - Nifty 50 close from NSE
    - USD/INR from forex
    - Crude oil (Brent) from commodities
    - FII/DII from NSE

    Returns dict ready for SQLite storage.
    """
    today = datetime.now().strftime("%Y-%m-%d")
    record = {
        "date": today,
        "vix": None,
        "fii_net": None,
        "dii_net": None,
        "nifty_close": None,
        "usdinr": None,
        "crude_usd": None,
    }

    # ── NSE Data (VIX, Nifty, FII/DII) ─────────────────────────────
    try:
        from src.ingestion.nse_fetcher import run_nse_data_cycle
        nse_data = run_nse_data_cycle()

        # India VIX
        if nse_data.get('india_vix'):
            record["vix"] = round(nse_data['india_vix']['last'], 2)

        # Nifty 50
        if nse_data.get('nifty'):
            record["nifty_close"] = round(nse_data['nifty']['last'], 2)

        # FII/DII
        if nse_data.get('fii_dii'):
            record["fii_net"] = nse_data['fii_dii']['fii_net']
            record["dii_net"] = nse_data['fii_dii']['dii_net']

        logger.info("NSE data fetched: VIX=%.2f, Nifty=%.2f, FII=%.2f, DII=%.2f",
                     record["vix"] or 0, record["nifty_close"] or 0,
                     record["fii_net"] or 0, record["dii_net"] or 0)

    except Exception as e:
        logger.warning("NSE data fetch failed: %s — will try yfinance fallbacks", e)

    # ── yfinance fallback for VIX ──────────────────────────────────
    if record["vix"] is None:
        logger.info("VIX missing from NSE — falling back to yfinance ^INDIAVIX")
        vix_val = _yf_close("^INDIAVIX")
        if vix_val is not None:
            record["vix"] = vix_val
            logger.info("VIX from yfinance: %.2f", vix_val)

    # ── yfinance fallback for Nifty close ──────────────────────────
    if record["nifty_close"] is None:
        logger.info("Nifty close missing from NSE — falling back to yfinance ^NSEI")
        nifty_val = _yf_close("^NSEI")
        if nifty_val is not None:
            record["nifty_close"] = nifty_val
            logger.info("Nifty close from yfinance: %.2f", nifty_val)

    # ── FII/DII fallback: use last cached values from DB ───────────
    if record["fii_net"] is None or record["dii_net"] is None:
        logger.info("FII/DII missing from NSE — using cached values from DB")
        cached = _cached_fii_dii()
        if record["fii_net"] is None:
            record["fii_net"] = cached["fii_net"]
        if record["dii_net"] is None:
            record["dii_net"] = cached["dii_net"]

    # ── USD/INR ────────────────────────────────────────────────────
    try:
        usdinr_val = _yf_close("USDINR=X")
        if usdinr_val is not None:
            record["usdinr"] = usdinr_val
            logger.info("USD/INR: %.2f", record["usdinr"])
    except Exception as e:
        logger.error("USD/INR fetch failed: %s", e)

    # ── Crude Oil (Brent) ──────────────────────────────────────────
    try:
        crude_val = _yf_close("BZ=F")
        if crude_val is not None:
            record["crude_usd"] = crude_val
            logger.info("Crude Oil: $%.2f", record["crude_usd"])
    except Exception as e:
        logger.error("Crude oil fetch failed: %s", e)

    # Log final state — always return best-effort data, never None
    if record["vix"] is None or record["nifty_close"] is None:
        logger.warning(
            "Critical macro data still missing after fallbacks — "
            "VIX=%s, Nifty=%s. Returning best-effort record.",
            record["vix"], record["nifty_close"],
        )

    return record


def store_macro(record: dict) -> int:
    """Store macro snapshot to SQLite. Upserts on date."""
    if not record:
        return 0

    conn = sqlite3.connect(DB_PATH)
    try:
        conn.execute(
            """INSERT OR REPLACE INTO macro
               (date, vix, fii_net, dii_net, nifty_close, usdinr, crude_usd)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (record["date"], record["vix"], record["fii_net"],
             record["dii_net"], record["nifty_close"],
             record["usdinr"], record["crude_usd"]),
        )
        conn.commit()
    finally:
        conn.close()

    logger.info("✓ Stored macro snapshot for %s", record["date"])
    return 1


def run_macro_feed() -> int:
    """Full macro cycle: fetch + store. Returns 1 on success, 0 on failure."""
    record = fetch_macro_data()
    if not record:
        logger.error("Macro feed failed - no data to store")
        return 0
    return store_macro(record)
