"""
Compounder — Reinvests profits, tracks compounding, generates weekly reports.
"""
import json
import logging
from datetime import datetime
from pathlib import Path
from typing import Optional

from config.settings import INITIAL_CAPITAL, LOGS_DIR

logger = logging.getLogger("risk.compounder")

COMPOUND_LOG = LOGS_DIR / "compounding.json"


class Compounder:
    """Tracks profit reinvestment and portfolio growth."""

    def __init__(self, initial_capital: float = INITIAL_CAPITAL):
        self.initial_capital = initial_capital
        self.history = self._load_history()

    def _load_history(self) -> list:
        if COMPOUND_LOG.exists():
            try:
                with open(COMPOUND_LOG) as f:
                    return json.load(f)
            except Exception:
                pass
        return []

    def _save_history(self):
        with open(COMPOUND_LOG, "w") as f:
            json.dump(self.history, f, indent=2)

    def record_snapshot(self, portfolio_value: float, cash: float):
        """Record weekly portfolio snapshot for compounding tracking."""
        snapshot = {
            "date": datetime.now().isoformat(),
            "portfolio_value": round(portfolio_value, 2),
            "cash": round(cash, 2),
            "total_return_pct": round(
                (portfolio_value - self.initial_capital) / self.initial_capital * 100, 2
            ),
            "cagr_pct": self._calculate_cagr(portfolio_value),
        }

        self.history.append(snapshot)
        self._save_history()

        logger.info("Compound snapshot: ₹%.0f (%.1f%% return)",
                     portfolio_value, snapshot["total_return_pct"])
        return snapshot

    def _calculate_cagr(self, current_value: float) -> float:
        """Calculate CAGR (annualised return)."""
        if not self.history or self.initial_capital <= 0:
            return 0.0

        first = self.history[0]
        try:
            start_date = datetime.fromisoformat(first["date"])
        except (KeyError, ValueError):
            return 0.0

        days_elapsed = (datetime.now() - start_date).days
        if days_elapsed < 7:
            return 0.0

        years = days_elapsed / 365.25
        return round(
            ((current_value / self.initial_capital) ** (1 / years) - 1) * 100, 2
        )

    def get_compounding_report(self) -> dict:
        """Generate a compounding summary."""
        if not self.history:
            return {"status": "no_data"}

        latest = self.history[-1]
        return {
            "initial_capital": self.initial_capital,
            "current_value": latest["portfolio_value"],
            "total_return_pct": latest["total_return_pct"],
            "cagr_pct": latest["cagr_pct"],
            "snapshots": len(self.history),
            "first_date": self.history[0]["date"],
            "latest_date": latest["date"],
        }
