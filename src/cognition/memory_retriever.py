"""
Memory Retriever — Query pattern_memory for similar past trades.
Uses cosine similarity on 41‑feature vectors.
"""
import json
import logging
import sqlite3
from datetime import datetime, timedelta
from functools import lru_cache
from typing import Dict, List, Optional, Tuple

import numpy as np

from config.settings import DB_PATH, COGNITIVE_TOP_K, COGNITIVE_CACHE_SIZE, COGNITIVE_SIMILARITY_THRESHOLD

logger = logging.getLogger("cognition.memory_retriever")


class MemoryRetriever:
    """Retrieve similar past trades from pattern_memory."""

    def __init__(self):
        self.top_k = COGNITIVE_TOP_K
        self.similarity_threshold = COGNITIVE_SIMILARITY_THRESHOLD

    @lru_cache(maxsize=COGNITIVE_CACHE_SIZE)
    def get_similar_trades(
        self,
        ticker: str,
        feature_vector: Tuple[float, ...],  # Hashed tuple for caching
    ) -> List[Dict]:
        """
        Retrieve top‑K similar past trades for the given ticker and feature vector.

        Args:
            ticker: Stock symbol (e.g., 'RELIANCE.NS')
            feature_vector: Flattened tuple of 41 feature values (order must be consistent)

        Returns:
            List of dicts, each containing:
                ticker (str),
                similarity (float),
                outcome_pct (float),
                regime (str),
                features (dict)
        """
        # Convert tuple back to numpy array
        current_features = np.array(feature_vector, dtype=np.float32)

        # Load past trades for this ticker (only completed trades)
        past_trades = self._load_trades_for_ticker(ticker)
        if not past_trades:
            return []

        similarities = []
        for trade in past_trades:
            sim = self._cosine_similarity(current_features, trade["features_array"])
            if sim >= self.similarity_threshold:
                similarities.append((sim, trade))

        # Sort by similarity descending
        similarities.sort(key=lambda x: x[0], reverse=True)

        # Build response
        results = []
        for sim, trade in similarities[:self.top_k]:
            results.append({
                "ticker": trade["ticker"],
                "similarity": round(sim, 4),
                "outcome_pct": trade["outcome_pct"],
                "regime": trade["regime"],
                "features": trade["features"],  # original dict
            })

        logger.debug("Retrieved %d similar trades for %s (max similarity %.3f)",
                     len(results), ticker, similarities[0][0] if similarities else 0.0)
        return results

    def _load_trades_for_ticker(self, ticker: str) -> List[Dict]:
        """Load completed trades for a ticker from pattern_memory."""
        conn = sqlite3.connect(DB_PATH)
        try:
            rows = conn.execute(
                """SELECT trade_id, ticker, entry_ts, exit_ts,
                          features_json, outcome_pct, strategy_tag, regime
                   FROM pattern_memory
                   WHERE ticker = ? AND exit_ts IS NOT NULL
                   ORDER BY exit_ts DESC
                   LIMIT 500  -- Limit to most recent 500 trades per ticker
                """,
                (ticker,)
            ).fetchall()
        finally:
            conn.close()

        trades = []
        for row in rows:
            try:
                features_dict = json.loads(row[4]) if row[4] else {}
                # Convert dict to array with consistent key ordering
                feature_keys = sorted(features_dict.keys())
                features_array = np.array([features_dict[k] for k in feature_keys], dtype=np.float32)

                trades.append({
                    "trade_id": row[0],
                    "ticker": row[1],
                    "entry_ts": row[2],
                    "exit_ts": row[3],
                    "features": features_dict,
                    "features_array": features_array,
                    "outcome_pct": row[5],
                    "strategy_tag": row[6],
                    "regime": row[7] or "",
                })
            except Exception as e:
                logger.warning("Failed to parse trade %s: %s", row[0], e)
                continue

        return trades

    @staticmethod
    def _cosine_similarity(a: np.ndarray, b: np.ndarray) -> float:
        """Compute cosine similarity between two vectors."""
        norm_a = np.linalg.norm(a)
        norm_b = np.linalg.norm(b)
        if norm_a == 0 or norm_b == 0:
            return 0.0
        return float(np.dot(a, b) / (norm_a * norm_b))

    def prepare_feature_tuple(self, feature_dict: Dict[str, float]) -> Tuple[float, ...]:
        """
        Convert feature dict to a tuple with consistent key ordering.
        This tuple is used for caching.
        """
        # Sort keys to guarantee consistent ordering
        keys = sorted(feature_dict.keys())
        return tuple(feature_dict[k] for k in keys)


def get_memory_retriever() -> MemoryRetriever:
    """Singleton instance."""
    if not hasattr(get_memory_retriever, "_instance"):
        get_memory_retriever._instance = MemoryRetriever()
    return get_memory_retriever._instance


# Global instance
memory_retriever = get_memory_retriever()
