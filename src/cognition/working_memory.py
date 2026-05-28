"""
Working Memory — Lightweight in‑memory store of recent cycles.
Stores last N cycles (default 5) for temporal reasoning.
"""
import logging
from collections import deque
from datetime import datetime
from typing import Dict, List, Optional

logger = logging.getLogger("cognition.working_memory")


class WorkingMemory:
    """Store recent cycles in a rolling deque."""

    def __init__(self, max_cycles: int = 5):
        self.max_cycles = max_cycles
        self.cycles = deque(maxlen=max_cycles)

    def record_cycle(
        self,
        timestamp: datetime,
        top_trades: List[Dict],
        adjustments: List[Dict],
    ):
        """
        Record a completed cognitive cycle.

        Args:
            timestamp: Cycle start time
            top_trades: List of top‑ranked trades (from stock_ranker)
            adjustments: List of adjustment results per ticker
        """
        cycle = {
            "timestamp": timestamp.isoformat(),
            "top_trades": top_trades,
            "adjustments": adjustments,
        }
        self.cycles.append(cycle)
        logger.debug("Recorded cycle %s with %d top trades",
                     timestamp.isoformat(), len(top_trades))

    def get_recent_cycles(self, n: Optional[int] = None) -> List[Dict]:
        """Get the most recent n cycles (or all if n=None)."""
        if n is None:
            return list(self.cycles)
        return list(self.cycles)[-n:]

    def get_confidence_trend(self, ticker: str, lookback: int = 5) -> List[float]:
        """
        Extract confidence trend for a specific ticker across recent cycles.
        Returns list of confidence scores (most recent last).
        """
        scores = []
        for cycle in self.get_recent_cycles(lookback):
            for trade in cycle.get("top_trades", []):
                if trade.get("ticker") == ticker:
                    scores.append(trade.get("confidence_score", 0.0))
                    break
        return scores

    def get_adjustment_history(self, ticker: str) -> List[Dict]:
        """Get all adjustments applied to a ticker across cycles."""
        history = []
        for cycle in self.cycles:
            for adj in cycle.get("adjustments", []):
                if adj.get("ticker") == ticker:
                    history.append(adj)
        return history

    def clear(self):
        """Clear working memory (e.g., on market open)."""
        self.cycles.clear()
        logger.info("Working memory cleared")


def get_working_memory() -> WorkingMemory:
    """Singleton instance."""
    if not hasattr(get_working_memory, "_instance"):
        get_working_memory._instance = WorkingMemory()
    return get_working_memory._instance


# Global instance
working_memory = get_working_memory()
