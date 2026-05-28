"""
Pattern Memory — The bot's trading journal.
Stores every trade's 41-feature vector + outcome.
SQLite table `pattern_memory`.
This is the core feedback loop that enables self-learning.
"""
import json
import logging
import sqlite3
import uuid
from datetime import datetime
from typing import Dict, List, Optional

from config.settings import DB_PATH

logger = logging.getLogger("ml.pattern_memory")


def record_trade_entry(
    ticker: str,
    features: Dict[str, float],
    strategy_tag: str = "",
    regime: str = "",
) -> str:
    """
    Record a trade entry with its full feature vector.

    Returns:
        trade_id (UUID string)
    """
    trade_id = str(uuid.uuid4())[:12]
    entry_price = features.get("entry_price", 0)

    conn = sqlite3.connect(DB_PATH)
    try:
        conn.execute(
            """INSERT INTO pattern_memory
               (trade_id, ticker, entry_ts, features_json, strategy_tag, regime, entry_price)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (trade_id, ticker, datetime.now().isoformat(),
             json.dumps(features), strategy_tag, regime, round(entry_price, 2)),
        )
        conn.commit()
    finally:
        conn.close()

    logger.info("Pattern recorded: %s %s [%s] @ Rs %.2f", trade_id, ticker, strategy_tag, entry_price)
    return trade_id


def record_trade_exit(trade_id: str, outcome_pct: float, exit_price: float = 0):
    """Write back the outcome when a trade closes."""
    conn = sqlite3.connect(DB_PATH)
    try:
        conn.execute(
            """UPDATE pattern_memory
               SET exit_ts = ?, outcome_pct = ?, exit_price = ?
               WHERE trade_id = ?""",
            (datetime.now().isoformat(), outcome_pct, round(exit_price, 2), trade_id),
        )
        conn.commit()
    finally:
        conn.close()

    result = "WIN" if outcome_pct > 0 else "LOSS"
    logger.info("Trade %s closed: %.2f%% (%s) @ Rs %.2f", trade_id, outcome_pct, result, exit_price)


def get_all_completed_trades() -> List[dict]:
    """Get all trades that have both entry and exit."""
    conn = sqlite3.connect(DB_PATH)
    try:
        rows = conn.execute(
            """SELECT trade_id, ticker, entry_ts, exit_ts,
                      features_json, outcome_pct, strategy_tag, regime
               FROM pattern_memory
               WHERE exit_ts IS NOT NULL AND outcome_pct IS NOT NULL
               ORDER BY exit_ts DESC"""
        ).fetchall()
    finally:
        conn.close()

    trades = []
    for row in rows:
        trades.append({
            "trade_id": row[0],
            "ticker": row[1],
            "entry_ts": row[2],
            "exit_ts": row[3],
            "features": json.loads(row[4]) if row[4] else {},
            "outcome_pct": row[5],
            "strategy_tag": row[6],
            "regime": row[7],
        })

    return trades


def get_winning_trades() -> List[dict]:
    """Get only winning trades for strategy clustering."""
    all_trades = get_all_completed_trades()
    return [t for t in all_trades if t["outcome_pct"] > 0]


def get_trade_stats() -> dict:
    """Get summary statistics from the pattern memory."""
    conn = sqlite3.connect(DB_PATH)
    try:
        total = conn.execute("SELECT COUNT(*) FROM pattern_memory").fetchone()[0]
        completed = conn.execute(
            "SELECT COUNT(*) FROM pattern_memory WHERE exit_ts IS NOT NULL"
        ).fetchone()[0]
        wins = conn.execute(
            "SELECT COUNT(*) FROM pattern_memory WHERE outcome_pct > 0"
        ).fetchone()[0]
        losses = conn.execute(
            "SELECT COUNT(*) FROM pattern_memory WHERE outcome_pct IS NOT NULL AND outcome_pct <= 0"
        ).fetchone()[0]
        avg_win = conn.execute(
            "SELECT AVG(outcome_pct) FROM pattern_memory WHERE outcome_pct > 0"
        ).fetchone()[0] or 0
        avg_loss = conn.execute(
            "SELECT AVG(outcome_pct) FROM pattern_memory WHERE outcome_pct <= 0 AND outcome_pct IS NOT NULL"
        ).fetchone()[0] or 0
    finally:
        conn.close()

    win_rate = (wins / completed * 100) if completed > 0 else 0

    return {
        "total_trades": total,
        "completed": completed,
        "open": total - completed,
        "wins": wins,
        "losses": losses,
        "win_rate": round(win_rate, 1),
        "avg_win_pct": round(avg_win, 2),
        "avg_loss_pct": round(avg_loss, 2),
    }
