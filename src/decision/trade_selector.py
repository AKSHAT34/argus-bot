"""
Trade Selector — Decides which ranked signals to act on.
Checks: existing positions, portfolio heat, sector concentration, swing filter,
        strategy archetype ranking (avoid demoted patterns).
Emits TradeSignal objects to the execution layer.
"""
import logging
from typing import Dict, List, Optional

from config.settings import (
    MAX_POSITION_PCT, MAX_OPEN_RISK_PCT, MAX_SECTOR_PCT,
    MAX_CORRELATED_POSITIONS, CONFIDENCE_THRESHOLD_BULL,
    BROKERAGE_PER_ORDER, DB_PATH,
)
import json
from config.stocks import get_sector

logger = logging.getLogger("decision.trade_selector")

# Minimum stock price to trade — below this, fees eat the profit
# At Rs 500, round-trip fee is ~8.2% (Rs 41). A +10% win nets only +1.8%.
MIN_ENTRY_PRICE = 1000.0
MIN_INVESTMENT = 5000.0  # Minimum Rs 5,000 per trade


class TradeSignal:
    """Signal to pass to the execution layer."""

    def __init__(self, ticker: str, action: str, confidence: float,
                 signal_type: str, hold_days: int, features: dict = None):
        self.ticker = ticker
        self.action = action          # BUY, ADD, HOLD, SKIP
        self.confidence = confidence
        self.signal_type = signal_type
        self.hold_days = hold_days
        self.features = features or {}

    def __repr__(self):
        return f"TradeSignal({self.action} {self.ticker} conf={self.confidence:.2f})"


