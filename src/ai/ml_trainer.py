"""
ML Training System with Automatic Daily Learning
- Stores predictions and tracks accuracy
- Validates predictions against actual outcomes
- Adjusts scoring weights based on what works
- Improves accuracy over time

DEPRECATED: This module is deprecated. Training is now handled by
src/ml/continuous_learner via the main APScheduler in main.py.
These classes are kept for API backward compatibility only.
"""
import json
import os
import warnings
from datetime import datetime, timedelta
from typing import Dict, List, Optional
from pathlib import Path
import yfinance as yf
import pandas as pd
import numpy as np
from threading import Thread
import time
import schedule


# Data paths
DATA_DIR = Path("data/ml_training")
PREDICTIONS_FILE = DATA_DIR / "predictions.json"
ACCURACY_FILE = DATA_DIR / "accuracy.json"
WEIGHTS_FILE = DATA_DIR / "weights.json"
TRAINING_LOG_FILE = DATA_DIR / "training_log.json"


class PredictionTracker:
    """Tracks predictions and validates outcomes."""
    
    def __init__(self):
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        self.predictions = self._load_predictions()
        self.accuracy_history = self._load_accuracy()
        
    def _load_predictions(self) -> List[dict]:
        if PREDICTIONS_FILE.exists():
            with open(PREDICTIONS_FILE, 'r') as f:
                return json.load(f)
        return []
    
    def _load_accuracy(self) -> dict:
        if ACCURACY_FILE.exists():
            with open(ACCURACY_FILE, 'r') as f:
                return json.load(f)
        return {
            "total_predictions": 0,
            "validated": 0,
            "wins": 0,
            "losses": 0,
            "pending": 0,
            "win_rate": 0,
            "daily_history": []
        }
    
    def _save_predictions(self):
        with open(PREDICTIONS_FILE, 'w') as f:
            json.dump(self.predictions, f, indent=2)
    
    def _save_accuracy(self):
        with open(ACCURACY_FILE, 'w') as f:
            json.dump(self.accuracy_history, f, indent=2)
    
    def record_prediction(self, prediction: dict):
        """Record a new prediction for tracking."""
        record = {
            "id": f"{prediction['ticker']}_{datetime.now().strftime('%Y%m%d%H%M%S')}",
            "created_at": datetime.now().isoformat(),
            "ticker": prediction.get("ticker"),
            "entry_price": prediction.get("current_price"),
            "target_price": prediction.get("target_price") or prediction.get("current_price", 0) * 1.2,
            "stop_loss": prediction.get("stop_loss"),
            "timeframe": prediction.get("timeframe", "1_month"),
            "target_days": prediction.get("estimated_days", 30),
            "deadline": (datetime.now() + timedelta(days=prediction.get("estimated_days", 30))).isoformat(),
            "signals_at_prediction": prediction.get("signals", []),
            "ml_confidence": prediction.get("ml_confidence", 0),
            "score": prediction.get("score", 0),
            "volatility_pct": prediction.get("volatility_pct", 0),
            "status": "pending",  # pending, win, loss, expired
            "outcome_price": None,
            "outcome_date": None,
            "return_pct": None
        }
        
        self.predictions.append(record)
        self.accuracy_history["total_predictions"] += 1
        self.accuracy_history["pending"] += 1
        self._save_predictions()
        self._save_accuracy()
        
        return record["id"]
    
    def validate_predictions(self) -> dict:
        """Check pending predictions against current prices."""
        results = {"checked": 0, "new_wins": 0, "new_losses": 0, "expired": 0}
        
        for pred in self.predictions:
            if pred["status"] != "pending":
                continue
            
            results["checked"] += 1
            ticker = pred["ticker"]
            
            try:
                # Fetch current price
                df = yf.download(ticker, period="5d", progress=False)
                if df.empty:
                    continue
                    
                if isinstance(df.columns, pd.MultiIndex):
                    df.columns = df.columns.get_level_values(0)
                
                current_price = float(df['Close'].iloc[-1])
                high_since = float(df['High'].max())
                low_since = float(df['Low'].min())
                
                entry = pred["entry_price"]
                target = pred["target_price"]
                stop = pred["stop_loss"]
                deadline = datetime.fromisoformat(pred["deadline"])
                
                # Validate entry price is reasonable (within 50% of current)
                if abs(current_price - entry) / entry > 0.5:
                    # Entry price is corrupted, skip this prediction
                    continue
                
                # Check outcomes
                if high_since >= target:
                    # WIN - price hit target
                    pred["status"] = "win"
                    pred["outcome_price"] = target
                    pred["outcome_date"] = datetime.now().isoformat()
                    pred["return_pct"] = ((target - entry) / entry) * 100
                    self.accuracy_history["wins"] += 1
                    # Only decrement pending if it's positive
                    if self.accuracy_history["pending"] > 0:
                        self.accuracy_history["pending"] -= 1
                    self.accuracy_history["validated"] += 1
                    results["new_wins"] += 1
                    
                elif low_since <= stop:
                    # LOSS - price hit stop loss
                    pred["status"] = "loss"
                    pred["outcome_price"] = stop
                    pred["outcome_date"] = datetime.now().isoformat()
                    pred["return_pct"] = ((stop - entry) / entry) * 100
                    self.accuracy_history["losses"] += 1
                    # Only decrement pending if it's positive
                    if self.accuracy_history["pending"] > 0:
                        self.accuracy_history["pending"] -= 1
                    self.accuracy_history["validated"] += 1
                    results["new_losses"] += 1
                    
                elif datetime.now() > deadline:
                    # EXPIRED - time ran out
                    pred["status"] = "expired"
                    pred["outcome_price"] = current_price
                    pred["outcome_date"] = datetime.now().isoformat()
                    pred["return_pct"] = ((current_price - entry) / entry) * 100
                    
                    # Count as win if profitable, else loss
                    if current_price > entry:
                        self.accuracy_history["wins"] += 1
                        results["new_wins"] += 1
                    else:
                        self.accuracy_history["losses"] += 1
                        results["new_losses"] += 1
                    
                    # Only decrement pending if it's positive
                    if self.accuracy_history["pending"] > 0:
                        self.accuracy_history["pending"] -= 1
                    self.accuracy_history["validated"] += 1
                    results["expired"] += 1
                    
            except Exception as e:
                print(f"Error validating {ticker}: {e}")
        
        # Recalculate pending count from actual data
        actual_pending = sum(1 for p in self.predictions if p["status"] == "pending")
        self.accuracy_history["pending"] = actual_pending
        
        # Update win rate
        if self.accuracy_history["validated"] > 0:
            self.accuracy_history["win_rate"] = round(
                (self.accuracy_history["wins"] / self.accuracy_history["validated"]) * 100, 1
            )
        
        # Only log daily stats once per day
        today = datetime.now().strftime("%Y-%m-%d")
        if not self.accuracy_history["daily_history"] or \
           self.accuracy_history["daily_history"][-1]["date"] != today:
            self.accuracy_history["daily_history"].append({
                "date": today,
                "wins": self.accuracy_history["wins"],
                "losses": self.accuracy_history["losses"],
                "win_rate": self.accuracy_history["win_rate"]
            })
        
        self._save_predictions()
        self._save_accuracy()
        
        return results
    
    def get_stats(self) -> dict:
        """Get current training statistics."""
        return {
            "total_predictions": self.accuracy_history["total_predictions"],
            "validated": self.accuracy_history["validated"],
            "pending": self.accuracy_history["pending"],
            "wins": self.accuracy_history["wins"],
            "losses": self.accuracy_history["losses"],
            "win_rate": self.accuracy_history["win_rate"],
            "training_days": len(self.accuracy_history.get("daily_history", [])),
            "last_updated": datetime.now().isoformat()
        }
    
    def track_hourly_progress(self) -> dict:
        """
        Track hourly price movements for pending predictions.
        Used during market hours (9:15 AM - 3:30 PM IST).
        """
        results = {
            "timestamp": datetime.now().isoformat(),
            "predictions_tracked": 0,
            "trending_positive": 0,
            "trending_negative": 0,
            "at_target": 0,
            "at_stop_loss": 0,
            "details": []
        }
        
        for pred in self.predictions:
            if pred["status"] != "pending":
                continue
            
            ticker = pred["ticker"]
            try:
                # Fetch current price
                df = yf.download(ticker, period="1d", interval="5m", progress=False)
                if df.empty:
                    continue
                    
                if isinstance(df.columns, pd.MultiIndex):
                    df.columns = df.columns.get_level_values(0)
                
                current_price = float(df['Close'].iloc[-1])
                entry = pred["entry_price"]
                target = pred["target_price"]
                stop = pred["stop_loss"]
                
                # Calculate current return
                current_return = ((current_price - entry) / entry) * 100
                
                # Determine trend
                if current_return > 0:
                    trend = "positive"
                    results["trending_positive"] += 1
                else:
                    trend = "negative"
                    results["trending_negative"] += 1
                
                # Check if at target or stop
                target_distance = ((target - current_price) / current_price) * 100
                stop_distance = ((current_price - stop) / stop) * 100
                
                if current_price >= target:
                    results["at_target"] += 1
                elif current_price <= stop:
                    results["at_stop_loss"] += 1
                
                # Update prediction with hourly data
                if "hourly_tracking" not in pred:
                    pred["hourly_tracking"] = []
                
                pred["hourly_tracking"].append({
                    "time": datetime.now().isoformat(),
                    "price": current_price,
                    "return_pct": round(current_return, 2),
                    "trend": trend
                })
                
                # Keep only last 24 hourly records
                pred["hourly_tracking"] = pred["hourly_tracking"][-24:]
                
                results["predictions_tracked"] += 1
                results["details"].append({
                    "ticker": ticker.replace(".NS", ""),
                    "timeframe": pred["timeframe"],
                    "entry_price": entry,
                    "current_price": round(current_price, 2),
                    "return_pct": round(current_return, 2),
                    "trend": trend,
                    "target_distance_pct": round(target_distance, 2),
                    "stop_distance_pct": round(stop_distance, 2)
                })
                
            except Exception as e:
                print(f"Error tracking {ticker}: {e}")
        
        self._save_predictions()
        
        # Update accuracy history with hourly data
        if "hourly_snapshots" not in self.accuracy_history:
            self.accuracy_history["hourly_snapshots"] = []
        
        self.accuracy_history["hourly_snapshots"].append({
            "time": datetime.now().isoformat(),
            "positive": results["trending_positive"],
            "negative": results["trending_negative"],
            "at_target": results["at_target"],
            "at_stop_loss": results["at_stop_loss"]
        })
        
        # Keep last 48 hours of snapshots
        self.accuracy_history["hourly_snapshots"] = self.accuracy_history["hourly_snapshots"][-48:]
        self._save_accuracy()
        
        return results
    
    def is_market_hours(self) -> bool:
        """Check if current time is during Indian market hours."""
        now = datetime.now()
        # IST market hours: 9:15 AM to 3:30 PM
        market_open = now.replace(hour=9, minute=15, second=0, microsecond=0)
        market_close = now.replace(hour=15, minute=30, second=0, microsecond=0)
        
        # Check if weekday (0=Monday, 6=Sunday)
        is_weekday = now.weekday() < 5
        is_trading_time = market_open <= now <= market_close
        
        return is_weekday and is_trading_time


