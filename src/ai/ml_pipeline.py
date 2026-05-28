"""
Master ML Training Pipeline
Coordinates all ML training components:
- Weight Optimizer (learns from wins/losses)
- Neural Network (deep learning predictions)
- Signal validation and continuous learning
"""
import json
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional

from src.ai.ml_trainer import prediction_tracker, weight_optimizer, daily_scheduler
from src.ai.neural_ml import neural_predictor

DATA_DIR = Path("data/ml_training")
PIPELINE_LOG_FILE = DATA_DIR / "pipeline_log.json"


class MLPipeline:
    """
    Master ML Pipeline that coordinates all ML training systems.
    
    Flow:
    1. Predictions come from Scanner
    2. Predictions are stored for tracking
    3. Hourly: Check prices, validate outcomes
    4. Daily: Train weight optimizer + neural network on outcomes
    5. Scanner uses improved weights for next scan
    """
    
    def __init__(self):
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        self.tracker = prediction_tracker
        self.weight_optimizer = weight_optimizer
        self.neural = neural_predictor
        self.pipeline_log = self._load_log()
        
    def _load_log(self) -> List[dict]:
        if PIPELINE_LOG_FILE.exists():
            with open(PIPELINE_LOG_FILE, 'r') as f:
                return json.load(f)
        return []
    
    def _save_log(self):
        with open(PIPELINE_LOG_FILE, 'w') as f:
            json.dump(self.pipeline_log[-50:], f, indent=2)  # Keep last 50
    
    def get_optimized_weights(self) -> Dict[str, float]:
        """Get ML-optimized weights for scanner to use."""
        return self.weight_optimizer.weights
    
    def get_neural_probability(self, prediction: dict) -> float:
        """Get neural network win probability for a prediction."""
        return self.neural.predict_win_probability(prediction)
    
    def full_training_cycle(self) -> dict:
        """
        Run complete training cycle:
        1. Validate pending predictions
        2. Learn weights from new outcomes
        3. Train neural network on all outcomes
        4. Log results
        """
        print(f"\n{'='*60}")
        print(f"[{datetime.now()}] ML PIPELINE: Full Training Cycle")
        print(f"{'='*60}\n")
        
        result = {
            "timestamp": datetime.now().isoformat(),
            "validation": None,
            "weight_training": None,
            "neural_training": None,
            "status": "running"
        }
        
        # Step 1: Validate predictions
        print("[Step 1] Validating predictions...")
        validation = self.tracker.validate_predictions()
        result["validation"] = validation
        print(f"  Checked: {validation['checked']}")
        print(f"  New Wins: {validation['new_wins']}")
        print(f"  New Losses: {validation['new_losses']}")
        
        # Step 2: Train weight optimizer on new outcomes
        print("\n[Step 2] Training weight optimizer...")
        trained_count = 0
        for pred in self.tracker.predictions:
            if pred["status"] in ["win", "loss"] and not pred.get("_weight_trained"):
                self.weight_optimizer.learn_from_outcome(pred, pred["status"])
                pred["_weight_trained"] = True
                trained_count += 1
        
        self.tracker._save_predictions()
        result["weight_training"] = {
            "samples_trained": trained_count,
            "current_weights": self.weight_optimizer.weights.copy()
        }
        print(f"  Trained on {trained_count} new outcomes")
        
        # Step 3: Add outcomes to neural network training data
        print("\n[Step 3] Adding outcomes to neural network training data...")
        neural_samples_added = 0
        for pred in self.tracker.predictions:
            if pred["status"] in ["win", "loss"] and not pred.get("_neural_trained"):
                # Convert prediction to neural training format
                training_pred = {
                    "ticker": pred.get("ticker"),
                    "indicators": {
                        "rsi": pred.get("signals_at_prediction", []),
                        "macd": 0.5 if "MACD" in str(pred.get("signals_at_prediction", [])) else -0.5,
                        "bollinger_position": 30 if "Bollinger" in str(pred.get("signals_at_prediction", [])) else 50,
                        "volume_ratio": 1.5 if "Volume" in str(pred.get("signals_at_prediction", [])) else 1.0,
                        "trend_score": 3 if "Trend" in str(pred.get("signals_at_prediction", [])) else 2,
                    },
                    "volatility_pct": pred.get("volatility_pct", 2),
                    "risk_reward_ratio": 3,
                    "chart_patterns": [],
                    "ml_confidence": pred.get("ml_confidence", 50),
                    "estimated_days": pred.get("target_days", 30),
                    "signals": pred.get("signals_at_prediction", [])
                }
                
                self.neural.add_training_sample(training_pred, pred["status"])
                pred["_neural_trained"] = True
                neural_samples_added += 1
        
        self.tracker._save_predictions()
        print(f"  Added {neural_samples_added} new samples")
        
        # Step 4: Train neural network if enough data
        print("\n[Step 4] Training neural network...")
        neural_result = self.neural.train_model(epochs=100)
        result["neural_training"] = neural_result
        
        if neural_result.get("status") == "trained":
            print(f"  Accuracy: {neural_result['accuracy']}%")
            print(f"  Total samples: {neural_result['samples']}")
        else:
            print(f"  Status: {neural_result.get('status', 'unknown')}")
        
        # Step 5: Log results
        result["status"] = "complete"
        result["summary"] = {
            "predictions_tracked": self.tracker.accuracy_history["total_predictions"],
            "validated": self.tracker.accuracy_history["validated"],
            "win_rate": self.tracker.accuracy_history["win_rate"],
            "neural_samples": len(self.neural.training_data)
        }
        
        self.pipeline_log.append(result)
        self._save_log()
        
        print(f"\n{'='*60}")
        print("ML PIPELINE: Training Cycle Complete!")
        print(f"  Win Rate: {result['summary']['win_rate']}%")
        print(f"  Neural Samples: {result['summary']['neural_samples']}")
        print(f"{'='*60}\n")
        
        return result
    
    def get_status(self) -> dict:
        """Get comprehensive ML pipeline status."""
        return {
            "timestamp": datetime.now().isoformat(),
            "prediction_tracker": self.tracker.get_stats(),
            "weight_optimizer": {
                "weights": self.weight_optimizer.weights,
                "default_weights": self.weight_optimizer.DEFAULT_WEIGHTS
            },
            "neural_network": self.neural.get_status(),
            "recent_training": self.pipeline_log[-3:] if self.pipeline_log else []
        }
    
    def enhance_prediction(self, prediction: dict) -> dict:
        """
        Enhance a scanner prediction with ML optimizations.
        - Use optimized weights
        - Add neural network probability
        """
        # Get neural probability
        neural_prob = self.get_neural_probability(prediction)
        prediction["neural_win_probability"] = neural_prob
        prediction["neural_confidence"] = (
            "High" if neural_prob > 70 else 
            ("Medium" if neural_prob > 50 else "Low")
        )
        
        # Combine ML confidence with neural
        original_conf = prediction.get("ml_confidence", 50)
        combined_conf = (original_conf * 0.6) + (neural_prob * 0.4)
        prediction["combined_ml_score"] = round(combined_conf, 1)
        
        return prediction
    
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
    
    def _scheduled_training(self):
        """Scheduled training that runs every 20 minutes during market hours."""
        print(f"\n[{datetime.now()}] === 20-MINUTE ML TRACKING ===")
        
        if self.is_market_hours():
            print(f"  Market Open - Running full tracking...")
            try:
                # Step 1: Track and update current prices for all predictions
                tracking_result = self.tracker.track_hourly_progress()
                print(f"  ✓ Tracked {tracking_result['predictions_tracked']} predictions")
                print(f"    Trending: +{tracking_result['trending_positive']} | -{tracking_result['trending_negative']}")
                
                if tracking_result['at_target'] > 0:
                    print(f"    🎯 At Target: {tracking_result['at_target']}")
                if tracking_result['at_stop_loss'] > 0:
                    print(f"    ⚠️ At Stop: {tracking_result['at_stop_loss']}")
                
                # Step 2: Validate predictions (check if target/stop hit)
                validation = self.tracker.validate_predictions()
                print(f"  ✓ Validated: {validation['checked']} checked")
                if validation['new_wins'] > 0 or validation['new_losses'] > 0:
                    print(f"    NEW: {validation['new_wins']} wins, {validation['new_losses']} losses")
                
                # Step 3: Train weight optimizer on new outcomes
                trained = 0
                for pred in self.tracker.predictions:
                    if pred["status"] in ["win", "loss"] and not pred.get("_weight_trained"):
                        self.weight_optimizer.learn_from_outcome(pred, pred["status"])
                        pred["_weight_trained"] = True
                        trained += 1
                
                if trained > 0:
                    self.tracker._save_predictions()
                    print(f"  ✓ Weight optimizer learned from {trained} outcomes")
                    
                    # Also add to neural network training data
                    for pred in self.tracker.predictions:
                        if pred["status"] in ["win", "loss"] and not pred.get("_neural_added"):
                            self._add_to_neural_training(pred)
                            pred["_neural_added"] = True
                    self.tracker._save_predictions()
                
                # Step 4: Log summary stats
                stats = self.tracker.get_stats()
                print(f"  📊 Win Rate: {stats['win_rate']}% | Pending: {stats['pending']} | Total: {stats['total_predictions']}")
                
            except Exception as e:
                print(f"  ❌ Error in scheduled training: {e}")
                import traceback
                traceback.print_exc()
        else:
            print(f"  Market Closed - Skipping (9:15 AM - 3:30 PM IST)")
        
        print(f"[{datetime.now()}] === TRACKING COMPLETE ===\n")
    
    def _add_to_neural_training(self, pred: dict):
        """Add prediction outcome to neural network training data."""
        try:
            training_pred = {
                "ticker": pred.get("ticker"),
                "indicators": {
                    "rsi": 35 if "RSI" in str(pred.get("signals_at_prediction", [])) else 50,
                    "macd": 0.5 if "MACD" in str(pred.get("signals_at_prediction", [])) else -0.5,
                    "bollinger_position": 30 if "Bollinger" in str(pred.get("signals_at_prediction", [])) else 50,
                    "volume_ratio": 1.5 if "Volume" in str(pred.get("signals_at_prediction", [])) else 1.0,
                    "trend_score": 3 if "Trend" in str(pred.get("signals_at_prediction", [])) else 2,
                },
                "volatility_pct": pred.get("volatility_pct", 2),
                "risk_reward_ratio": 3,
                "chart_patterns": [],
                "ml_confidence": pred.get("ml_confidence", 50),
                "estimated_days": pred.get("target_days", 30),
                "signals": pred.get("signals_at_prediction", [])
            }
            self.neural.add_training_sample(training_pred, pred["status"])
        except Exception as e:
            print(f"    Error adding to neural training: {e}")
    
    def start_scheduler(self):
        """Start the 20-minute ML training scheduler."""
        import schedule
        import time
        from threading import Thread
        
        if hasattr(self, '_scheduler_running') and self._scheduler_running:
            print("[ML Pipeline] Scheduler already running")
            return {"status": "already_running"}
        
        self._scheduler_running = True
        
        # Schedule every 20 minutes
        schedule.every(20).minutes.do(self._scheduled_training)
        
        # Also run at market open
        schedule.every().day.at("09:15").do(self._scheduled_training)
        
        def run_schedule():
            print(f"[ML Pipeline] Scheduler started - runs every 20 mins during market hours")
            while self._scheduler_running:
                schedule.run_pending()
                time.sleep(30)  # Check every 30 seconds
        
        thread = Thread(target=run_schedule, daemon=True)
        thread.start()
        
        return {
            "status": "started",
            "interval": "20 minutes",
            "market_hours": "9:15 AM - 3:30 PM IST",
            "started_at": datetime.now().isoformat()
        }
    
    def stop_scheduler(self):
        """Stop the scheduler."""
        import schedule
        self._scheduler_running = False
        schedule.clear()
        print("[ML Pipeline] Scheduler stopped")
        return {"status": "stopped"}
    
    def get_scheduler_status(self) -> dict:
        """Get scheduler status."""
        return {
            "running": getattr(self, '_scheduler_running', False),
            "is_market_hours": self.is_market_hours(),
            "current_time": datetime.now().isoformat()
        }


# Global instance
ml_pipeline = MLPipeline()

# NOTE: Auto-start disabled to prevent conflict with main.py scheduler
# To manually start: ml_pipeline.start_scheduler()
