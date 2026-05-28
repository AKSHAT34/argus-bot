"""
Paper Broker — Virtual ₹50,000 simulator.
Handles: order placement, slippage, brokerage, position book, P&L tracking.
"""
import logging
from datetime import datetime
from typing import Dict, List, Optional

from config.settings import (
    INITIAL_CAPITAL,
    SLIPPAGE_PCT,
    BROKERAGE_PER_ORDER,
    ROUND_TRIP_CHARGES_PCT,
)

logger = logging.getLogger("execution.paper_broker")


class PaperBroker:
    """Virtual broker simulating real trading with costs."""

    def __init__(self, initial_capital: float = INITIAL_CAPITAL):
        self.initial_capital = initial_capital
        self.cash = initial_capital
        self.positions: Dict[str, dict] = {}
        self.trade_log: List[dict] = []
        self.order_count = 0

    def restore_from_db(self):
        """
        Restore open positions from pattern_memory after restart.
        Reconstructs broker state so risk checks and trade selection work correctly.
        """
        import sqlite3
        import json
        from config.settings import DB_PATH

        try:
            conn = sqlite3.connect(DB_PATH)
            rows = conn.execute("""
                SELECT trade_id, ticker, entry_ts, features_json, strategy_tag
                FROM pattern_memory WHERE exit_ts IS NULL
            """).fetchall()
            conn.close()

            if not rows:
                return

            for row in rows:
                trade_id, ticker, entry_ts, feat_json, strategy_tag = row
                features = json.loads(feat_json) if feat_json else {}
                entry_price = features.get("entry_price", 0)

                if entry_price <= 0 or ticker in self.positions:
                    continue

                # Reconstruct position with proper qty
                qty = features.get("qty", 1)
                fill_price = round(entry_price * (1 + SLIPPAGE_PCT), 2)
                order_value = fill_price * qty
                brokerage = BROKERAGE_PER_ORDER
                charges = order_value * ROUND_TRIP_CHARGES_PCT / 2
                total_cost = order_value + brokerage + charges

                self.positions[ticker] = {
                    "qty": qty,
                    "avg_price": fill_price,
                    "current_price": fill_price,
                    "entry_date": entry_ts,
                    "stop_price": fill_price * (1 - 0.04),  # 4% stop
                    "targets": {},
                    "t1_hit": False,
                    "trade_id": trade_id,
                    "swing_data": None,
                    "atr": fill_price * 0.02,
                }
                self.cash -= total_cost
                self.order_count += 1

            if self.positions:
                logger.info("Restored %d positions from DB (cash=₹%.0f)",
                            len(self.positions), self.cash)

        except Exception as e:
            logger.error("Failed to restore positions from DB: %s", e)

    def buy(
        self,
        ticker: str,
        qty: int,
        limit_price: float = None,
        stop_price: float = None,
        targets: dict = None,
        features: dict = None,
        reason: str = "SIGNAL",
    ) -> dict:
        """Execute a paper buy order."""
        market_price = limit_price or self._get_market_price(ticker)
        if market_price is None:
            return {"status": "failed", "reason": "Could not fetch price"}

        fill_price = round(market_price * (1 + SLIPPAGE_PCT), 2)

        order_value = fill_price * qty
        brokerage = BROKERAGE_PER_ORDER
        charges = order_value * ROUND_TRIP_CHARGES_PCT / 2
        total_cost = order_value + brokerage + charges

        if total_cost > self.cash:
            affordable_qty = int(
                (self.cash - brokerage - 100)
                / (fill_price * (1 + ROUND_TRIP_CHARGES_PCT / 2))
            )
            if affordable_qty < 1:
                logger.warning(
                    "BUY REJECTED %s | 1-share impossible: fill=₹%.2f total=₹%.2f cash=₹%.2f",
                    ticker,
                    fill_price,
                    total_cost,
                    self.cash,
                )
                return {
                    "status": "failed",
                    "reason": "1-share impossible: price exceeds available cash",
                    "ticker": ticker,
                    "attempted_qty": qty,
                    "attempted_fill_price": round(fill_price, 2),
                    "attempted_total_cost": round(total_cost, 2),
                    "cash_available": round(self.cash, 2),
                }

            qty = affordable_qty
            order_value = fill_price * qty
            charges = order_value * ROUND_TRIP_CHARGES_PCT / 2
            total_cost = order_value + brokerage + charges

        self.cash -= total_cost
        self.order_count += 1

        trade_id = None
        if features:
            try:
                from src.ml.pattern_memory import record_trade_entry

                trade_id = record_trade_entry(
                    ticker, features, strategy_tag=reason, regime=""
                )
            except Exception:
                pass

        if ticker in self.positions:
            pos = self.positions[ticker]
            old_value = pos["qty"] * pos["avg_price"]
            new_value = old_value + order_value
            pos["qty"] += qty
            pos["avg_price"] = round(new_value / pos["qty"], 2) if pos["qty"] > 0 else 0
        else:
            self.positions[ticker] = {
                "qty": qty,
                "avg_price": fill_price,
                "current_price": fill_price,
                "entry_date": datetime.now().isoformat(),
                "stop_price": stop_price or 0,
                "targets": targets or {},
                "t1_hit": False,
                "trade_id": trade_id,
                "swing_data": None,
                "atr": fill_price * 0.02,
            }

        trade_record = {
            "order_id": self.order_count,
            "timestamp": datetime.now().isoformat(),
            "type": "BUY",
            "ticker": ticker,
            "qty": qty,
            "fill_price": fill_price,
            "order_value": round(order_value, 2),
            "brokerage": brokerage,
            "charges": round(charges, 2),
            "total_cost": round(total_cost, 2),
            "reason": reason,
            "trade_id": trade_id,
        }
        self.trade_log.append(trade_record)

        logger.info(
            "BUY %d %s @ ₹%.2f | Cost: ₹%.0f | Cash: ₹%.0f",
            qty,
            ticker,
            fill_price,
            total_cost,
            self.cash,
        )

        return {"status": "filled", **trade_record}

    def sell(
        self,
        ticker: str,
        qty: int,
        limit_price: float = None,
        reason: str = "SIGNAL",
    ) -> dict:
        """Execute a paper sell order."""
        if ticker not in self.positions or self.positions[ticker]["qty"] < qty:
            avail = self.positions.get(ticker, {}).get("qty", 0)
            return {"status": "failed", "reason": f"Insufficient qty (have {avail})"}

        pos = self.positions[ticker]
        market_price = limit_price or self._get_market_price(ticker)
        if market_price is None:
            market_price = pos.get("current_price", pos["avg_price"])

        fill_price = round(market_price * (1 - SLIPPAGE_PCT), 2)

        order_value = fill_price * qty
        brokerage = BROKERAGE_PER_ORDER
        charges = order_value * ROUND_TRIP_CHARGES_PCT / 2
        net_proceeds = order_value - brokerage - charges

        pnl = (fill_price - pos["avg_price"]) * qty - brokerage - charges
        pnl_pct = ((fill_price - pos["avg_price"]) / pos["avg_price"]) * 100

        self.cash += net_proceeds

        trade_id = pos.get("trade_id")
        if trade_id:
            try:
                from src.ml.pattern_memory import record_trade_exit

                record_trade_exit(trade_id, round(pnl_pct, 2), exit_price=fill_price)
            except Exception:
                pass

        pos["qty"] -= qty
        if pos["qty"] <= 0:
            del self.positions[ticker]

        trade_record = {
            "order_id": self.order_count + 1,
            "timestamp": datetime.now().isoformat(),
            "type": "SELL",
            "ticker": ticker,
            "qty": qty,
            "fill_price": fill_price,
            "order_value": round(order_value, 2),
            "brokerage": brokerage,
            "charges": round(charges, 2),
            "net_proceeds": round(net_proceeds, 2),
            "pnl": round(pnl, 2),
            "pnl_pct": round(pnl_pct, 2),
            "reason": reason,
        }
        self.trade_log.append(trade_record)
        self.order_count += 1

        emoji = "🟢" if pnl > 0 else "🔴"
        logger.info(
            "%s SELL %d %s @ ₹%.2f | PnL: ₹%.0f (%.1f%%) | Cash: ₹%.0f",
            emoji,
            qty,
            ticker,
            fill_price,
            pnl,
            pnl_pct,
            self.cash,
        )

        return {"status": "filled", **trade_record}

    def get_portfolio_value(self) -> float:
        """Total portfolio value (cash + positions at current price)."""
        positions_value = sum(
            pos["qty"] * pos.get("current_price", pos["avg_price"])
            for pos in self.positions.values()
        )
        return self.cash + positions_value

    def update_prices(self):
        """Update current prices for all positions."""
        for ticker in list(self.positions.keys()):
            price = self._get_market_price(ticker)
            if price:
                self.positions[ticker]["current_price"] = price

    def get_open_positions(self) -> List[dict]:
        """Get all open positions with current P&L."""
        positions = []
        for ticker, pos in self.positions.items():
            if pos["qty"] <= 0:
                continue
            current = pos.get("current_price", pos["avg_price"])
            pnl = (current - pos["avg_price"]) * pos["qty"]
            pnl_pct = ((current - pos["avg_price"]) / pos["avg_price"]) * 100
            positions.append(
                {
                    "ticker": ticker,
                    "qty": pos["qty"],
                    "avg_price": pos["avg_price"],
                    "current_price": round(current, 2),
                    "pnl": round(pnl, 2),
                    "pnl_pct": round(pnl_pct, 2),
                    "stop_price": pos.get("stop_price", 0),
                    "targets": pos.get("targets", {}),
                    "entry_date": pos.get("entry_date", ""),
                }
            )
        return positions

    def get_summary(self) -> dict:
        """Get portfolio summary."""
        total_value = self.get_portfolio_value()
        total_return = (total_value - self.initial_capital) / self.initial_capital * 100

        wins = sum(1 for t in self.trade_log if t["type"] == "SELL" and t.get("pnl", 0) > 0)
        losses = sum(1 for t in self.trade_log if t["type"] == "SELL" and t.get("pnl", 0) <= 0)

        positions_value = round(total_value - self.cash, 2)
        cash = round(self.cash, 2)
        return {
            "initial_capital": self.initial_capital,
            "cash": cash,
            "positions_value": positions_value,
            "cash_pct": round((cash / total_value) * 100, 2) if total_value > 0 else 0,
            "deployed_pct": round((positions_value / total_value) * 100, 2) if total_value > 0 else 0,
            "total_value": round(total_value, 2),
            "total_return_pct": round(total_return, 2),
            "open_positions": len(self.positions),
            "total_trades": len(self.trade_log),
            "wins": wins,
            "losses": losses,
            "win_rate": round(wins / (wins + losses) * 100, 1) if (wins + losses) > 0 else 0,
        }

    def _get_market_price(self, ticker: str) -> Optional[float]:
        """Fetch latest market price."""
        try:
            import yfinance as yf
            import pandas as pd

            data = yf.download(ticker, period="1d", progress=False)
            if data.empty:
                return None
            if isinstance(data.columns, pd.MultiIndex):
                data.columns = data.columns.get_level_values(0)
            return round(float(data["Close"].iloc[-1]), 2)
        except Exception:
            return None