class MLWeightOptimizer:
    """Adjusts ML weights based on what signals actually work."""
    
    DEFAULT_WEIGHTS = {
        "rsi_oversold": 25,
        "macd_positive": 20,
        "bollinger_low": 15,
        "volume_breakout": 15,
        "trend_aligned": 10,
        "chart_pattern": 5,
        "support_bounce": 10
    }
    
    def __init__(self):
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        self.weights = self._load_weights()
        self.learning_rate = 0.1  # How fast to adjust weights
        
    def _load_weights(self) -> dict:
        if WEIGHTS_FILE.exists():
            with open(WEIGHTS_FILE, 'r') as f:
                return json.load(f)
        return self.DEFAULT_WEIGHTS.copy()
    
    def _save_weights(self):
        with open(WEIGHTS_FILE, 'w') as f:
            json.dump(self.weights, f, indent=2)
    
    def learn_from_outcome(self, prediction: dict, outcome: str):
        """
        Adjust weights based on win/loss.
        Increase weights for signals that led to wins.
        Decrease weights for signals that led to losses.
        """
        signals = prediction.get("signals_at_prediction", [])
        
        for signal in signals:
            signal_key = signal.lower().replace(" ", "_")
            
            # Map signal to weight key
            weight_key = None
            if "rsi" in signal_key or "oversold" in signal_key:
                weight_key = "rsi_oversold"
            elif "macd" in signal_key:
                weight_key = "macd_positive"
            elif "bollinger" in signal_key:
                weight_key = "bollinger_low"
            elif "volume" in signal_key:
                weight_key = "volume_breakout"
            elif "trend" in signal_key or "ema" in signal_key:
                weight_key = "trend_aligned"
            elif "pattern" in signal_key:
                weight_key = "chart_pattern"
            elif "support" in signal_key:
                weight_key = "support_bounce"
            
            if weight_key and weight_key in self.weights:
                if outcome == "win":
                    # Increase weight for winning signal
                    self.weights[weight_key] *= (1 + self.learning_rate)
                else:
                    # Decrease weight for losing signal
                    self.weights[weight_key] *= (1 - self.learning_rate * 0.5)
                
                # Clamp weights between 5 and 50
                self.weights[weight_key] = max(5, min(50, self.weights[weight_key]))
        
        self._save_weights()
    
    def get_weights(self) -> dict:
        """Get current optimized weights."""
        return {
            "weights": self.weights,
            "default_weights": self.DEFAULT_WEIGHTS,
            "learning_rate": self.learning_rate,
            "last_updated": datetime.now().isoformat()
        }