def select_trades(
    ranked_stocks: List[dict],
    broker,
    max_new_entries: int = 5,
) -> List[TradeSignal]:
    """
    Filter ranked stocks through all checks and emit trade signals.

    Args:
        ranked_stocks: Sorted list from stock_ranker
        broker: PaperBroker instance (for position/cash info)
        max_new_entries: Max new positions per cycle

    Returns:
        List of TradeSignal objects
    """
    signals = []
    new_entries = 0
    portfolio_value = broker.get_portfolio_value()

    for stock in ranked_stocks:
        if new_entries >= max_new_entries:
            break

        ticker = stock["ticker"]
        confidence = stock["confidence_score"]
        signal_type = stock["signal_type"]
        hold_days = stock["hold_days"]

        # Skip AVOID / HOLD signals
        if signal_type in ("AVOID", "HOLD"):
            continue

        # ── Check 0: Minimum price filter (fee protection) ────────
        # Use cached price from features (built earlier in cycle) instead of yfinance
        current_price_est = 0
        stock_features = stock.get("features", {})
        if stock_features:
            # Try to get price from the features built this cycle
            for price_key in ["entry_price", "current_price"]:
                if stock_features.get(price_key, 0) > 0:
                    current_price_est = stock_features[price_key]
                    break
        
        # If no cached price, check DB features
        if current_price_est <= 0:
            try:
                import sqlite3 as _sq
                _conn = _sq.connect(DB_PATH)
                _row = _conn.execute(
                    "SELECT features_json FROM features WHERE ticker = ? ORDER BY timestamp DESC LIMIT 1",
                    (ticker,)
                ).fetchone()
                _conn.close()
                if _row:
                    _feat = json.loads(_row[0]) if _row[0] else {}
                    # Use the close price from technical indicators
                    for k in ["t_close", "current_price", "entry_price"]:
                        if _feat.get(k, 0) > 0:
                            current_price_est = _feat[k]
                            break
            except Exception:
                pass

        # Last resort: yfinance (only if nothing else worked)
        if current_price_est <= 0:
            try:
                import yfinance as yf_check
                import pandas as pd_check
                pdata = yf_check.download(ticker, period="1d", progress=False)
                if not pdata.empty:
                    if isinstance(pdata.columns, pd_check.MultiIndex):
                        pdata.columns = pdata.columns.get_level_values(0)
                    current_price_est = float(pdata["Close"].iloc[-1])
            except Exception:
                pass

        if 0 < current_price_est < MIN_ENTRY_PRICE:
            logger.debug("Price too low for %s (Rs %.0f) — skipping", ticker, current_price_est)
            continue

        # ── Check 0b: Minimum investment amount ───────────────────
        # Ensure we can deploy at least Rs 5,000 on this stock
        if current_price_est > 0:
            min_qty = max(1, int(MIN_INVESTMENT / current_price_est))
            min_cost = min_qty * current_price_est
            if min_cost > broker.cash * 0.6:  # Don't use more than 60% of cash on one trade
                logger.debug("Can't meet min investment for %s (need Rs %.0f, have Rs %.0f)",
                             ticker, min_cost, broker.cash)
                continue

        # ── Check 1: Already in position? ──────────────────────────
        if ticker in broker.positions:
            pos = broker.positions[ticker]
            if pos["qty"] > 0:
                # Already holding — check if should add
                if confidence >= 0.80 and pos["qty"] * pos["avg_price"] < portfolio_value * MAX_POSITION_PCT:
                    signals.append(TradeSignal(
                        ticker, "ADD", confidence, signal_type, hold_days
                    ))
                else:
                    signals.append(TradeSignal(
                        ticker, "HOLD", confidence, signal_type, hold_days
                    ))
                continue

        # ── Check 2: Portfolio heat (total open risk) ──────────────
        total_risk = _calculate_portfolio_risk(broker, portfolio_value)
        if total_risk >= MAX_OPEN_RISK_PCT:
            logger.info("Portfolio heat limit reached (%.1f%%) — skipping %s",
                        total_risk * 100, ticker)
            continue

        # ── Check 3: Sector concentration ──────────────────────────
        sector = get_sector(ticker)
        sector_exposure = _calculate_sector_exposure(broker, sector, portfolio_value)
        if sector_exposure >= MAX_SECTOR_PCT:
            logger.debug("Sector limit reached for %s — skipping %s", sector, ticker)
            continue

        # ── Check 4: Max correlated positions ──────────────────────
        same_sector_count = _count_sector_positions(broker, sector)
        if same_sector_count >= MAX_CORRELATED_POSITIONS:
            logger.debug("Max correlated positions in %s — skipping %s", sector, ticker)
            continue

        # ── Check 5: Sufficient cash ───────────────────────────────
        if broker.cash < portfolio_value * 0.02:  # Need at least 2% cash
            logger.info("Low cash — stopping new entries")
            break

        # ── Check 6: Strategy archetype — skip demoted patterns ────
        features = stock.get("features", {})
        if features and _is_demoted_archetype(features):
            logger.info("Demoted strategy archetype — skipping %s", ticker)
            continue

        # ── Check 7: Fee-adjusted expected return ──────────────────
        if not _is_fee_worthy(confidence, stock.get("features", {})):
            logger.info("Expected return after fees is negative — skipping %s (conf=%.2f)",
                        ticker, confidence)
            continue

        # ── Check 8: LLM Evaluation — the brain decides ───────────
        llm_decision = None
        try:
            from src.decision.llm_evaluator import evaluate_trade
            from src.ingestion.geopolitical_feed import get_latest_impact
            geo = get_latest_impact()
            geo_score = geo.get("ticker_impact", {}).get(ticker, 0.0)
            sent_score = features.get("sentiment_score", 0.0) if features else 0.0

            # Recent win rate
            recent_wr = 50.0
            try:
                from src.ml.pattern_memory import get_trade_stats
                stats = get_trade_stats()
                recent_wr = stats.get("win_rate", 50.0)
            except Exception:
                pass

            llm_decision = evaluate_trade(
                ticker=ticker,
                features=features,
                confidence=confidence,
                portfolio_value=portfolio_value,
                cash_available=broker.cash,
                open_positions=len(broker.positions),
                recent_win_rate=recent_wr,
                geo_impact=geo_score,
                sentiment=sent_score,
                entry_price=features.get("entry_price", 0) if features else 0,
            )

            if llm_decision.get("action") == "SKIP":
                logger.info("LLM says SKIP %s — %s", ticker, llm_decision.get("reasoning", "")[:60])
                continue

            # LLM approved — use its conviction and sizing
            confidence = llm_decision.get("conviction", confidence)
            hold_days = llm_decision.get("hold_days", hold_days)

        except Exception as e:
            logger.debug("LLM evaluation skipped for %s: %s", ticker, e)

        # All checks passed — emit BUY signal
        signal = TradeSignal(
            ticker, "BUY", confidence, signal_type, hold_days,
            features=stock.get("features"),
        )
        # Attach LLM decision for downstream use (position sizing, targets)
        if llm_decision:
            signal.llm_decision = llm_decision
        signals.append(signal)
        new_entries += 1

    logger.info("Trade selector: %d signals (%d BUY, %d ADD, %d HOLD)",
                len(signals),
                sum(1 for s in signals if s.action == "BUY"),
                sum(1 for s in signals if s.action == "ADD"),
                sum(1 for s in signals if s.action == "HOLD"))

    return signals


