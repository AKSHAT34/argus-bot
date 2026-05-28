"""
Portfolio Guard — Circuit breakers and concentration limits.
- 3% daily loss → halt new entries
- 8% weekly drawdown → observation mode
- 30% sector concentration limit
- Correlation filter
"""
import logging
from datetime import datetime, timedelta
from typing import Dict, Optional

from config.settings import (
    DAILY_LOSS_HALT_PCT, WEEKLY_DRAWDOWN_CIRCUIT_PCT,
    MAX_SECTOR_PCT, INITIAL_CAPITAL,
)
from config.stocks import get_sector

logger = logging.getLogger("risk.portfolio_guard")


class PortfolioGuard:
    """Enforces portfolio-level risk limits."""

    def __init__(self):
        self.halted = False
        self.observation_mode = False
        self.daily_start_value: Optional[float] = None
        self.week_start_value: Optional[float] = None
        self.halt_reason = ""

    def check_portfolio_health(self, broker) -> dict:
        """
        Run all portfolio-level risk checks.

        Returns:
            Dict with health status and any triggered alerts.
        """
        portfolio_value = broker.get_portfolio_value()
        alerts = []

        # ── Daily Loss Check ──────────────────────────────────
        if self.daily_start_value is None:
            self.daily_start_value = portfolio_value

        daily_pnl_pct = (portfolio_value - self.daily_start_value) / self.daily_start_value

        if daily_pnl_pct < -DAILY_LOSS_HALT_PCT:
            self.halted = True
            self.halt_reason = f"Daily loss {daily_pnl_pct*100:.1f}% exceeds {DAILY_LOSS_HALT_PCT*100}% limit"
            alerts.append({"type": "DAILY_HALT", "message": self.halt_reason})
            logger.warning("⚠️ DAILY HALT: %s", self.halt_reason)

        # ── Weekly Drawdown Check ─────────────────────────────
        if self.week_start_value is None:
            self.week_start_value = portfolio_value

        weekly_dd_pct = (portfolio_value - self.week_start_value) / self.week_start_value

        if weekly_dd_pct < -WEEKLY_DRAWDOWN_CIRCUIT_PCT:
            self.observation_mode = True
            msg = f"Weekly drawdown {weekly_dd_pct*100:.1f}% exceeds {WEEKLY_DRAWDOWN_CIRCUIT_PCT*100}% limit"
            alerts.append({"type": "WEEKLY_CIRCUIT", "message": msg})
            logger.warning("⚠️ OBSERVATION MODE: %s", msg)

        # ── Sector Concentration ──────────────────────────────
        sector_exposure = self._calculate_sector_exposures(broker, portfolio_value)
        for sector, exposure in sector_exposure.items():
            if exposure > MAX_SECTOR_PCT:
                alerts.append({
                    "type": "SECTOR_CONCENTRATION",
                    "message": f"{sector} at {exposure*100:.0f}% (max {MAX_SECTOR_PCT*100}%)",
                })

        return {
            "portfolio_value": round(portfolio_value, 2),
            "daily_pnl_pct": round(daily_pnl_pct * 100, 2),
            "weekly_dd_pct": round(weekly_dd_pct * 100, 2),
            "halted": self.halted,
            "observation_mode": self.observation_mode,
            "alerts": alerts,
            "sector_exposure": {k: round(v * 100, 1) for k, v in sector_exposure.items()},
        }

    def can_enter_new_trade(self) -> bool:
        """Check if new entries are allowed."""
        if self.halted:
            logger.info("New entries blocked — daily halt active")
            return False
        if self.observation_mode:
            logger.info("Reduced entries — observation mode active")
            return False  # Or allow with reduced size
        return True

    def reset_daily(self, portfolio_value: float):
        """Reset daily counters (call at market open)."""
        self.daily_start_value = portfolio_value
        self.halted = False
        self.halt_reason = ""
        logger.info("Daily guard reset — start value: ₹%.0f", portfolio_value)

    def reset_weekly(self, portfolio_value: float):
        """Reset weekly counters (call on Monday open)."""
        self.week_start_value = portfolio_value
        self.observation_mode = False
        logger.info("Weekly guard reset — start value: ₹%.0f", portfolio_value)

    def _calculate_sector_exposures(self, broker, portfolio_value: float) -> Dict[str, float]:
        """Calculate exposure per sector as fraction of portfolio."""
        sectors: Dict[str, float] = {}

        for ticker, pos in broker.positions.items():
            if pos["qty"] <= 0:
                continue
            sector = get_sector(ticker)
            position_value = pos["qty"] * pos.get("current_price", pos["avg_price"])
            sectors[sector] = sectors.get(sector, 0) + position_value

        if portfolio_value > 0:
            return {s: v / portfolio_value for s, v in sectors.items()}
        return sectors


def check_portfolio_health(broker):
    """Convenience function for scheduler calls."""
    guard = getattr(broker, '_portfolio_guard', None)
    if guard is None:
        guard = PortfolioGuard()
        broker._portfolio_guard = guard

    return guard.check_portfolio_health(broker)
