"""
Trade Logger — Logs every trade decision with full feature vector + outcome.
Dual log: structured JSON file + human-readable console.
"""
import json
import logging
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional

from config.settings import LOGS_DIR

logger = logging.getLogger("execution.trade_logger")

TRADE_JSON_LOG = LOGS_DIR / "trade_decisions.jsonl"


def log_trade_decision(
    ticker: str,
    action: str,
    confidence: float,
    features: Dict[str, float] = None,
    sizing: dict = None,
    reason: str = "",
    outcome: dict = None,
):
    """
    Log a complete trade decision with all context.
    """
    record = {
        "timestamp": datetime.now().isoformat(),
        "ticker": ticker,
        "action": action,
        "confidence": round(confidence, 4),
        "reason": reason,
        "sizing": sizing or {},
        "features_summary": _summarise_features(features) if features else {},
        "outcome": outcome or {},
    }

    # Append to JSONL file
    try:
        with open(TRADE_JSON_LOG, "a") as f:
            f.write(json.dumps(record) + "\n")
    except Exception as e:
        logger.error("Failed to write trade log: %s", e)

    # Human-readable log
    logger.info(
        "DECISION: %s %s | conf=%.2f | reason=%s",
        action, ticker, confidence, reason
    )


def _summarise_features(features: Dict[str, float]) -> dict:
    """Extract most important features for logging."""
    summary_keys = [
        "t_rsi", "t_macd_signal", "t_ema_signal",
        "sentiment_score", "d_volume_ratio", "d_52w_proximity",
    ]
    return {k: features.get(k, 0) for k in summary_keys}


def get_recent_decisions(n: int = 50) -> List[dict]:
    """Read last N trade decisions from the log."""
    if not TRADE_JSON_LOG.exists():
        return []

    decisions = []
    try:
        with open(TRADE_JSON_LOG) as f:
            for line in f:
                line = line.strip()
                if line:
                    decisions.append(json.loads(line))
    except Exception as e:
        logger.error("Failed to read trade log: %s", e)

    return decisions[-n:]
