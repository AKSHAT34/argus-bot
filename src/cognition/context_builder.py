"""
Context Builder — Convert retrieved memory + current features into structured context.
Aggregates similar trades and market regime.
"""
import logging
from typing import Dict, List, Optional

from config.settings import DB_PATH

logger = logging.getLogger("cognition.context_builder")


class ContextBuilder:
    """Build compact context for reasoning."""

    def build(
        self,
        ticker: str,
        current_features: Dict[str, float],
        similar_trades: List[Dict],
    ) -> Dict:
        """
        Build structured context.

        Args:
            ticker: Stock symbol
            current_features: Current 41‑feature dict
            similar_trades: Output from memory_retriever.get_similar_trades()

        Returns:
            {
                "current_features": dict,
                "similar_trades_summary": {
                    "avg_outcome": float,
                    "win_rate": float,
                    "best_case": float,
                    "worst_case": float,
                    "count": int
                },
                "market_context": {
                    "regime": str,
                    "volatility": float,
                    "vix_level": float
                }
            }
        """
        # Summarise similar trades
        summary = self._summarise_trades(similar_trades)

        # Get market context
        market_context = self._get_market_context()

        context = {
            "current_features": current_features,
            "similar_trades_summary": summary,
            "market_context": market_context,
        }

        logger.debug("Built context for %s: %d similar trades, avg outcome %.2f%%",
                     ticker, summary["count"], summary["avg_outcome"])
        return context

    def _summarise_trades(self, similar_trades: List[Dict]) -> Dict:
        """Aggregate similar trades into summary statistics."""
        if not similar_trades:
            return {
                "avg_outcome": 0.0,
                "win_rate": 0.0,
                "best_case": 0.0,
                "worst_case": 0.0,
                "count": 0,
            }

        outcomes = [t["outcome_pct"] for t in similar_trades]
        wins = [o for o in outcomes if o > 0]
        losses = [o for o in outcomes if o <= 0]

        avg_outcome = sum(outcomes) / len(outcomes) if outcomes else 0.0
        win_rate = len(wins) / len(outcomes) if outcomes else 0.0
        best_case = max(outcomes) if outcomes else 0.0
        worst_case = min(outcomes) if outcomes else 0.0

        return {
            "avg_outcome": round(avg_outcome, 2),
            "win_rate": round(win_rate, 3),
            "best_case": round(best_case, 2),
            "worst_case": round(worst_case, 2),
            "count": len(similar_trades),
        }

    def _get_market_context(self) -> Dict:
        """Fetch current market regime and volatility from macro table."""
        import sqlite3
        conn = sqlite3.connect(DB_PATH)
        try:
            row = conn.execute(
                """SELECT vix, fii_net, dii_net, nifty_close, usdinr, crude_usd
                   FROM macro
                   ORDER BY date DESC
                   LIMIT 1
                """
            ).fetchone()
        finally:
            conn.close()

        if row is None:
            return {
                "regime": "UNKNOWN",
                "volatility": 0.0,
                "vix_level": 15.0,
            }

        vix = row[0] or 15.0
        fii_net = row[1] or 0.0
        dii_net = row[2] or 0.0
        nifty_close = row[3] or 0.0
        usdinr = row[4] or 0.0
        crude_usd = row[5] or 0.0

        # Determine regime label from VIX level
        if vix < 14:
            regime_label = "LOW_FEAR"
        elif vix > 20:
            regime_label = "HIGH_FEAR"
        else:
            regime_label = "MODERATE"

        return {
            "regime": regime_label,
            "volatility": round(vix / 30, 3),  # Normalised 0–1
            "vix_level": round(vix, 2),
            "fii_flow_cr": round(fii_net, 2),
        }


def get_context_builder() -> ContextBuilder:
    """Singleton instance."""
    if not hasattr(get_context_builder, "_instance"):
        get_context_builder._instance = ContextBuilder()
    return get_context_builder._instance


# Global instance
context_builder = get_context_builder()
