"""
Stock Ranker — Scores and ranks all 100 stocks every cycle.
Runs them through the ensemble in one vectorised batch.
Output: sorted list of (ticker, confidence_score, signal_type, suggested_hold_period).
"""
import logging
from typing import Dict, List, Tuple

from config.settings import CONFIDENCE_THRESHOLD_BULL, CONFIDENCE_THRESHOLD_BEAR

logger = logging.getLogger("decision.stock_ranker")


def classify_signal(confidence: float, regime: str = "BULL_TREND") -> Tuple[str, int]:
    """
    Classify the signal type and suggested hold period.

    Returns:
        (signal_type, hold_days)
        signal_type: INTRADAY_LONG, SWING_LONG, HOLD, AVOID
    """
    if regime in ("BEAR_TREND",):
        threshold = CONFIDENCE_THRESHOLD_BEAR
    else:
        threshold = CONFIDENCE_THRESHOLD_BULL

    if confidence >= 0.80:
        return "SWING_LONG", 10
    elif confidence >= threshold:
        return "INTRADAY_LONG", 1
    elif confidence >= 0.40:
        return "HOLD", 0
    else:
        return "AVOID", 0


def rank_stocks(
    features_map: Dict[str, Dict[str, float]],
    regime: str = "BULL_TREND",
) -> List[dict]:
    """
    Run all stocks through the ensemble and return a sorted ranked list.

    Args:
        features_map: Dict of ticker → 41-feature vector
        regime: Current market regime string

    Returns:
        Sorted list of dicts: [{ticker, confidence_score, signal_type,
                                hold_days, scores_detail}, ...]
    """
    from src.ml.models.ensemble import ensemble_scorer

    results = []

    # Score all stocks in batch
    batch_scores = ensemble_scorer.score_batch(features_map)

    for ticker, score_detail in batch_scores.items():
        confidence = score_detail["confidence_score"]
        signal_type, hold_days = classify_signal(confidence, regime)

        results.append({
            "ticker": ticker,
            "confidence_score": round(confidence, 4),
            "signal_type": signal_type,
            "hold_days": hold_days,
            "xgboost_score": score_detail.get("xgboost_score", 0),
            "lstm_score": score_detail.get("lstm_score", 0),
            "sentiment_score": score_detail.get("sentiment_score_norm", 0),
            "fundamental_score": score_detail.get("fundamental_score", 0),
            "features": features_map.get(ticker, {}),
        })

    # Sort by confidence descending
    results.sort(key=lambda x: x["confidence_score"], reverse=True)

    logger.info(
        "Ranked %d stocks — Top: %s (%.2f), Bottom: %s (%.2f)",
        len(results),
        results[0]["ticker"] if results else "N/A",
        results[0]["confidence_score"] if results else 0,
        results[-1]["ticker"] if results else "N/A",
        results[-1]["confidence_score"] if results else 0,
    )

    return results
