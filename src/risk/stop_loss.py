"""
Stop Loss — Smart trailing profit lock + ATR trailing + hard stops.

As price moves up:
  1. Stop loss ratchets into profit territory (profit lock tiers)
  2. Target extends upward (so you ride winners longer)
  3. ML confidence and regime influence how tight the trail is

Example: Buy at ₹7, target ₹12, stop ₹5.50
  → Price hits ₹9 (+28%): stop locks at ₹7.10 (breakeven+), target stays ₹12
  → Price hits ₹11 (+57%): stop locks at ₹8.50 (+21%), target extends to ₹13
  → Price reverses to ₹8.50: closed at +21% profit (never a loss)
"""
import logging
from datetime import datetime
from typing import Dict, List, Optional, Tuple

from config.settings import (
    HARD_STOP_LOSS_PCT, TIME_STOP_DAYS, MAX_HOLD_DAYS,
    PROFIT_LOCK_TIERS, TARGET_EXTENSION_THRESHOLD, TARGET_EXTENSION_FACTOR,
)
from config.indicators import ATR_TRAIL_MULTIPLIER

logger = logging.getLogger("risk.stop_loss")


def calculate_initial_stop(entry_price: float, atr: float) -> float:
    """Initial stop = entry - 2 × ATR, floored at 4%."""
    atr_stop = entry_price - (2.0 * atr)
    hard_floor = entry_price * (1 - HARD_STOP_LOSS_PCT)
    return max(atr_stop, hard_floor)


def calculate_initial_target(entry_price: float, atr: float) -> float:
    """Initial target = entry + 3 × ATR."""
    return entry_price + (3.0 * atr)


def compute_profit_lock_stop(
    entry_price: float,
    current_price: float,
    intelligence: dict = None,
) -> float:
    """
    Intelligence-driven profit lock. The lock tiers shift based on:
      - ML ensemble confidence → high confidence = wider gap (let it run)
      - FinBERT sentiment → positive news = wider, negative = tighter
      - MiroFish sector signal → bullish sector = wider, bearish = tighter
      - Regime → bull = wider, bear = tighter
      - Cognitive memory → similar past trades won big = wider

    Returns the minimum stop price (profit floor).
    """
    if entry_price <= 0:
        return 0.0

    profit_pct = (current_price - entry_price) / entry_price
    if profit_pct < 0.02:
        return 0.0  # No lock below +2%

    # Base tiers (default)
    base_tiers = PROFIT_LOCK_TIERS  # [(0.02, 0.005), (0.03, 0.015), ...]

    # Intelligence multiplier: how much of the profit to lock
    # 1.0 = use base tiers as-is
    # >1.0 = tighter lock (protect more profit)
    # <1.0 = wider lock (let it run more)
    lock_tightness = 1.0

    if intelligence:
        # ML confidence: high = let it run (wider), low = protect (tighter)
        conf = intelligence.get("confidence", 0.5)
        if conf > 0.6:
            lock_tightness *= 0.85  # 15% wider — ML says stock is strong
        elif conf < 0.35:
            lock_tightness *= 1.20  # 20% tighter — ML is uncertain

        # FinBERT sentiment
        sentiment = intelligence.get("sentiment", 0.0)
        if sentiment > 0.3:
            lock_tightness *= 0.90  # Positive news — give room
        elif sentiment < -0.3:
            lock_tightness *= 1.15  # Negative news — protect fast

        # MiroFish sector signal
        mirofish_adj = intelligence.get("mirofish_sector", 0.0)
        if mirofish_adj > 0.05:
            lock_tightness *= 0.90  # Sector bullish
        elif mirofish_adj < -0.05:
            lock_tightness *= 1.15  # Sector bearish

        # Regime
        regime = intelligence.get("regime", "NEUTRAL")
        if regime == "BULL_TREND":
            lock_tightness *= 0.85
        elif regime == "BEAR_TREND":
            lock_tightness *= 1.25

        # Cognitive: similar past trades
        similar_win_rate = intelligence.get("similar_win_rate", 0.5)
        if similar_win_rate > 0.7:
            lock_tightness *= 0.90  # Past similar trades won — let it run
        elif similar_win_rate < 0.3:
            lock_tightness *= 1.15  # Past similar trades lost — protect

        # Days held: older positions should lock tighter
        days_held = intelligence.get("days_held", 0)
        if days_held > 5:
            lock_tightness *= 1.10  # Getting old — take profits

    # Clamp tightness to reasonable range
    lock_tightness = max(0.6, min(1.5, lock_tightness))

    # Apply tightness to base tiers
    lock_stop = 0.0
    for threshold, base_lock_pct in base_tiers:
        if profit_pct >= threshold:
            # Adjusted lock: tighter = lock more profit, wider = lock less
            adjusted_lock = base_lock_pct * lock_tightness
            # But never lock more than (profit - 0.5%) to leave room
            max_lock = profit_pct - 0.005
            adjusted_lock = min(adjusted_lock, max_lock)
            lock_stop = entry_price * (1 + adjusted_lock)

    return lock_stop


