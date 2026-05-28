"""
Continuous ML Learner
Trains ML models every 5 minutes based on live trade outcomes.
Integrates with Mirofish for strategy optimization.
"""
import logging
import sqlite3
from datetime import datetime, timedelta
from typing import Dict, List, Optional
from pathlib import Path

import numpy as np
import pandas as pd

from config.settings import DB_PATH, MODELS_DIR

logger = logging.getLogger("ml.continuous_learner")


class ContinuousLearner:
    """Continuously learns from trade outcomes and updates models."""
    
    def __init__(self):
        self.last_train_time = None
        self.training_history = []
        self.min_samples_for_training = 10
        self._trades_since_last_train = 0
    
    def _should_retrain(self) -> bool:
        """Check if we should retrain based on new closed trades since last training."""
        conn = sqlite3.connect(DB_PATH)
        total = conn.execute("SELECT COUNT(*) FROM pattern_memory WHERE exit_ts IS NOT NULL").fetchone()[0]
        conn.close()
        
        # Retrain every 5 new closed trades
        if self.last_train_time is None:
            return total >= self.min_samples_for_training
        
        # Check if 5+ trades closed since last training
        if total - self._trades_since_last_train >= 5:
            return True
        
        # Also retrain if 6+ hours since last training
        if (datetime.now() - self.last_train_time).total_seconds() > 6 * 3600:
            return True
        
        return False
    
    def check_and_update_trades(self, broker=None) -> Dict[str, int]:
        """
        Check all open positions and update their status based on current prices.
        Uses broker.sell() when available for proper fee handling and T1/T2 exits.
        
        Returns:
            Dict with counts of updated trades
        """
        logger.info("Checking open positions for updates...")
        
        conn = sqlite3.connect(DB_PATH)
        c = conn.cursor()
        
        c.execute("""
            SELECT trade_id, ticker, entry_ts, features_json, strategy_tag, regime
            FROM pattern_memory WHERE exit_ts IS NULL
        """)
        open_positions = c.fetchall()
        
        if not open_positions:
            logger.info("No open positions to check")
            conn.close()
            return {"checked": 0, "closed": 0, "updated": 0}
        
        logger.info("Checking %d open positions", len(open_positions))
        
        closed_count = 0
        updated_count = 0
        
        for row in open_positions:
            trade_id, ticker, entry_ts, features_json, strategy_tag, regime = row
            
            try:
                import json
                features = json.loads(features_json) if features_json else {}
                entry_price = features.get('entry_price', 0)
                
                if entry_price == 0:
                    continue
                
                import yfinance as yf
                data = yf.download(ticker, period="1d", progress=False)
                if data.empty:
                    continue
                
                if isinstance(data.columns, pd.MultiIndex):
                    data.columns = data.columns.get_level_values(0)
                
                current_price = float(data['Close'].iloc[-1])
                high_today = float(data['High'].iloc[-1])
                low_today = float(data['Low'].iloc[-1])
                
                # Update broker's current price for this position
                if broker and ticker in broker.positions:
                    broker.positions[ticker]["current_price"] = current_price
                
                should_close = False
                exit_reason = None
                exit_price = current_price
                
                # Target hit (10% profit)
                if high_today >= entry_price * 1.10:
                    should_close = True
                    exit_reason = "TARGET_HIT"
                    exit_price = entry_price * 1.10
                
                # Stop loss hit (4% loss)
                elif low_today <= entry_price * 0.96:
                    should_close = True
                    exit_reason = "STOP_LOSS"
                    exit_price = entry_price * 0.96
                
                # Time stop (configurable days)
                # But respect extended hold for dip buys
                hold_limit = 3  # default
                if broker and ticker in broker.positions:
                    extended = broker.positions[ticker].get("_extended_hold", 0)
                    if extended > 0:
                        hold_limit = extended
                
                days_held = (datetime.now() - datetime.fromisoformat(entry_ts)).days
                if not should_close and days_held >= hold_limit:
                    should_close = True
                    exit_reason = "TIME_STOP"
                    exit_price = current_price
                
                if should_close:
                    # Use broker.sell() if available — handles fees, cash, T1/T2
                    if broker and ticker in broker.positions:
                        pos = broker.positions[ticker]
                        qty = pos.get("qty", 1)
                        result = broker.sell(
                            ticker=ticker,
                            qty=qty,
                            limit_price=exit_price,
                            reason=exit_reason,
                        )
                        if result.get("status") == "filled":
                            closed_count += 1
                            pnl_pct = result.get("pnl_pct", 0)
                            emoji = "🟢" if pnl_pct > 0 else "🔴"
                            logger.info("%s Closed %s: %d shares @ Rs %.2f, PnL %.2f%% [%s]",
                                        emoji, ticker, qty, exit_price, pnl_pct, exit_reason)
                        else:
                            logger.warning("Broker sell failed for %s: %s", ticker, result)
                    else:
                        # Fallback: direct DB update (no broker available)
                        raw_pct = ((exit_price - entry_price) / entry_price) * 100
                        from config.settings import (BROKERAGE_PER_ORDER, ROUND_TRIP_CHARGES_PCT,
                                                     SLIPPAGE_PCT)
                        fee_pct = (
                            (BROKERAGE_PER_ORDER * 2 / entry_price * 100)
                            + (ROUND_TRIP_CHARGES_PCT * 100)
                            + (SLIPPAGE_PCT * 2 * 100)
                        )
                        outcome_pct = raw_pct - fee_pct
                        
                        c.execute("""
                            UPDATE pattern_memory SET exit_ts = ?, outcome_pct = ?
                            WHERE trade_id = ?
                        """, (datetime.now().isoformat(), outcome_pct, trade_id))
                        closed_count += 1
                        emoji = "🟢" if outcome_pct > 0 else "🔴"
                        logger.info("%s Closed %s: %.2f%% net [%s] (no broker)",
                                    emoji, ticker, outcome_pct, exit_reason)
                    
                    # Submit to Mirofish
                    try:
                        from src.mirofish.strategy_optimizer import mirofish_client
                        mirofish_client.submit_trade_result({
                            "trade_id": trade_id, "ticker": ticker,
                            "entry_ts": entry_ts, "exit_ts": datetime.now().isoformat(),
                            "entry_price": entry_price, "exit_price": exit_price,
                            "strategy_tag": strategy_tag, "regime": regime,
                        })
                    except Exception as e:
                        logger.debug("Mirofish submission failed: %s", e)
                
                else:
                    updated_count += 1
            
            except Exception as e:
                logger.error("Failed to check position %s: %s", ticker, e)
        
        conn.commit()
        conn.close()
        
        logger.info("Position check complete: %d closed, %d updated", closed_count, updated_count)
        
        return {
            "checked": len(open_positions),
            "closed": closed_count,
            "updated": updated_count,
        }
    
    def train_on_recent_outcomes(self) -> Dict[str, any]:
        """
        Train ML models on recent trade outcomes.
        This runs every 5 minutes if there are new completed trades.
        
        Returns:
            Dict with training results
        """
        logger.info("Starting continuous learning cycle...")
        
        # Get recent completed trades
        conn = sqlite3.connect(DB_PATH)
        c = conn.cursor()
        
        c.execute("""
            SELECT COUNT(*) FROM pattern_memory
            WHERE exit_ts IS NOT NULL
        """)
        
        total_completed = c.fetchone()[0]
        
        if total_completed < self.min_samples_for_training:
            logger.info("Not enough completed trades (%d < %d) - skipping training",
                       total_completed, self.min_samples_for_training)
            conn.close()
            return {"status": "insufficient_data", "samples": total_completed}
        
        # Get all completed trades
        c.execute("""
            SELECT trade_id, ticker, entry_ts, exit_ts, outcome_pct, strategy_tag, regime, features_json
            FROM pattern_memory
            WHERE exit_ts IS NOT NULL
            ORDER BY exit_ts DESC
            LIMIT 1000
        """)
        
        trades = c.fetchall()
        conn.close()
        
        logger.info("Training on %d completed trades", len(trades))
        
        # Prepare training data — use consistent feature keys
        X_list = []
        y_list = []
        
        # Non-feature keys to exclude
        EXCLUDE_KEYS = {"entry_price", "qty", "_ticker", "_ticker_hint"}
        
        for trade in trades:
            try:
                import json
                features = json.loads(trade[7]) if trade[7] else {}
                
                if not features:
                    continue
                
                # Extract only numeric feature values, exclude metadata
                feature_vector = []
                for key in sorted(features.keys()):
                    if key in EXCLUDE_KEYS:
                        continue
                    val = features[key]
                    if isinstance(val, (int, float)):
                        feature_vector.append(float(val))
                
                if len(feature_vector) < 20:
                    continue
                
                X_list.append(feature_vector)
                
                outcome_pct = trade[4]
                y_list.append(1 if outcome_pct > 0 else 0)
            
            except Exception as e:
                logger.debug("Failed to parse trade features: %s", e)
                continue
        
        if len(X_list) < self.min_samples_for_training:
            logger.warning("Not enough valid feature vectors - skipping training")
            return {"status": "insufficient_features", "samples": len(X_list)}
        
        # Pad all vectors to the same length (some trades have more features than others)
        max_len = max(len(v) for v in X_list)
        X_padded = []
        for v in X_list:
            if len(v) < max_len:
                v = v + [0.0] * (max_len - len(v))
            X_padded.append(v[:max_len])
        
        X = np.array(X_padded, dtype=np.float32)
        y = np.array(y_list, dtype=np.float32)
        
        logger.info("Training data prepared: %d samples, %d features", len(X), X.shape[1])
        
        # Train XGBoost model
        xgb_result = self._train_xgboost(X, y)
        
        # Train LSTM model (if enough data)
        lstm_result = None
        if len(X) >= 50:
            lstm_result = self._train_lstm(X, y)
        
        # Update ensemble weights based on performance
        self._update_ensemble_weights(xgb_result, lstm_result)
        
        # Record training
        training_record = {
            "timestamp": datetime.now().isoformat(),
            "samples": len(X),
            "features": X.shape[1],
            "xgboost": xgb_result,
            "lstm": lstm_result,
            "win_rate": round(np.mean(y) * 100, 2),
        }
        
        self.training_history.append(training_record)
        self.last_train_time = datetime.now()
        self._trades_since_last_train = len(X)
        
        logger.info("✓ Continuous learning complete - Win rate: %.2f%%", training_record["win_rate"])
        
        return training_record
    
    def _train_xgboost(self, X: np.ndarray, y: np.ndarray) -> Dict:
        """Train XGBoost model."""
        try:
            from src.ml.models.xgboost_model import XGBoostScorer
            
            xgb = XGBoostScorer()
            result = xgb.train(X, y)
            
            logger.info("✓ XGBoost trained - Accuracy: %.2f%%", result.get('train_accuracy', 0) * 100)
            return result
        
        except Exception as e:
            logger.error("XGBoost training failed: %s", e)
            return {"status": "error", "error": str(e)}
    
    def _train_lstm(self, X: np.ndarray, y: np.ndarray) -> Dict:
        """Train LSTM model."""
        try:
            from src.ml.models.lstm_model import LSTMSwingScorer
            from config.indicators import CANDLES_FOR_LSTM, LSTM_FEATURES
            
            # Reshape for LSTM
            n_samples = len(X)
            lstm_features = min(X.shape[1], LSTM_FEATURES)
            X_lstm = np.zeros((n_samples, CANDLES_FOR_LSTM, LSTM_FEATURES), dtype=np.float32)
            
            for i in range(n_samples):
                for j in range(CANDLES_FOR_LSTM):
                    for k in range(min(lstm_features, X.shape[1])):
                        X_lstm[i, j, k] = X[i, k]
            
            lstm = LSTMSwingScorer()
            result = lstm.train(X_lstm, y, epochs=20)
            
            logger.info("✓ LSTM trained - Accuracy: %.2f%%", result.get('accuracy', 0))
            return result
        
        except Exception as e:
            logger.error("LSTM training failed: %s", e)
            return {"status": "error", "error": str(e)}
    
    def _update_ensemble_weights(self, xgb_result: Dict, lstm_result: Optional[Dict]):
        """Update ensemble weights based on model performance."""
        try:
            from src.ml.models.ensemble import ensemble_scorer
            
            xgb_perf = xgb_result.get('train_accuracy', 0.5) if xgb_result else 0.5
            lstm_perf = (lstm_result.get('accuracy', 50) / 100) if lstm_result else 0.5
            
            performance = {
                "xgboost": max(0.1, xgb_perf),
                "lstm": max(0.1, lstm_perf),
                "sentiment": 0.3,
                "fundamental": 0.25,
            }
            
            ensemble_scorer.update_weights(performance)
            logger.info("✓ Ensemble weights updated")
        
        except Exception as e:
            logger.error("Failed to update ensemble weights: %s", e)
    
    def run_learning_cycle(self, broker=None) -> Dict:
        """
        Run complete learning cycle:
        1. Check and update open positions (using broker for proper exits)
        2. Train on new outcomes
        3. Sync with Mirofish
        """
        results = {
            "timestamp": datetime.now().isoformat(),
            "position_check": None,
            "training": None,
            "mirofish_sync": False,
        }
        
        results["position_check"] = self.check_and_update_trades(broker=broker)
        
        # Step 2: Train if we have new data OR enough untrained outcomes
        if results["position_check"]["closed"] > 0 or self._should_retrain():
            try:
                results["training"] = self.train_on_recent_outcomes()
            except Exception as e:
                logger.error("Training failed (non-fatal): %s", e)
                results["training"] = {"status": "error", "error": str(e)}
        
        # Step 3: Sync with Mirofish
        try:
            from src.mirofish.strategy_optimizer import sync_trades_to_mirofish
            sync_trades_to_mirofish()
            results["mirofish_sync"] = True
        except Exception as e:
            logger.debug("Mirofish sync skipped: %s", e)
        
        return results


# Global learner instance
continuous_learner = ContinuousLearner()
