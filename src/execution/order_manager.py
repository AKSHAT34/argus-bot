"""
Order Manager — Processes trade signals from the decision engine.
Bridges decision layer → execution layer.
"""
import logging
from typing import List

from config.settings import HARD_STOP_LOSS_PCT, MAX_OPEN_RISK_PCT
from src.decision.trade_selector import TradeSignal
from src.decision.position_sizer import calculate_position_size, calculate_atr_stop
from src.risk.take_profit import calculate_targets

logger = logging.getLogger("execution.order_manager")


FORCE_TRADE_CONFIDENCE_THRESHOLD = 0.60


def process_signals(signals: List[TradeSignal], broker) -> List[dict]:
    """
    Process trade signals: size positions, set stops/targets, execute.

    Args:
        signals: List of TradeSignal from trade_selector
        broker: PaperBroker instance

    Returns:
        List of execution results
    """
    results = []
    portfolio_value = broker.get_portfolio_value()

    # Check if portfolio guard allows new entries
    try:
        from src.risk.portfolio_guard import check_portfolio_health
        health = check_portfolio_health(broker)
        if health.get("halted"):
            logger.warning("Portfolio halted — skipping all signals")
            return results
    except Exception:
        pass

    buy_signals = [s for s in signals if s.action in ("BUY", "ADD")]

    for signal in signals:
        if signal.action == "HOLD":
            continue

        if signal.action == "BUY":
            result = _execute_buy(signal, broker, portfolio_value)
            if result:
                results.append(result)

        elif signal.action == "ADD":
            result = _execute_add(signal, broker, portfolio_value)
            if result:
                results.append(result)

    if not results:
        forced = _force_top_trade_if_idle(buy_signals, broker, portfolio_value)
        if forced:
            results.append(forced)

    logger.info("Processed %d signals → %d executions", len(signals), len(results))
    return results


def _fetch_entry_price(ticker: str):
    try:
        import yfinance as yf
        data = yf.download(ticker, period="1d", progress=False)
        if data.empty:
            return None
        import pandas as pd
        if isinstance(data.columns, pd.MultiIndex):
            data.columns = data.columns.get_level_values(0)
        return float(data["Close"].iloc[-1])
    except Exception as e:
        logger.warning("Price fetch failed for %s: %s", ticker, e)
        return None


def _fetch_atr(ticker: str, entry_price: float):
    try:
        from src.processing.technical import compute_all_indicators
        import yfinance as yf
        hist = yf.download(ticker, period="1mo", progress=False)
        import pandas as pd
        if isinstance(hist.columns, pd.MultiIndex):
            hist.columns = hist.columns.get_level_values(0)
        indicators = compute_all_indicators(hist)
        return indicators.get("t_atr", entry_price * 0.02)
    except Exception:
        return entry_price * 0.02


def _current_risk_pct(broker, portfolio_value: float) -> float:
    if portfolio_value <= 0:
        return 1.0

    total_risk = 0.0
    for pos in broker.positions.values():
        if pos.get("qty", 0) <= 0:
            continue
        current_price = pos.get("current_price", pos["avg_price"])
        stop_price = pos.get("stop_price", current_price * (1 - HARD_STOP_LOSS_PCT))
        stop_distance = abs(current_price - stop_price)
        total_risk += pos["qty"] * stop_distance

    return total_risk / portfolio_value