def compute_smart_trail(
    current_price: float,
    entry_price: float,
    atr: float,
    confidence: float = 0.5,
    regime: str = "NEUTRAL",
    days_held: int = 0,
) -> float:
    """
    Smart trailing stop that uses ML confidence and regime.
    
    High confidence + Bull regime → wider trail (let winners run)
    Low confidence + Bear regime → tighter trail (protect profits)
    Longer hold → tighter trail (take what you have)
    """
    # Base trail: 1.5 × ATR from current price
    base_multiplier = ATR_TRAIL_MULTIPLIER  # 1.5

    # Confidence adjustment: high confidence = wider trail
    if confidence > 0.6:
        conf_adj = 1.2  # 20% wider trail for high confidence
    elif confidence < 0.35:
        conf_adj = 0.7  # 30% tighter for low confidence
    else:
        conf_adj = 1.0

    # Regime adjustment
    regime_adj = {"BULL_TREND": 1.15, "NEUTRAL": 1.0, "BEAR_TREND": 0.8}.get(regime, 1.0)

    # Time decay: tighten trail as position ages (after day 3)
    time_adj = max(0.7, 1.0 - (max(0, days_held - 3) * 0.05))

    effective_multiplier = base_multiplier * conf_adj * regime_adj * time_adj
    trail_stop = current_price - (effective_multiplier * atr)

    return trail_stop


def update_trailing_stop(
    current_price: float,
    current_stop: float,
    atr: float,
    entry_price: float,
    confidence: float = 0.5,
    regime: str = "NEUTRAL",
    days_held: int = 0,
    ticker: str = "",
) -> float:
    """
    Update stop using intelligence from all layers.
    Gathers live signals from FinBERT, MiroFish, cognitive memory.
    Stop only ratchets UP, never down.
    """
    # Build intelligence dict from all available layers
    intelligence = {
        "confidence": confidence,
        "regime": regime,
        "days_held": days_held,
        "sentiment": 0.0,
        "mirofish_sector": 0.0,
        "similar_win_rate": 0.5,
    }

    # Pull FinBERT sentiment for this ticker
    if ticker:
        try:
            from src.ml.finbert_sentiment import get_finbert
            fb = get_finbert()
            if fb.is_available:
                # Check if we have recent news sentiment cached in features
                import sqlite3, json
                from config.settings import DB_PATH
                conn = sqlite3.connect(DB_PATH)
                row = conn.execute(
                    "SELECT features_json FROM features WHERE ticker=? ORDER BY timestamp DESC LIMIT 1",
                    (ticker,)
                ).fetchone()
                conn.close()
                if row:
                    feat = json.loads(row[0]) if row[0] else {}
                    intelligence["sentiment"] = feat.get("sentiment_score", 0.0)
        except Exception:
            pass

    # Pull MiroFish sector adjustment
    if ticker:
        try:
            from src.mirofish.strategy_optimizer import _mirofish_cache
            from config.stocks import get_sector
            sector = get_sector(ticker)
            sector_sentiment = _mirofish_cache.get("sector_sentiment", {})
            intelligence["mirofish_sector"] = sector_sentiment.get(sector, 0.0)
        except Exception:
            pass

    # Pull cognitive memory (similar past trade outcomes)
    if ticker:
        try:
            import sqlite3
            from config.settings import DB_PATH
            conn = sqlite3.connect(DB_PATH)
            # Find closed trades for same ticker
            rows = conn.execute(
                "SELECT outcome_pct FROM pattern_memory WHERE ticker=? AND exit_ts IS NOT NULL",
                (ticker,)
            ).fetchall()
            conn.close()
            if rows:
                wins = sum(1 for r in rows if (r[0] or 0) > 0)
                intelligence["similar_win_rate"] = wins / len(rows)
        except Exception:
            pass

    # 1. Smart ATR trail (ML-adjusted)
    smart_trail = compute_smart_trail(
        current_price, entry_price, atr, confidence, regime, days_held
    )

    # 2. Intelligence-driven profit lock
    profit_lock = compute_profit_lock_stop(entry_price, current_price, intelligence)

    # 3. Hard floor (never lose more than 4%)
    hard_floor = entry_price * (1 - HARD_STOP_LOSS_PCT)

    # Take the highest of all three
    new_stop = max(smart_trail, profit_lock, hard_floor)

    # Never lower the stop
    return max(new_stop, current_stop)


