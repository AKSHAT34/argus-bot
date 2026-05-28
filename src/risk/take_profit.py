"""
Take Profit — Tiered exits: T1 at 1.5× risk, T2 at 2.5× risk.
Optional momentum extension if ML confidence stays high.
"""
import logging
from typing import Dict, List, Optional

from config.settings import (
    T1_REWARD_MULTIPLE, T2_REWARD_MULTIPLE,
    MOMENTUM_EXTENSION_CONFIDENCE,
)

logger = logging.getLogger("risk.take_profit")


def calculate_targets(entry_price: float, stop_price: float) -> dict:
    """
    Calculate take-profit targets from entry and stop.

    T1 = entry + 1.5 × risk (close 50%)
    T2 = entry + 2.5 × risk (close remaining)
    """
    risk_per_share = abs(entry_price - stop_price)

    t1_price = entry_price + (T1_REWARD_MULTIPLE * risk_per_share)
    t2_price = entry_price + (T2_REWARD_MULTIPLE * risk_per_share)

    return {
        "t1_price": round(t1_price, 2),
        "t2_price": round(t2_price, 2),
        "t1_pct_close": 0.50,  # Close 50% at T1
        "t2_pct_close": 1.00,  # Close remaining at T2
        "risk_per_share": round(risk_per_share, 2),
        "risk_reward_t1": T1_REWARD_MULTIPLE,
        "risk_reward_t2": T2_REWARD_MULTIPLE,
    }


def check_all_targets(broker) -> List[str]:
    """
    Check all open positions for target hits.
    Executes partial or full exits.
    """
    actioned = []

    for ticker, pos in broker.positions.items():
        if pos["qty"] <= 0:
            continue

        current_price = pos.get("current_price", pos["avg_price"])
        targets = pos.get("targets")
        if not targets:
            continue

        t1 = targets["t1_price"]
        t2 = targets["t2_price"]
        t1_hit = pos.get("t1_hit", False)

        # ── T2 Hit: close remaining position ───────────────────
        if current_price >= t2:
            logger.info("T2 HIT: %s — price %.2f ≥ target %.2f",
                         ticker, current_price, t2)
            try:
                broker.sell(ticker, pos["qty"], reason="TAKE_PROFIT_T2")
                actioned.append(ticker)
            except Exception as e:
                logger.error("T2 sell failed for %s: %s", ticker, e)
            continue

        # ── T1 Hit: close 50% ──────────────────────────────────
        if not t1_hit and current_price >= t1:
            logger.info("T1 HIT: %s — price %.2f ≥ target %.2f",
                         ticker, current_price, t1)
            qty_to_sell = max(1, int(pos["qty"] * targets["t1_pct_close"]))
            try:
                broker.sell(ticker, qty_to_sell, reason="TAKE_PROFIT_T1")
                pos["t1_hit"] = True

                # Move stop to breakeven after T1
                pos["stop_price"] = pos["avg_price"]
                logger.info("Stop moved to breakeven for %s: %.2f",
                             ticker, pos["avg_price"])

                actioned.append(ticker)
            except Exception as e:
                logger.error("T1 sell failed for %s: %s", ticker, e)

    return actioned
