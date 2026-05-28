"""
Strategy Evolution Layer — Enables Argus to identify which strategies perform best
and dynamically favor high‑performing strategies while suppressing underperforming ones.
Strategy‑level intelligence without model retraining.
"""
import json
import logging
import sqlite3
import statistics
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Tuple

from config.settings import DB_PATH

logger = logging.getLogger("cognition.strategy")


class StrategyTracker:
    """Tracks strategy performance and computes strategy scores."""

    # Safety limits for strategy influence
    MIN_MULTIPLIER = 0.8
    MAX_MULTIPLIER = 1.2
    NEUTRAL_SCORE = 0.5  # Used when insufficient data
    
    # Minimum trades required for meaningful score
    MIN_TRADES_FOR_SCORE = 10
    
    def __init__(self, db_path: Optional[str] = None):
        self.db_path = db_path if db_path is not None else DB_PATH
        self._ensure_table_exists()
        logger.info("Strategy tracker initialized (db=%s)", self.db_path)
    
    def _ensure_table_exists(self):
        """Create cognitive_strategy_stats table if it doesn't exist."""
        conn = sqlite3.connect(self.db_path)
        try:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS cognitive_strategy_stats (
                    strategy_tag TEXT PRIMARY KEY,
                    total_trades INTEGER NOT NULL DEFAULT 0,
                    wins INTEGER NOT NULL DEFAULT 0,
                    losses INTEGER NOT NULL DEFAULT 0,
                    avg_return REAL NOT NULL DEFAULT 0.0,
                    last_updated TEXT NOT NULL
                )
            """)
            conn.commit()
            logger.debug("Strategy stats table ensured")
        except sqlite3.Error as e:
            logger.error("Failed to create strategy stats table: %s", e)
        finally:
            conn.close()
    
    @staticmethod
    def derive_strategy_tag(features: Dict[str, float], regime: Optional[str] = None) -> str:
        """
        Derive a deterministic strategy tag from features and market regime.
        
        Strategy tags categorize trades into actionable patterns:
        - HIGH_MOMENTUM_LOW_VOL
        - MEAN_REVERSION_HIGH_VOL
        - BREAKOUT_WITH_SENTIMENT
        - etc.
        """
        # Extract key indicators with fallbacks
        momentum = features.get('t_macd', 0.0)  # MACD as momentum proxy
        rsi = features.get('t_rsi', 50.0)       # RSI (0‑100)
        bb_position = features.get('t_bb_position', 50.0)  # Bollinger Band position (0‑100)
        sentiment = features.get('sentiment_score', 0.0)    # news sentiment (-1 to +1)
        
        # Determine buckets
        momentum_type = "HIGH_MOM" if momentum > 5.0 else "LOW_MOM" if momentum < -5.0 else "NEUTRAL_MOM"
        volatility_type = "HIGH_VOL" if bb_position > 80 else "LOW_VOL" if bb_position < 20 else "MED_VOL"
        rsi_type = "OVERBOUGHT" if rsi > 70 else "OVERSOLD" if rsi < 30 else "NEUTRAL_RSI"
        sentiment_type = "BULLISH" if sentiment > 0.2 else "BEARISH" if sentiment < -0.2 else "NEUTRAL_SENT"
        
        # Incorporate regime if provided
        regime_suffix = ""
        if regime:
            regime_suffix = f"_{regime}"
        
        # Build tag (limit combinations for meaningful grouping)
        # Primary grouping: momentum + volatility (most impactful)
        tag = f"{momentum_type}_{volatility_type}"
        
        # Add RSI if extreme
        if rsi_type in ("OVERBOUGHT", "OVERSOLD"):
            tag += f"_{rsi_type}"
        
        # Add sentiment if strong
        if sentiment_type in ("BULLISH", "BEARISH"):
            tag += f"_{sentiment_type}"
        
        tag += regime_suffix
        
        # Limit tag length (SQLite index friendly)
        if len(tag) > 100:
            tag = tag[:100]
        
        return tag
    
    def update_strategy_stats(self, strategy_tag: str, outcome_pct: float):
        """
        Update statistics for a strategy after a trade closes.
        """
        conn = sqlite3.connect(self.db_path)
        try:
            # Fetch existing stats
            row = conn.execute(
                """SELECT total_trades, wins, losses, avg_return
                   FROM cognitive_strategy_stats WHERE strategy_tag = ?""",
                (strategy_tag,)
            ).fetchone()
            
            if row is None:
                # First trade for this strategy
                total_trades = 1
                wins = 1 if outcome_pct > 0 else 0
                losses = 1 if outcome_pct <= 0 else 0
                avg_return = outcome_pct
            else:
                total_trades, wins, losses, old_avg = row
                total_trades += 1
                wins += 1 if outcome_pct > 0 else 0
                losses += 1 if outcome_pct <= 0 else 0
                # Update rolling average
                avg_return = (old_avg * (total_trades - 1) + outcome_pct) / total_trades
            
            # Insert or replace
            conn.execute(
                """INSERT OR REPLACE INTO cognitive_strategy_stats
                   (strategy_tag, total_trades, wins, losses, avg_return, last_updated)
                   VALUES (?, ?, ?, ?, ?, ?)""",
                (strategy_tag, total_trades, wins, losses, avg_return,
                 datetime.now().isoformat())
            )
            conn.commit()
            
            logger.debug("Updated strategy stats: %s (trades=%d, win_rate=%.1f%%)",
                         strategy_tag, total_trades,
                         (wins / total_trades * 100) if total_trades > 0 else 0.0)
            
        except sqlite3.Error as e:
            logger.error("Failed to update strategy stats for %s: %s", strategy_tag, e)
        finally:
            conn.close()
    
    def update_stats_from_trade(self, trade_id: str, outcome_pct: float):
        """
        Update strategy statistics from a closed trade.
        Fetches features from pattern_memory, computes strategy tag, updates stats.
        """
        conn = sqlite3.connect(self.db_path)
        try:
            row = conn.execute(
                """SELECT ticker, features_json FROM pattern_memory WHERE trade_id = ?""",
                (trade_id,)
            ).fetchone()
            if row is None:
                logger.warning("Trade %s not found in pattern_memory", trade_id)
                return
            ticker, features_json = row
            features = json.loads(features_json) if features_json else {}
        except (sqlite3.Error, json.JSONDecodeError) as e:
            logger.error("Failed to fetch features for trade %s: %s", trade_id, e)
            return
        finally:
            conn.close()
        
        # Compute strategy tag
        strategy_tag = self.derive_strategy_tag(features, regime=None)
        
        # Update stats
        self.update_strategy_stats(strategy_tag, outcome_pct)
        
        # Log per trade (as requested)
        score = self.get_strategy_score(strategy_tag)
        logger.info(
            "STRATEGY: %s | tag %s | score %.3f | outcome %.2f%%",
            trade_id, strategy_tag, score, outcome_pct
        )
    
    def get_strategy_score(self, strategy_tag: str) -> float:
        """
        Compute strategy score ∈ [0, 1] based on historical performance.
        Score = (win_rate * 0.6) + (normalized_avg_return * 0.4)
        Returns NEUTRAL_SCORE if insufficient data.
        """
        conn = sqlite3.connect(self.db_path)
        try:
            row = conn.execute(
                """SELECT total_trades, wins, losses, avg_return
                   FROM cognitive_strategy_stats WHERE strategy_tag = ?""",
                (strategy_tag,)
            ).fetchone()
        except sqlite3.Error as e:
            logger.error("Failed to fetch strategy stats for %s: %s", strategy_tag, e)
            return self.NEUTRAL_SCORE
        finally:
            conn.close()
        
        if row is None:
            return self.NEUTRAL_SCORE
        
        total_trades, wins, losses, avg_return = row
        
        if total_trades < self.MIN_TRADES_FOR_SCORE:
            return self.NEUTRAL_SCORE
        
        win_rate = wins / total_trades if total_trades > 0 else 0.0
        
        # Normalize avg_return between [-1, +1] → [0, 1]
        # Assume returns rarely exceed ±20% per trade
        clamped_return = max(-1.0, min(1.0, avg_return / 100.0))  # outcome_pct is percentage
        normalized_return = (clamped_return + 1.0) / 2.0  # map [-1,1] → [0,1]
        
        # Weighted score
        score = (win_rate * 0.6) + (normalized_return * 0.4)
        
        # Clamp to [0, 1]
        score = max(0.0, min(1.0, score))
        
        logger.debug("Strategy score: %s = %.3f (trades=%d, win_rate=%.1f%%, avg_return=%.2f%%)",
                     strategy_tag, score, total_trades, win_rate * 100, avg_return)
        
        return score
    
    def apply_strategy_weighting(self, confidence: float, strategy_tag: str) -> float:
        """
        Apply strategy‑based weighting to confidence.
        multiplier = 0.8 + 0.4 * strategy_score
        clamped to [MIN_MULTIPLIER, MAX_MULTIPLIER]
        """
        score = self.get_strategy_score(strategy_tag)
        
        # Multiplier formula: 0.8 + 0.4 * score
        # score=0 → 0.8, score=0.5 → 1.0, score=1 → 1.2
        multiplier = 0.8 + 0.4 * score
        multiplier = max(self.MIN_MULTIPLIER, min(self.MAX_MULTIPLIER, multiplier))
        
        weighted = confidence * multiplier
        weighted = max(0.0, min(1.0, weighted))  # final clamp
        
        logger.debug("Strategy weighting: %s score=%.3f → multiplier=%.3f, confidence %.3f → %.3f",
                     strategy_tag, score, multiplier, confidence, weighted)
        
        return weighted
    
    def log_periodic_summary(self):
        """Log top and bottom performing strategies."""
        conn = sqlite3.connect(self.db_path)
        try:
            # Get strategies with enough data
            rows = conn.execute("""
                SELECT strategy_tag, total_trades, wins, losses, avg_return
                FROM cognitive_strategy_stats
                WHERE total_trades >= ?
                ORDER BY (wins * 1.0 / total_trades) DESC
                LIMIT 5
            """, (self.MIN_TRADES_FOR_SCORE,)).fetchall()
        except sqlite3.Error as e:
            logger.error("Failed to fetch strategy summary: %s", e)
            return
        finally:
            conn.close()
        
        if not rows:
            logger.info("STRATEGY SUMMARY: No strategies with sufficient data yet")
            return
        
        # Top strategies
        logger.info("TOP STRATEGIES (min %d trades):", self.MIN_TRADES_FOR_SCORE)
        for tag, total, wins, losses, avg_ret in rows:
            win_rate = (wins / total) * 100 if total > 0 else 0.0
            logger.info("  %s: %d trades, win_rate %.1f%%, avg_return %.2f%%",
                        tag, total, win_rate, avg_ret)
        
        # Bottom strategies (worst performers)
        conn = sqlite3.connect(self.db_path)
        try:
            rows = conn.execute("""
                SELECT strategy_tag, total_trades, wins, losses, avg_return
                FROM cognitive_strategy_stats
                WHERE total_trades >= ?
                ORDER BY (wins * 1.0 / total_trades) ASC
                LIMIT 3
            """, (self.MIN_TRADES_FOR_SCORE,)).fetchall()
        except sqlite3.Error:
            # If error, skip bottom list
            rows = []
        finally:
            conn.close()
        
        if rows:
            logger.info("WORST STRATEGIES (min %d trades):", self.MIN_TRADES_FOR_SCORE)
            for tag, total, wins, losses, avg_ret in rows:
                win_rate = (wins / total) * 100 if total > 0 else 0.0
                logger.info("  %s: %d trades, win_rate %.1f%%, avg_return %.2f%%",
                            tag, total, win_rate, avg_ret)


# Global singleton
strategy_tracker = StrategyTracker()


def install_strategy_tracker():
    """Install the strategy tracker (called during cognitive layer installation)."""
    logger.info("Strategy tracker installed")


# Convenience function for logging per trade
def log_strategy_trade(trade_id: str, strategy_tag: str, score: float,
                       original_confidence: float, weighted_confidence: float):
    """Log strategy impact per trade."""
    multiplier = weighted_confidence / original_confidence if original_confidence > 0 else 1.0
    logger.info(
        "STRATEGY: %s | tag %s | score %.3f | multiplier %.3f | confidence %.3f → %.3f",
        trade_id, strategy_tag, score, multiplier, original_confidence, weighted_confidence
    )


# Module-level convenience alias so `from .strategy import derive_strategy_tag` works
derive_strategy_tag = StrategyTracker.derive_strategy_tag