def update_target(
    current_price: float,
    current_target: float,
    entry_price: float,
    atr: float,
) -> float:
    """
    Extend target when price approaches it.
    When price reaches 80% of the way to target, extend target by 20%.
    """
    if current_target <= entry_price or entry_price <= 0:
        return current_target

    progress = (current_price - entry_price) / (current_target - entry_price)

    if progress >= TARGET_EXTENSION_THRESHOLD:
        new_target = current_target * TARGET_EXTENSION_FACTOR
        if new_target > current_target:
            logger.info("Target extended: %.2f → %.2f (price at %.2f, %.0f%% progress)",
                        current_target, new_target, current_price, progress * 100)
            return new_target

    return current_target


def check_time_stop(entry_date: datetime, entry_price: float, current_price: float) -> Tuple[bool, str]:
    """
    Time-based exit rules:
    1. Dead money (5 days, <1% move) → close
    2. Hard max hold (10 days) → close regardless
    
    Returns (triggered, reason)
    """
    days_held = (datetime.now() - entry_date).days

    # Hard max hold
    if days_held >= MAX_HOLD_DAYS:
        pnl = (current_price - entry_price) / entry_price * 100
        logger.info("MAX HOLD triggered: %d days, P&L %.1f%%", days_held, pnl)
        return True, "MAX_HOLD"

    # Dead money rule
    if days_held >= TIME_STOP_DAYS:
        price_change = abs(current_price - entry_price) / entry_price
        if price_change < 0.01:
            logger.info("TIME STOP: %.2f → %.2f (%.1f%% in %d days)",
                        entry_price, current_price, price_change * 100, days_held)
            return True, "TIME_STOP"

    return False, ""


def check_all_stops(broker) -> List[str]:
    """
    Check all open positions for stop/target/time hits.
    Uses ML confidence and regime for smart trailing.
    """
    triggered = []

    # Get current regime for smart trailing
    regime = "NEUTRAL"
    try:
        from src.decision.regime_detector import regime_detector
        regime = regime_detector.detect()
    except Exception:
        pass

    for ticker, pos in broker.positions.items():
        if pos["qty"] <= 0:
            continue

        current_price = pos.get("current_price", pos["avg_price"])
        stop_price = pos.get("stop_price", 0)
        target_price = pos.get("target_price", 0)
        entry_price = pos["avg_price"]
        atr = pos.get("atr", entry_price * 0.02)
        confidence = pos.get("confidence", 0.5)

        # Calculate days held
        days_held = 0
        entry_date = pos.get("entry_date")
        if entry_date:
            if isinstance(entry_date, str):
                entry_date = datetime.fromisoformat(entry_date)
            days_held = (datetime.now() - entry_date).days

        # ── Target Hit ─────────────────────────────────────────
        if target_price > 0 and current_price >= target_price:
            pnl = (current_price - entry_price) / entry_price * 100
            logger.info("TARGET HIT: %s — price %.2f ≥ target %.2f (+%.1f%%)",
                        ticker, current_price, target_price, pnl)
            triggered.append(ticker)
            continue

        # ── Price Stop Hit ─────────────────────────────────────
        if stop_price > 0 and current_price <= stop_price:
            pnl = (current_price - entry_price) / entry_price * 100
            reason = "PROFIT_LOCK" if stop_price > entry_price else "STOP_LOSS"
            logger.info("%s: %s — price %.2f ≤ stop %.2f (%.1f%%)",
                        reason, ticker, current_price, stop_price, pnl)
            triggered.append(ticker)
            continue

        # ── Time Stop ──────────────────────────────────────────
        if entry_date:
            time_hit, time_reason = check_time_stop(entry_date, entry_price, current_price)
            if time_hit:
                triggered.append(ticker)
                continue

        # ── Update trailing stop (smart + intelligence) ────────
        new_stop = update_trailing_stop(
            current_price, stop_price, atr, entry_price,
            confidence, regime, days_held, ticker
        )
        if new_stop > stop_price:
            old_stop = stop_price
            pos["stop_price"] = new_stop
            # Log significant stop movements
            if entry_price > 0:
                old_pct = (old_stop - entry_price) / entry_price * 100
                new_pct = (new_stop - entry_price) / entry_price * 100
                if new_stop > entry_price and old_stop <= entry_price:
                    logger.info("PROFIT LOCKED: %s stop moved above entry: %.2f → %.2f (+%.1f%%)",
                                ticker, old_stop, new_stop, new_pct)
                elif abs(new_pct - old_pct) > 0.5:
                    logger.debug("Trail: %s stop %.2f → %.2f (%.1f%% → %.1f%%)",
                                ticker, old_stop, new_stop, old_pct, new_pct)

        # ── Update target (extend if approaching) ─────────────
        if target_price > 0:
            new_target = update_target(current_price, target_price, entry_price, atr)
            if new_target > target_price:
                pos["target_price"] = new_target

    if triggered:
        for ticker in triggered:
            try:
                broker.sell(ticker, broker.positions[ticker]["qty"], reason="STOP_LOSS")
            except Exception as e:
                logger.error("Stop sell failed for %s: %s", ticker, e)

    return triggered
