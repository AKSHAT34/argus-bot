"""
Swing Filter — Flags swing trades and enforces 2-week max hold.
"""
import logging
from datetime import datetime, timedelta
from typing import Dict, List

from config.settings import SWING_MAX_HOLD_DAYS

logger = logging.getLogger("decision.swing_filter")


def tag_swing_trade(ticker: str, entry_date: datetime = None) -> dict:
    """Tag a trade as swing with entry and max exit dates."""
    entry = entry_date or datetime.now()
    max_exit = entry + timedelta(days=SWING_MAX_HOLD_DAYS)

    return {
        "ticker": ticker,
        "is_swing": True,
        "entry_date": entry.isoformat(),
        "max_exit_date": max_exit.isoformat(),
        "days_remaining": SWING_MAX_HOLD_DAYS,
    }


def check_swing_expiry(broker) -> List[str]:
    """
    Check all open swing positions and return tickers that need forced exit.
    """
    expired = []
    now = datetime.now()

    for ticker, pos in broker.positions.items():
        if pos["qty"] <= 0:
            continue

        swing_data = pos.get("swing_data")
        if not swing_data or not swing_data.get("is_swing"):
            continue

        max_exit = datetime.fromisoformat(swing_data["max_exit_date"])
        if now >= max_exit:
            expired.append(ticker)
            logger.info("Swing expired: %s — max hold reached", ticker)

    return expired


def update_swing_days(broker) -> None:
    """Update days_remaining for all swing positions."""
    now = datetime.now()

    for ticker, pos in broker.positions.items():
        swing_data = pos.get("swing_data")
        if not swing_data or not swing_data.get("is_swing"):
            continue

        max_exit = datetime.fromisoformat(swing_data["max_exit_date"])
        days_left = (max_exit - now).days
        swing_data["days_remaining"] = max(0, days_left)
