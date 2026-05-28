"""
Trainer — Weekly retrain pipeline.
Runs every Sunday at 11 PM:
1. Pull last 30 days of features + pattern_memory outcomes
2. Retrain XGBoost from scratch
3. Fine-tune LSTM on new data
4. Update ensemble weights
5. Update strategy rankings
6. Auto-rollback if new model underperforms
"""
import json
import logging
from datetime import datetime, timedelta
from typing import Dict, Optional

import numpy as np

from config.settings import MODELS_DIR

logger = logging.getLogger("ml.trainer")


def run_weekly_retrain() -> dict:
    """
    Full weekly retrain pipeline.

    Returns:
        Dict with training results for each component.
    """
    logger.info("=" * 60)
    logger.info("WEEKLY RETRAIN — %s", datetime.now().isoformat())
    logger.info("=" * 60)

    results = {
        "timestamp": datetime.now().isoformat(),
        "xgboost": None,
        "lstm": None,
        "ensemble": None,
        "strategy_ranker": None,
        "status": "running",
    }

    # ── Step 1: Load training data from pattern memory ─────────────
    from src.ml.pattern_memory import get_all_completed_trades
    trades = get_all_completed_trades()

    if len(trades) < 20:
        logger.info("Not enough completed trades (%d) for retraining — need 20+", len(trades))
        results["status"] = "insufficient_data"
        return results

    # Build X (features) and y (labels)
    feature_keys = sorted(trades[0]["features"].keys()) if trades[0]["features"] else []
    X_list, y_xgb_list, y_lstm_list = [], [], []

    for trade in trades:
        features = trade["features"]
        if not features:
            continue

        x = [features.get(k, 0) for k in feature_keys]
        X_list.append(x)

        # XGBoost label: 1 if +2% within short term
        y_xgb_list.append(1 if trade["outcome_pct"] > 2 else 0)

        # LSTM label: 1 if +5% swing
        y_lstm_list.append(1 if trade["outcome_pct"] > 5 else 0)

    X = np.array(X_list, dtype=np.float32)
    y_xgb = np.array(y_xgb_list, dtype=np.float32)
    y_lstm = np.array(y_lstm_list, dtype=np.float32)

    logger.info("Training data: %d samples, %d features", len(X), len(feature_keys))

    # ── Step 2: Retrain XGBoost ──────────────────────────────────
    try:
        from src.ml.models.xgboost_model import XGBoostScorer
        xgb = XGBoostScorer()

        # Save old model for rollback
        old_model = xgb.model

        xgb_result = xgb.train(X, y_xgb, feature_names=feature_keys)
        results["xgboost"] = xgb_result

        # Rollback check: if accuracy dropped significantly
        if old_model is not None and xgb_result.get("train_accuracy", 0) < 0.4:
            logger.warning("XGBoost accuracy too low — rolling back")
            xgb.model = old_model
            results["xgboost"]["status"] = "rolled_back"

    except Exception as e:
        logger.error("XGBoost retrain failed: %s", e, exc_info=True)
        results["xgboost"] = {"status": "error", "error": str(e)}

    # ── Step 3: Fine-tune LSTM ───────────────────────────────────
    try:
        from src.ml.models.lstm_model import LSTMSwingScorer, CANDLES_FOR_LSTM, LSTM_FEATURES

        lstm = LSTMSwingScorer()

        # Reshape X for LSTM: (N, seq_len, features)
        # Pad or truncate to seq_len × LSTM_FEATURES
        n_samples = len(X)
        lstm_features = min(X.shape[1], LSTM_FEATURES)
        X_lstm = np.zeros((n_samples, CANDLES_FOR_LSTM, LSTM_FEATURES), dtype=np.float32)

        for i in range(n_samples):
            for j in range(CANDLES_FOR_LSTM):
                for k in range(min(lstm_features, X.shape[1])):
                    X_lstm[i, j, k] = X[i, k]

        lstm_result = lstm.train(X_lstm, y_lstm, epochs=30)
        results["lstm"] = lstm_result

    except Exception as e:
        logger.error("LSTM retrain failed: %s", e, exc_info=True)
        results["lstm"] = {"status": "error", "error": str(e)}

    # ── Step 4: Update ensemble weights ──────────────────────────
    try:
        from src.ml.models.ensemble import ensemble_scorer

        # Simple performance estimation from training data correlations
        xgb_perf = results.get("xgboost", {}).get("train_accuracy", 0.5)
        lstm_perf = results.get("lstm", {}).get("accuracy", 50) / 100

        performance = {
            "xgboost": max(0.1, xgb_perf),
            "lstm": max(0.1, lstm_perf),
            "sentiment": 0.3,  # Hard to evaluate offline
            "fundamental": 0.25,
        }

        ensemble_scorer.update_weights(performance)
        results["ensemble"] = {"weights": ensemble_scorer.weights}

    except Exception as e:
        logger.error("Ensemble weight update failed: %s", e)
        results["ensemble"] = {"status": "error"}

    # ── Step 5: Update strategy rankings ─────────────────────────
    try:
        from src.ml.strategy_ranker import strategy_ranker
        rankings = strategy_ranker.rank_strategies()
        results["strategy_ranker"] = {
            "archetypes": len(rankings.get("archetypes", [])),
            "promoted": rankings.get("promoted", []),
            "demoted": rankings.get("demoted", []),
        }
    except Exception as e:
        logger.error("Strategy ranking failed: %s", e)
        results["strategy_ranker"] = {"status": "error"}

    results["status"] = "complete"
    logger.info("WEEKLY RETRAIN COMPLETE")
    logger.info("Results: %s", json.dumps({k: v for k, v in results.items()
                                           if k != "timestamp"}, default=str))
    return results
