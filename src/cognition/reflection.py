"""
Reflection Engine — Enables Argus to learn from its own mistakes and successes.
Computes meta‑learning adjustments based on cognitive metrics, stores reflection state,
and applies adaptive signals to improve decision quality without retraining models.
"""
import logging
import sqlite3
import statistics
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Tuple

from config.settings import DB_PATH

logger = logging.getLogger("cognition.reflection")


class ReflectionEngine:
    """Computes and applies meta‑learning adjustments based on cognitive metrics."""

    # Safety limits for reflection adjustments
    MAX_CONFIDENCE_BIAS = 0.1      # ±10% additive adjustment
    MAX_SIMILARITY_WEIGHT = 0.2    # ±20% multiplicative weight
    MAX_RISK_PENALTY = 0.05        # ±5% penalty for false positives

    def __init__(self, db_path: Optional[str] = None):
        self.db_path = db_path if db_path is not None else DB_PATH
        self._ensure_table_exists()
        logger.info("Reflection engine initialized (db=%s)", self.db_path)

    def _ensure_table_exists(self):
        """Create cognitive_reflection_state table if it doesn't exist."""
        conn = sqlite3.connect(self.db_path)
        try:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS cognitive_reflection_state (
                    timestamp TEXT PRIMARY KEY,
                    confidence_bias REAL NOT NULL,
                    similarity_weight REAL NOT NULL,
                    risk_penalty REAL NOT NULL
                )
            """)
            conn.commit()
            logger.debug("Reflection state table ensured")
        except sqlite3.Error as e:
            logger.error("Failed to create reflection state table: %s", e)
        finally:
            conn.close()

    def compute_reflection_state(self, min_trades: int = 30) -> Optional[Dict]:
        """
        Compute reflection adjustments based on cognitive metrics.
        Returns None if insufficient data or computation fails.
        """
        conn = sqlite3.connect(self.db_path)
        try:
            rows = conn.execute("""
                SELECT original_confidence, adjusted_confidence,
                       adjustment_factor, avg_similarity, outcome_pct
                FROM cognitive_metrics
                WHERE outcome_pct IS NOT NULL
                  AND original_confidence IS NOT NULL
                  AND adjusted_confidence IS NOT NULL
                ORDER BY timestamp DESC
                LIMIT 100
            """).fetchall()
        except sqlite3.Error as e:
            logger.error("Failed to fetch cognitive metrics for reflection: %s", e)
            return None
        finally:
            conn.close()

        if len(rows) < min_trades:
            logger.debug("Insufficient data for reflection: %d trades (<%d)",
                         len(rows), min_trades)
            return None

        # Unpack columns
        orig_conf = [r[0] for r in rows]
        adj_conf = [r[1] for r in rows]
        adj_factor = [r[2] for r in rows]
        similarities = [r[3] for r in rows]
        outcomes = [r[4] for r in rows]

        # 1. Adjustment factor vs outcome correlation
        confidence_bias = self._compute_confidence_bias(adj_factor, outcomes)

        # 2. Similarity vs success correlation
        similarity_weight = self._compute_similarity_weight(similarities, outcomes)

        # 3. Confidence calibration penalty
        risk_penalty = self._compute_risk_penalty(orig_conf, outcomes)

        # Apply safety limits
        confidence_bias = max(-self.MAX_CONFIDENCE_BIAS,
                              min(self.MAX_CONFIDENCE_BIAS, confidence_bias))
        similarity_weight = max(-self.MAX_SIMILARITY_WEIGHT,
                                min(self.MAX_SIMILARITY_WEIGHT, similarity_weight))
        risk_penalty = max(-self.MAX_RISK_PENALTY,
                           min(self.MAX_RISK_PENALTY, risk_penalty))

        logger.debug(
            "Reflection computed: bias=%.4f, weight=%.4f, penalty=%.4f",
            confidence_bias, similarity_weight, risk_penalty
        )

        return {
            "confidence_bias": confidence_bias,
            "similarity_weight": similarity_weight,
            "risk_penalty": risk_penalty,
        }

    def _compute_confidence_bias(self, adj_factors: List[float],
                                 outcomes: List[float]) -> float:
        """
        Compute additive bias based on adjustment factor performance.
        Positive if upward adjustments correlate with positive outcomes.
        """
        if len(adj_factors) < 5:
            return 0.0

        # Split into positive vs neutral/negative adjustments
        pos_adj_outcomes = []
        other_outcomes = []
        for adj, outcome in zip(adj_factors, outcomes):
            if adj > 1.0:  # upward adjustment
                pos_adj_outcomes.append(outcome)
            else:
                other_outcomes.append(outcome)

        if not pos_adj_outcomes or not other_outcomes:
            return 0.0

        avg_pos = statistics.mean(pos_adj_outcomes)
        avg_other = statistics.mean(other_outcomes)
        diff = avg_pos - avg_other

        # Map outcome difference to bias adjustment (max ±0.1)
        # 5% outcome difference → 0.1 bias
        bias = diff * 0.02  # scaling factor
        return max(-0.1, min(0.1, bias))

    def _compute_similarity_weight(self, similarities: List[Optional[float]],
                                   outcomes: List[float]) -> float:
        """
        Compute similarity weight multiplier.
        Positive if high‑similarity trades perform better.
        """
        # Filter out None similarities
        valid = [(sim, outcome) for sim, outcome in zip(similarities, outcomes)
                 if sim is not None]
        if len(valid) < 5:
            return 0.0

        sim_vals, out_vals = zip(*valid)

        # Split at median similarity
        median = statistics.median(sim_vals)
        high = [out for sim, out in valid if sim > median]
        low = [out for sim, out in valid if sim <= median]

        if not high or not low:
            return 0.0

        avg_high = statistics.mean(high)
        avg_low = statistics.mean(low)
        diff = avg_high - avg_low

        # Map outcome difference to weight (max ±0.2)
        weight = diff * 0.04  # scaling factor
        return max(-0.2, min(0.2, weight))

    def _compute_risk_penalty(self, confidences: List[float],
                              outcomes: List[float]) -> float:
        """
        Compute penalty for overconfidence (false positives).
        Positive if confidence > actual win rate → penalty.
        """
        # Only consider trades where confidence > 0.5 (predicted win)
        pred_wins = [(conf, outcome) for conf, outcome in zip(confidences, outcomes)
                     if conf > 0.5]
        if len(pred_wins) < 5:
            return 0.0

        # Compute actual win rate among predicted wins
        actual_wins = sum(1 for _, outcome in pred_wins if outcome > 0)
        win_rate = actual_wins / len(pred_wins)

        # Average confidence among predicted wins
        avg_confidence = statistics.mean(conf for conf, _ in pred_wins)

        # If confidence > win rate → overconfidence → positive penalty
        # If confidence < win rate → underconfidence → negative penalty (boost)
        penalty = (avg_confidence - win_rate) * 0.1  # scaling
        return max(-0.05, min(0.05, penalty))

    def update_reflection_state(self) -> bool:
        """
        Compute and store new reflection state.
        Returns True if update succeeded, False otherwise.
        """
        state = self.compute_reflection_state(min_trades=30)
        if state is None:
            logger.debug("Skipping reflection update (insufficient data)")
            return False

        conn = sqlite3.connect(self.db_path)
        try:
            # Keep only the last 10 reflection states
            count = conn.execute(
                "SELECT COUNT(*) FROM cognitive_reflection_state"
            ).fetchone()[0]
            if count >= 10:
                # Delete the oldest state(s) beyond limit
                conn.execute(
                    "DELETE FROM cognitive_reflection_state WHERE timestamp IN ("
                    "SELECT timestamp FROM cognitive_reflection_state "
                    "ORDER BY timestamp ASC LIMIT ?)",
                    (count - 9,)  # Keep 9 existing + 1 new = 10 total
                )
            # Insert new state
            conn.execute(
                """INSERT INTO cognitive_reflection_state
                   (timestamp, confidence_bias, similarity_weight, risk_penalty)
                   VALUES (?, ?, ?, ?)""",
                (datetime.now().isoformat(),
                 state["confidence_bias"],
                 state["similarity_weight"],
                 state["risk_penalty"])
            )
            conn.commit()
            logger.info(
                "REFLECTION UPDATE: bias %.3f, weight %.3f, penalty %.3f",
                state["confidence_bias"],
                state["similarity_weight"],
                state["risk_penalty"]
            )
            return True
        except sqlite3.Error as e:
            logger.error("Failed to store reflection state: %s", e)
            return False
        finally:
            conn.close()

    def get_latest_state(self) -> Optional[Dict]:
        """Retrieve the most recent reflection state."""
        conn = sqlite3.connect(self.db_path)
        try:
            row = conn.execute("""
                SELECT confidence_bias, similarity_weight, risk_penalty
                FROM cognitive_reflection_state
                ORDER BY timestamp DESC LIMIT 1
            """).fetchone()
        except sqlite3.Error as e:
            logger.error("Failed to fetch reflection state: %s", e)
            return None
        finally:
            conn.close()

        if row is None:
            return None

        return {
            "confidence_bias": row[0],
            "similarity_weight": row[1],
            "risk_penalty": row[2],
        }

    def apply_reflection_adjustment(self, adjusted_confidence: float,
                                    similarity_score: Optional[float] = None) -> float:
        """
        Apply reflection adjustments to a confidence score.
        Returns clamped confidence ∈ [0, 1].
        """
        state = self.get_latest_state()
        if state is None:
            return max(0.0, min(1.0, adjusted_confidence))

        # 1. Additive bias
        result = adjusted_confidence + state["confidence_bias"]

        # 2. Similarity‑weighted multiplier
        if similarity_score is not None:
            multiplier = 1.0 + state["similarity_weight"] * similarity_score
            result *= multiplier

        # 3. Risk penalty (applied as additive penalty for overconfidence)
        # Only apply if confidence > 0.5 (predicted win)
        if result > 0.5:
            result -= state["risk_penalty"]

        # Clamp to [0, 1]
        result = max(0.0, min(1.0, result))
        return result


# Global singleton
reflection_engine = ReflectionEngine()


def install_reflection():
    """Install the reflection engine (called during cognitive layer installation)."""
    logger.info("Reflection engine installed")