class DailyTrainingScheduler:
    """Runs daily training and validation."""
    
    def __init__(self):
        self.tracker = PredictionTracker()
        self.optimizer = MLWeightOptimizer()
        self.is_running = False
        self.last_run = None
        self.training_log = []
    
    def daily_training_job(self):
        """Run daily validation and training."""
        print(f"\n{'='*50}")
        print(f"[{datetime.now()}] Starting Daily ML Training...")
        print(f"{'='*50}\n")
        
        # Step 1: Validate pending predictions
        validation_results = self.tracker.validate_predictions()
        print(f"Validated {validation_results['checked']} predictions")
        print(f"  - New Wins: {validation_results['new_wins']}")
        print(f"  - New Losses: {validation_results['new_losses']}")
        print(f"  - Expired: {validation_results['expired']}")
        
        # Step 2: Learn from outcomes
        for pred in self.tracker.predictions:
            if pred["status"] in ["win", "loss"] and not pred.get("_trained"):
                self.optimizer.learn_from_outcome(pred, pred["status"])
                pred["_trained"] = True
        
        self.tracker._save_predictions()
        
        # Step 3: Log training
        stats = self.tracker.get_stats()
        log_entry = {
            "timestamp": datetime.now().isoformat(),
            "validation_results": validation_results,
            "current_stats": stats,
            "weights": self.optimizer.weights.copy()
        }
        self.training_log.append(log_entry)
        self._save_training_log()
        
        self.last_run = datetime.now()
        
        print(f"\nCurrent Win Rate: {stats['win_rate']}%")
        print(f"Total Predictions: {stats['total_predictions']}")
        print(f"Pending: {stats['pending']}")
        print(f"\n{'='*50}")
        print("Daily Training Complete!")
        print(f"{'='*50}\n")
        
        return log_entry
    
    def _save_training_log(self):
        with open(TRAINING_LOG_FILE, 'w') as f:
            json.dump(self.training_log[-100:], f, indent=2)  # Keep last 100
    
    def start_scheduler(self):
        """Start the daily scheduler in background."""
        warnings.warn(
            "DailyTrainingScheduler is deprecated. Training is handled by "
            "src/ml/continuous_learner via APScheduler.",
            DeprecationWarning,
            stacklevel=2,
        )
        if self.is_running:
            return
        
        self.is_running = True
        
        # Schedule for 9:00 AM IST (market open) - Daily training
        schedule.every().day.at("09:00").do(self.daily_training_job)
        
        # Hourly validation during market hours
        schedule.every().hour.do(self._hourly_check)
        
        def run_schedule():
            while self.is_running:
                schedule.run_pending()
                time.sleep(60)
        
        thread = Thread(target=run_schedule, daemon=True)
        thread.start()
        print("Daily Training Scheduler Started!")
    
    def _hourly_check(self):
        """Run hourly validation only during market hours."""
        if self.tracker.is_market_hours():
            print(f"[{datetime.now()}] Running hourly tracking (market hours)...")
            results = self.tracker.track_hourly_progress()
            print(f"  Tracked: {results['predictions_tracked']} | +{results['trending_positive']} | -{results['trending_negative']}")
            
            # Also validate predictions
            self.tracker.validate_predictions()
            return results
        else:
            print(f"[{datetime.now()}] Skipping hourly tracking (market closed)")
            return None
    
    def stop_scheduler(self):
        """Stop the scheduler."""
        self.is_running = False
        print("Scheduler Stopped.")
    
    def run_now(self):
        """Run training immediately."""
        return self.daily_training_job()
    
    def get_training_status(self) -> dict:
        """Get current training system status."""
        return {
            "is_running": self.is_running,
            "last_run": self.last_run.isoformat() if self.last_run else None,
            "stats": self.tracker.get_stats(),
            "weights": self.optimizer.get_weights(),
            "recent_log": self.training_log[-5:] if self.training_log else []
        }


# Global instances
prediction_tracker = PredictionTracker()
weight_optimizer = MLWeightOptimizer()
daily_scheduler = DailyTrainingScheduler()