def _execute_buy(signal: TradeSignal, broker, portfolio_value: float, force_min_execution: bool = False) -> dict:
    """Execute a new BUY signal."""
    ticker = signal.ticker

    entry_price = _fetch_entry_price(ticker)
    if entry_price is None:
        return None

    atr = _fetch_atr(ticker, entry_price)

    # Use LLM-decided targets if available, otherwise ATR-based
    llm = getattr(signal, 'llm_decision', None)
    if llm and llm.get("target_pct") and llm.get("stop_pct"):
        target_pct = llm["target_pct"] / 100
        stop_pct = llm["stop_pct"] / 100
        stop_price = entry_price * (1 - stop_pct)
        target_price = entry_price * (1 + target_pct)
        targets = {
            "t1_price": round(entry_price + (target_price - entry_price) * 0.6, 2),
            "t2_price": round(target_price, 2),
            "t1_pct_close": 0.50,
            "t2_pct_close": 1.00,
            "risk_per_share": round(entry_price - stop_price, 2),
            "risk_reward_t1": round((target_price - entry_price) * 0.6 / (entry_price - stop_price), 1),
            "risk_reward_t2": round((target_price - entry_price) / (entry_price - stop_price), 1),
        }
        logger.info("LLM targets for %s: target +%.1f%% (Rs %.0f), stop -%.1f%% (Rs %.0f)",
                     ticker, llm["target_pct"], target_price, llm["stop_pct"], stop_price)
    else:
        stop_price = calculate_atr_stop(entry_price, atr, "LONG")
        targets = calculate_targets(entry_price, stop_price)

    # Use LLM position sizing if available
    if llm and llm.get("position_pct"):
        target_value = portfolio_value * (llm["position_pct"] / 100)
        target_value = max(target_value, 5000.0)  # Minimum Rs 5,000 per trade
        llm_qty = max(1, int(target_value / entry_price))
        # Still respect risk limits
        max_risk_qty = int((MAX_OPEN_RISK_PCT - _current_risk_pct(broker, portfolio_value)) * portfolio_value / abs(entry_price - stop_price)) if abs(entry_price - stop_price) > 0 else llm_qty
        final_qty = min(llm_qty, max(1, max_risk_qty))
        sizing = {"qty": final_qty, "position_value": final_qty * entry_price,
                  "allocation_pct": final_qty * entry_price / portfolio_value * 100}
        logger.info("LLM sizing for %s: %d shares (%.1f%% of portfolio)",
                     ticker, final_qty, sizing["allocation_pct"])
    else:
        sizing = calculate_position_size(
            portfolio_value=portfolio_value,
            entry_price=entry_price,
            stop_price=stop_price,
            confidence=signal.confidence,
            current_risk_pct=_current_risk_pct(broker, portfolio_value),
            ticker=ticker,
            force_min_execution=force_min_execution,
        )

    if sizing["qty"] < 1:
        logger.debug("Position too small for %s: %s", ticker, sizing.get("reason"))
        return None

    # Inject entry_price into features so continuous_learner can track the position
    trade_features = dict(signal.features) if signal.features else {}
    trade_features["entry_price"] = entry_price
    trade_features["qty"] = sizing["qty"]

    result = broker.buy(
        ticker=ticker,
        qty=sizing["qty"],
        limit_price=entry_price,
        stop_price=stop_price,
        targets=targets,
        features=trade_features,
        reason=signal.signal_type,
    )

    # Log the trade decision for the decision log
    try:
        from src.execution.trade_logger import log_trade_decision
        log_trade_decision(
            ticker=ticker,
            action="BUY",
            confidence=signal.confidence,
            features=signal.features,
            sizing={"qty": sizing["qty"], "allocation_pct": sizing.get("allocation_pct", 0)},
            reason=f"{signal.signal_type} — conf {signal.confidence:.2f}, "
                   f"entry ₹{entry_price:.2f}, stop ₹{stop_price:.2f}",
        )
    except Exception:
        pass

    if signal.signal_type == "SWING_LONG":
        from src.decision.swing_filter import tag_swing_trade
        if ticker in broker.positions:
            broker.positions[ticker]["swing_data"] = tag_swing_trade(ticker)

    return result


def _execute_add(signal: TradeSignal, broker, portfolio_value: float) -> dict:
    """Add to an existing position (pyramid)."""
    ticker = signal.ticker
    if ticker not in broker.positions:
        return None

    pos = broker.positions[ticker]
    current_price = pos.get("current_price", pos["avg_price"])

    original_value = pos["qty"] * pos["avg_price"]
    add_value = original_value * 0.5
    add_qty = max(1, int(add_value / current_price))

    result = broker.buy(
        ticker=ticker,
        qty=add_qty,
        reason="ADD",
    )

    return result


def _force_top_trade_if_idle(signals: List[TradeSignal], broker, portfolio_value: float):
    """
    If no trades executed in a cycle, force the top valid BUY with qty=1 sizing path.
    This preserves selector constraints because it only operates on already-approved signals.
    """
    if broker.positions:
        return None

    candidates = [s for s in signals if s.action == "BUY" and s.confidence >= FORCE_TRADE_CONFIDENCE_THRESHOLD]
    if not candidates:
        return None

    top_signal = max(candidates, key=lambda s: s.confidence)
    logger.info(
        "FORCE TRADE WHEN IDLE: ticker=%s confidence=%.2f — attempting micro-position",
        top_signal.ticker,
        top_signal.confidence,
    )
    return _execute_buy(top_signal, broker, portfolio_value, force_min_execution=True)
