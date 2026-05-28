"""
Cognitive Evaluator — Measures the impact of the cognitive layer on trading performance.
Tracks original vs adjusted confidence, links adjustments to trade outcomes,
and generates periodic insights about cognitive layer effectiveness.
"""
import json
import logging
import sqlite3
import statistics
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Tuple

from config.settings import DB_PATH
from .reflection import reflection_engine
from .strategy import strategy_tracker

logger = logging.getLogger("cognition.evaluator")


class CognitiveEvaluator:
    """Tracks cognitive adjustments and evaluates their impact on trade outcomes."""

    def __init__(self, db_path: Optional[str] = None):
        self.db_path = db_path if db_path is not None else DB_PATH
        self.last_summary_date = datetime.now().date()
        self._ensure_table_exists()
        self._patch_pattern_memory()
        logger.info("Cognitive evaluator initialized (db=%s)", self.db_path)

    def _ensure_table_exists(self):
        """Create cognitive_metrics table if it doesn't exist."""
        conn = sqlite3.connect(self.db_path)
        try:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS cognitive_metrics (
                    trade_id TEXT PRIMARY KEY,
                    ticker TEXT NOT NULL,
                    timestamp TEXT NOT NULL,
                    original_confidence REAL NOT NULL,
                    adjusted_confidence REAL NOT NULL,
                    adjustment_factor REAL NOT NULL,
                    reason_code TEXT NOT NULL,
                    avg_similarity REAL,
                    predicted_win_baseline INTEGER NOT NULL,  -- 1 if original_confidence > 0.5 else 0
                    predicted_win_cognitive INTEGER NOT NULL, -- 1 if adjusted_confidence > 0.5 else 0
                    outcome_pct REAL,
                    FOREIGN KEY (trade_id) REFERENCES pattern_memory (trade_id)
                )
            """)
            # Index for fast lookups by ticker and timestamp
            conn.execute("CREATE INDEX IF NOT EXISTS idx_cognitive_ticker ON cognitive_metrics (ticker)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_cognitive_timestamp ON cognitive_metrics (timestamp)")
            conn.commit()
        finally:
            conn.close()

    def _patch_pattern_memory(self):
        """
        Monkey-patch pattern_memory functions to automatically capture cognitive metrics.
        Non-invasive — original functions remain unchanged but are wrapped.
        """
        try:
            from src.ml.pattern_memory import record_trade_entry as original_record_entry
            from src.ml.pattern_memory import record_trade_exit as original_record_exit
            import functools

            # ----- Patch record_trade_entry -----
            @functools.wraps(original_record_entry)
            def wrapped_record_trade_entry(
                ticker: str,
                features: Dict[str, float],
                strategy_tag: str = "",
                regime: str = "",
            ) -> str:
                # Call original function to get trade_id
                trade_id = original_record_entry(ticker, features, strategy_tag, regime)
                # Link to most recent cognitive adjustment for this ticker
                self._link_trade_to_adjustment(trade_id, ticker)
                return trade_id

            # ----- Patch record_trade_exit -----
            @functools.wraps(original_record_exit)
            def wrapped_record_trade_exit(trade_id: str, outcome_pct: float):
                # Call original function first
                original_record_exit(trade_id, outcome_pct)
                # Record outcome in cognitive metrics
                self.record_trade_outcome(trade_id, outcome_pct)

            # Replace the original functions
            import src.ml.pattern_memory
            src.ml.pattern_memory.record_trade_entry = wrapped_record_trade_entry
            src.ml.pattern_memory.record_trade_exit = wrapped_record_trade_exit
            logger.debug("Patched pattern_memory functions for cognitive evaluation")
        except ImportError as e:
            logger.warning("Could not patch pattern_memory functions: %s", e)

    def record_adjustment(
        self,
        ticker: str,
        original_confidence: float,
        adjusted_confidence: float,
        adjustment_factor: float,
        reason_code: str,
        avg_similarity: Optional[float] = None,
    ):
        """
        Record a cognitive adjustment for a ticker.
        Called by the cognitive integrator after each scoring cycle.
        """
        conn = sqlite3.connect(self.db_path)
        try:
            predicted_win_baseline = 1 if original_confidence > 0.5 else 0
            predicted_win_cognitive = 1 if adjusted_confidence > 0.5 else 0
            conn.execute(
                """INSERT INTO cognitive_metrics
                   (trade_id, ticker, timestamp, original_confidence,
                    adjusted_confidence, adjustment_factor, reason_code, avg_similarity,
                    predicted_win_baseline, predicted_win_cognitive)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    None,  # trade_id will be filled when trade is linked
                    ticker,
                    datetime.now().isoformat(),
                    original_confidence,
                    adjusted_confidence,
                    adjustment_factor,
                    reason_code,
                    avg_similarity,
                    predicted_win_baseline,
                    predicted_win_cognitive,
                ),
            )
            conn.commit()
            logger.debug("Recorded cognitive adjustment for %s (factor %.3f)", ticker, adjustment_factor)
        except sqlite3.Error as e:
            logger.error("Failed to record cognitive adjustment for %s: %s", ticker, e)
        finally:
            conn.close()

    def _link_trade_to_adjustment(self, trade_id: str, ticker: str):
        """
        Link a newly created trade to the most recent cognitive adjustment for its ticker.
        """
        conn = sqlite3.connect(self.db_path)
        try:
            # Find the most recent adjustment for this ticker that hasn't been linked yet
            row = conn.execute(
                """SELECT rowid FROM cognitive_metrics
                   WHERE ticker = ? AND trade_id IS NULL
                   ORDER BY timestamp DESC LIMIT 1""",
                (ticker,)
            ).fetchone()
            if row:
                conn.execute(
                    "UPDATE cognitive_metrics SET trade_id = ? WHERE rowid = ?",
                    (trade_id, row[0])
                )
                conn.commit()
                logger.debug("Linked trade %s to cognitive adjustment", trade_id)
            else:
                # No adjustment found — this can happen if cognitive layer is disabled
                # or if the ticker wasn't scored in the current cycle.
                logger.debug("No cognitive adjustment found for trade %s (%s)", trade_id, ticker)
        except sqlite3.Error as e:
            logger.error("Failed to link trade %s to adjustment: %s", trade_id, e)
        finally:
            conn.close()

    def record_trade_outcome(self, trade_id: str, outcome_pct: float):
        """
        Record the outcome of a closed trade.
        Called by pattern_memory.record_trade_exit (patched).
        """
        conn = sqlite3.connect(self.db_path)
        try:
            # Fetch cognitive metrics before updating
            row = conn.execute(
                """SELECT original_confidence, adjusted_confidence, adjustment_factor,
                          reason_code, avg_similarity, predicted_win_baseline, predicted_win_cognitive
                   FROM cognitive_metrics WHERE trade_id = ?""",
                (trade_id,)
            ).fetchone()
            
            if row:
                orig, adj, factor, reason, sim, pred_base, pred_cog = row
                # Log per-trade details
                logger.info(
                    "COGNITIVE TRADE: %s | orig %.3f → adj %.3f (factor %.3f) | "
                    "predicted baseline %s → cognitive %s | outcome %.2f%% | "
                    "similarity %.2f | reason %s",
                    trade_id, orig, adj, factor,
                    "WIN" if pred_base else "LOSS",
                    "WIN" if pred_cog else "LOSS",
                    outcome_pct,
                    sim if sim is not None else 0.0,
                    reason,
                )
            
            # Update outcome
            conn.execute(
                "UPDATE cognitive_metrics SET outcome_pct = ? WHERE trade_id = ?",
                (outcome_pct, trade_id)
            )
            conn.commit()
            logger.debug("Recorded outcome %.2f%% for trade %s", outcome_pct, trade_id)
            
            # Update strategy statistics
            strategy_tracker.update_stats_from_trade(trade_id, outcome_pct)
            
            # Log periodic summary every 50 closed trades
            count = conn.execute(
                "SELECT COUNT(*) FROM cognitive_metrics WHERE outcome_pct IS NOT NULL"
            ).fetchone()[0]
            if count % 50 == 0:  # Every 50 trades
                self.log_periodic_summary()
                reflection_engine.update_reflection_state()
                strategy_tracker.log_periodic_summary()
            
            # Daily summary check
            today = datetime.now().date()
            if today != self.last_summary_date:
                self.log_periodic_summary()
                self.last_summary_date = today
                reflection_engine.update_reflection_state()
                strategy_tracker.log_periodic_summary()
        except sqlite3.Error as e:
            logger.error("Failed to record outcome for trade %s: %s", trade_id, e)
        finally:
            conn.close()

    def get_performance_summary(self, min_trades: int = 20) -> Optional[Dict]:
        """
        Compute performance comparison between baseline (original) and cognitive (adjusted) confidence.
        Returns None if insufficient data.
        """
        conn = sqlite3.connect(self.db_path)
        try:
            rows = conn.execute(
                """SELECT original_confidence, adjusted_confidence, outcome_pct
                   FROM cognitive_metrics
                   WHERE outcome_pct IS NOT NULL
                     AND original_confidence IS NOT NULL
                     AND adjusted_confidence IS NOT NULL"""
            ).fetchall()
        finally:
            conn.close()

        if len(rows) < min_trades:
            return None

        # Split trades into predicted wins/losses for baseline and cognitive
        baseline_wins = 0
        cognitive_wins = 0
        total_baseline = len(rows)
        total_cognitive = len(rows)
        baseline_returns = []
        cognitive_returns = []

        for orig, adj, outcome in rows:
            # Baseline prediction: original confidence > 0.5 → predicted win
            if orig > 0.5:
                baseline_wins += 1 if outcome > 0 else 0
                baseline_returns.append(outcome)
            # Cognitive prediction: adjusted confidence > 0.5 → predicted win
            if adj > 0.5:
                cognitive_wins += 1 if outcome > 0 else 0
                cognitive_returns.append(outcome)

        win_rate_baseline = baseline_wins / total_baseline if total_baseline > 0 else 0.0
        win_rate_cognitive = cognitive_wins / total_cognitive if total_cognitive > 0 else 0.0
        avg_return_baseline = statistics.mean(baseline_returns) if baseline_returns else 0.0
        avg_return_cognitive = statistics.mean(cognitive_returns) if cognitive_returns else 0.0

        avg_return_delta = avg_return_cognitive - avg_return_baseline
        improvement_ratio = win_rate_cognitive / win_rate_baseline if win_rate_baseline > 0 else 0.0
        
        return {
            "total_trades": len(rows),
            "win_rate_baseline": round(win_rate_baseline, 4),
            "win_rate_cognitive": round(win_rate_cognitive, 4),
            "avg_return_baseline": round(avg_return_baseline, 4),
            "avg_return_cognitive": round(avg_return_cognitive, 4),
            "avg_return_delta": round(avg_return_delta, 4),
            "improvement_ratio": round(improvement_ratio, 3),
            "net_improvement_pct": round((win_rate_cognitive - win_rate_baseline) * 100, 2),
        }

    def generate_insights(self) -> List[str]:
        """
        Generate deterministic insights from stored cognitive metrics.
        Pure Python, no LLM, based on statistical patterns.
        """
        conn = sqlite3.connect(self.db_path)
        try:
            rows = conn.execute(
                """SELECT adjustment_factor, avg_similarity, outcome_pct
                   FROM cognitive_metrics
                   WHERE outcome_pct IS NOT NULL
                     AND adjustment_factor IS NOT NULL
                     AND avg_similarity IS NOT NULL"""
            ).fetchall()
        finally:
            conn.close()

        if len(rows) < 10:
            return ["Insufficient data for insights (need at least 10 closed trades)."]

        insights = []
        adjustment_factors = [r[0] for r in rows]
        similarities = [r[1] for r in rows]
        outcomes = [r[2] for r in rows]

        # Insight 1: Correlation between adjustment factor and outcome
        if len(adjustment_factors) >= 5:
            # Split into positive vs negative adjustment
            pos_adj_outcomes = [outcome for adj, outcome in zip(adjustment_factors, outcomes) if adj > 1.0]
            neg_adj_outcomes = [outcome for adj, outcome in zip(adjustment_factors, outcomes) if adj < 1.0]
            if pos_adj_outcomes and neg_adj_outcomes:
                avg_pos = statistics.mean(pos_adj_outcomes)
                avg_neg = statistics.mean(neg_adj_outcomes)
                if avg_pos > avg_neg:
                    insights.append(f"Positive adjustments (factor >1.0) correlate with better outcomes (+{abs(avg_pos - avg_neg):.2f}% avg).")
                else:
                    insights.append(f"Negative adjustments (factor <1.0) correlate with better outcomes (+{abs(avg_neg - avg_pos):.2f}% avg).")

        # Insight 2: High similarity trades perform better
        if len(similarities) >= 5:
            high_sim = [outcome for sim, outcome in zip(similarities, outcomes) if sim > 0.8]
            low_sim = [outcome for sim, outcome in zip(similarities, outcomes) if sim <= 0.8]
            if high_sim and low_sim:
                avg_high = statistics.mean(high_sim)
                avg_low = statistics.mean(low_sim)
                if avg_high > avg_low:
                    insights.append(f"High similarity trades (>0.8) show +{abs(avg_high - avg_low):.2f}% better average returns.")

        # Insight 3: Cognitive layer impact on win rate
        summary = self.get_performance_summary(min_trades=10)
        if summary and summary["net_improvement_pct"] > 0:
            insights.append(f"Cognitive layer improves win rate by +{summary['net_improvement_pct']:.1f}% over baseline.")
        elif summary and summary["net_improvement_pct"] < 0:
            insights.append(f"Cognitive layer reduces win rate by {abs(summary['net_improvement_pct']):.1f}% vs baseline.")

        return insights if insights else ["No strong patterns detected yet. Continue collecting trade data."]

    def log_periodic_summary(self):
        """Log a summary of cognitive layer performance to cognition.log."""
        summary = self.get_performance_summary(min_trades=10)
        if summary:
            logger.info(
                "COGNITIVE SUMMARY: %d trades | baseline WR %.1f%% → cognitive WR %.1f%% (Δ%+.1f%%) | "
                "avg return baseline %.2f%% → cognitive %.2f%% (Δ%+.2f%%) | improvement ratio %.2f",
                summary["total_trades"],
                summary["win_rate_baseline"] * 100,
                summary["win_rate_cognitive"] * 100,
                summary["net_improvement_pct"],
                summary["avg_return_baseline"] * 100,
                summary["avg_return_cognitive"] * 100,
                summary["avg_return_delta"] * 100,
                summary["improvement_ratio"],
            )
            insights = self.generate_insights()
            for insight in insights:
                logger.info("INSIGHT: %s", insight)
        else:
            logger.info("COGNITIVE SUMMARY: Insufficient data (need at least 10 closed trades).")


# Global singleton
evaluator = CognitiveEvaluator()


def install_evaluator():
    """
    Install the cognitive evaluator (called during cognitive layer installation).
    This ensures the evaluator is active and patching is applied.
    """
    # Just creating the global instance is enough
    logger.info("Cognitive evaluator installed")