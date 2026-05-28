"""
Hybrid Position Sizer — Kelly + confidence buckets for profit maximization.
Sizes positions aggressively within risk limits to maximize returns during
the learning phase (₹50K paper portfolio).
"""
import logging

from config.settings import (
    MAX_POSITION_PCT, MAX_OPEN_RISK_PCT, HARD_STOP_LOSS_PCT,
)

logger = logging.getLogger("decision.position_sizer")

# Confidence buckets — aligned with trading thresholds (0.50 bull)
HIGH_CONFIDENCE_THRESHOLD = 0.60    # High conviction
MEDIUM_CONFIDENCE_THRESHOLD = 0.50  # Medium conviction (matches CONFIDENCE_THRESHOLD_BULL)

# Allocation percentages of portfolio per trade — AGGRESSIVE for compounding
HIGH_ALLOC_PCT = 0.20       # 20% of portfolio for high confidence
MEDIUM_ALLOC_PCT = 0.15     # 15% for medium
LOW_ALLOC_PCT = 0.08        # 8% for low but valid signals

MIN_EXECUTION_QTY = 1


def _clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def calculate_position_size(
    portfolio_value: float,
    entry_price: float,
    stop_price: float,
    confidence: float = 0.6,
    current_risk_pct: float = 0.0,
    ticker: str = "UNKNOWN",
    force_min_execution: bool = False,
) -> dict:
    """
    Calculate position size to maximize profit within risk limits.

    Sizing logic:
    - confidence >= 0.50: deploy 15% of portfolio (aggressive)
    - confidence >= 0.35: deploy 10% of portfolio
    - confidence < 0.35:  deploy 5% of portfolio (still meaningful)
    - Never exceed MAX_POSITION_PCT (5%) per single stock
    - Never exceed remaining open-risk budget (15% total)
    - Minimum 1 share if risk allows
    """
    if entry_price <= 0 or stop_price <= 0 or portfolio_value <= 0:
        return {"qty": 0, "reason": "Invalid inputs"}

    stop_distance = abs(entry_price - stop_price)
    if stop_distance == 0:
        # Fallback: use 2% of price as stop distance
        stop_distance = entry_price * 0.02
        stop_price = entry_price - stop_distance

    # Cap stop distance at hard stop loss %
    if stop_distance / entry_price > HARD_STOP_LOSS_PCT:
        stop_distance = entry_price * HARD_STOP_LOSS_PCT
        stop_price = entry_price - stop_distance

    # Risk budget check
    remaining_risk_budget = (MAX_OPEN_RISK_PCT - current_risk_pct) * portfolio_value
    if remaining_risk_budget <= 0:
        return {"qty": 0, "reason": "Risk budget exhausted"}

    risk_cap_qty = int(remaining_risk_budget / stop_distance)
    if risk_cap_qty < 1:
        return {"qty": 0, "reason": "Remaining risk budget below 1 share"}

    # Determine allocation based on confidence
    if confidence >= HIGH_CONFIDENCE_THRESHOLD:
        alloc_pct = HIGH_ALLOC_PCT
        bucket = "high"
    elif confidence >= MEDIUM_CONFIDENCE_THRESHOLD:
        alloc_pct = MEDIUM_ALLOC_PCT
        bucket = "medium"
    else:
        alloc_pct = LOW_ALLOC_PCT
        bucket = "low"

    # Calculate target position value
    target_value = portfolio_value * alloc_pct

    # Kelly criterion boost for high-edge trades
    edge = max(0.01, confidence - 0.30)  # Edge above the threshold
    kelly_boost = 1.0 + edge  # 1.0x to 1.7x multiplier
    target_value = target_value * min(kelly_boost, 1.5)  # Cap at 1.5x

    # Cap at MAX_POSITION_PCT of portfolio
    max_position_value = portfolio_value * MAX_POSITION_PCT
    target_value = min(target_value, max_position_value)

    # Enforce minimum Rs 5,000 investment per trade
    target_value = max(target_value, 5000.0)

    # Calculate quantity
    raw_qty = target_value / entry_price
    calculated_qty = int(raw_qty)

    # Ensure at least 1 share
    if calculated_qty < 1:
        calculated_qty = 1

    # Apply risk cap
    final_qty = min(calculated_qty, risk_cap_qty)

    # Minimum execution guarantee
    min_execution_applied = False
    if final_qty < 1 and risk_cap_qty >= 1:
        if force_min_execution or confidence >= 0.30:
            final_qty = MIN_EXECUTION_QTY
            min_execution_applied = True

    if final_qty < 1:
        return {"qty": 0, "reason": "Position too small after risk checks"}

    actual_value = final_qty * entry_price
    risk_amount = final_qty * stop_distance

    result = {
        "qty": final_qty,
        "entry_price": round(entry_price, 2),
        "stop_price": round(stop_price, 2),
        "position_value": round(actual_value, 2),
        "risk_amount": round(risk_amount, 2),
        "risk_pct_of_portfolio": round(risk_amount / portfolio_value * 100, 2),
        "position_pct_of_portfolio": round(actual_value / portfolio_value * 100, 2),
        "kelly_boost": round(kelly_boost, 2),
        "edge": round(edge, 4),
        "allocation_bucket": bucket,
        "allocation_pct": round(alloc_pct * 100, 2),
        "calculated_qty": round(raw_qty, 2),
        "min_execution_applied": min_execution_applied,
        "risk_cap_qty": risk_cap_qty,
    }

    logger.info(
        "SIZING: %s conf=%.2f bucket=%s alloc=%.0f%% kelly=%.1fx → %d shares @ ₹%.0f = ₹%.0f (%.1f%% of portfolio)",
        ticker, confidence, bucket, alloc_pct * 100, kelly_boost,
        final_qty, entry_price, actual_value,
        actual_value / portfolio_value * 100,
    )

    return result


def calculate_atr_stop(entry_price: float, atr: float, direction: str = "LONG") -> float:
    """Calculate initial stop loss using ATR. Stop = entry - 2×ATR for longs."""
    from config.indicators import ATR_STOP_MULTIPLIER

    if direction == "LONG":
        return entry_price - (ATR_STOP_MULTIPLIER * atr)
    else:
        return entry_price + (ATR_STOP_MULTIPLIER * atr)