def _is_fee_worthy(confidence: float, features: Dict[str, float]) -> bool:
    """
    Check if a trade's expected return after fees is positive.
    Expected return = P(win) * win_return + P(loss) * loss_return - fee_cost
    
    With 10% target and 4% stop:
    - Win return = +10%, Loss return = -4%
    - Fee cost ≈ brokerage/entry_price + STT + slippage (both sides)
    - For avg entry ~₹2500: fee ≈ 1.7%
    - Breakeven WR ≈ 41%
    
    We use confidence as a proxy for win probability.
    Skip if expected net return < 0.
    """
    from config.settings import BROKERAGE_PER_ORDER, ROUND_TRIP_CHARGES_PCT, SLIPPAGE_PCT

    # Estimate entry price from features (or use a conservative default)
    entry_price = features.get("entry_price", 0)
    if entry_price <= 0:
        # Use a conservative estimate — higher price = lower fee %
        entry_price = 1000.0  # Conservative: makes fee % higher

    # Fee as percentage of entry
    fee_pct = (
        (BROKERAGE_PER_ORDER * 2 / entry_price * 100)
        + (ROUND_TRIP_CHARGES_PCT * 100)
        + (SLIPPAGE_PCT * 2 * 100)
    )

    # Expected return: confidence = probability of hitting +10% target
    # (1 - confidence) = probability of hitting -4% stop or time stop
    win_return = 10.0 - fee_pct
    loss_return = -4.0 - fee_pct
    expected = confidence * win_return + (1 - confidence) * loss_return

    return expected > 0


def _calculate_portfolio_risk(broker, portfolio_value: float) -> float:
    """Calculate total open risk as fraction of portfolio."""
    if portfolio_value <= 0:
        return 1.0

    total_risk = 0.0
    for ticker, pos in broker.positions.items():
        if pos["qty"] > 0:
            # Approximate risk as position size × typical stop distance (4%)
            position_value = pos["qty"] * pos.get("current_price", pos["avg_price"])
            total_risk += position_value * 0.04

    return total_risk / portfolio_value


def _calculate_sector_exposure(broker, sector: str, portfolio_value: float) -> float:
    """Calculate sector exposure as fraction of portfolio."""
    if portfolio_value <= 0:
        return 1.0

    sector_value = 0.0
    for ticker, pos in broker.positions.items():
        if pos["qty"] > 0 and get_sector(ticker) == sector:
            sector_value += pos["qty"] * pos.get("current_price", pos["avg_price"])

    return sector_value / portfolio_value


def _count_sector_positions(broker, sector: str) -> int:
    """Count open positions in a sector."""
    return sum(
        1 for ticker, pos in broker.positions.items()
        if pos["qty"] > 0 and get_sector(ticker) == sector
    )


def _is_demoted_archetype(features: Dict[str, float]) -> bool:
    """
    Check if a stock's features match a demoted strategy archetype.
    Uses K-Means centroids from strategy_ranker to find the nearest cluster,
    then checks if that cluster is in the demoted list.
    """
    try:
        from src.ml.strategy_ranker import strategy_ranker
        rankings = strategy_ranker.rankings

        archetypes = rankings.get("archetypes", [])
        demoted = set(rankings.get("demoted", []))

        if not archetypes or not demoted:
            return False

        # Extract feature vector matching centroid keys
        import numpy as np
        feature_keys = sorted(k for k in features.keys() if k != "entry_price")
        if not feature_keys:
            return False

        fv = np.array([features.get(k, 0) for k in feature_keys[:10]], dtype=np.float64)

        # Find nearest archetype by Euclidean distance to centroid
        best_cluster = None
        best_dist = float("inf")
        for arch in archetypes:
            centroid = np.array(arch["centroid"][:len(fv)], dtype=np.float64)
            if len(centroid) != len(fv):
                centroid = np.resize(centroid, len(fv))
            dist = np.linalg.norm(fv - centroid)
            if dist < best_dist:
                best_dist = dist
                best_cluster = arch["cluster_id"]

        if best_cluster is not None and best_cluster in demoted:
            logger.debug("Features match demoted cluster %d (dist=%.2f)", best_cluster, best_dist)
            return True

    except Exception as e:
        logger.debug("Archetype check failed: %s", e)

    return False
