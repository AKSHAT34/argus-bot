"""
Backtester — Simulate strategies on historical data.
Validates model performance before deploying weight updates.
"""
import logging
from datetime import datetime
from typing import Dict, List, Optional

import numpy as np
import pandas as pd
import yfinance as yf

from config.settings import INITIAL_CAPITAL
from config.stocks import NIFTY_100

logger = logging.getLogger("ml.backtester")


class Backtester:
    """Simulates trading strategies on historical data."""

    def __init__(self, initial_capital: float = INITIAL_CAPITAL):
        self.initial_capital = initial_capital

    def run_backtest(
        self,
        tickers: list = None,
        period: str = "6mo",
        confidence_threshold: float = 0.6,
    ) -> dict:
        """
        Run a full backtest across the stock universe.

        Returns:
            Dict with P&L, win rate, Sharpe, max drawdown, trade log.
        """
        if tickers is None:
            tickers = NIFTY_100[:20]  # Top 20 for speed

        logger.info("Running backtest: %d tickers, period=%s", len(tickers), period)

        cash = self.initial_capital
        trades = []
        equity_curve = [cash]

        from src.ml.models.ensemble import EnsembleScorer
        scorer = EnsembleScorer()

        for ticker in tickers:
            try:
                data = yf.download(ticker, period=period, progress=False)
                if data.empty or len(data) < 100:
                    continue

                if isinstance(data.columns, pd.MultiIndex):
                    data.columns = data.columns.get_level_values(0)

                from src.processing.technical import compute_all_indicators

                # Slide through history day by day
                for i in range(100, len(data) - 5):
                    window = data.iloc[:i+1]
                    features = compute_all_indicators(window)

                    # Simple feature dict (fill missing with defaults)
                    features["sentiment_score"] = 0.0
                    for k in ["f_pe_zscore", "f_pb_zscore", "f_roe_zscore",
                              "f_roce_zscore", "f_debt_zscore", "f_rev_growth_zscore",
                              "f_margin_zscore", "f_fii_holding", "f_growth_score",
                              "f_quality_score", "f_value_score", "f_momentum_score"]:
                        features[k] = 0.0
                    for k in ["m_vix_level", "m_fii_flow", "m_regime_flag",
                              "m_global_risk", "m_usdinr_trend"]:
                        features[k] = 0.0
                    for k in ["d_52w_proximity", "d_volume_ratio", "d_sector_performance"]:
                        features[k] = 0.0

                    result = scorer.score(features)
                    confidence = result["confidence_score"]

                    if confidence > confidence_threshold:
                        # Simulate entry
                        entry_price = float(data["Close"].iloc[i])
                        exit_price = float(data["Close"].iloc[i + 5])  # 5-day hold
                        ret = (exit_price - entry_price) / entry_price

                        position_size = min(cash * 0.05, cash)
                        pnl = position_size * ret

                        cash += pnl
                        equity_curve.append(cash)

                        trades.append({
                            "ticker": ticker,
                            "entry_date": str(data.index[i].date()),
                            "exit_date": str(data.index[i + 5].date()),
                            "entry_price": round(entry_price, 2),
                            "exit_price": round(exit_price, 2),
                            "return_pct": round(ret * 100, 2),
                            "pnl": round(pnl, 2),
                            "confidence": round(confidence, 4),
                        })

            except Exception as e:
                logger.debug("Backtest failed for %s: %s", ticker, e)
                continue

        # Calculate metrics
        equity = np.array(equity_curve)
        total_return = (equity[-1] - self.initial_capital) / self.initial_capital * 100

        wins = sum(1 for t in trades if t["return_pct"] > 0)
        win_rate = (wins / len(trades) * 100) if trades else 0

        # Sharpe ratio (annualised)
        if len(equity) > 1:
            returns = np.diff(equity) / equity[:-1]
            sharpe = (returns.mean() / returns.std() * np.sqrt(252)) if returns.std() > 0 else 0
        else:
            sharpe = 0

        # Max drawdown
        peak = np.maximum.accumulate(equity)
        drawdown = (peak - equity) / peak * 100
        max_dd = float(drawdown.max())

        result = {
            "total_return_pct": round(total_return, 2),
            "final_equity": round(float(equity[-1]), 2),
            "total_trades": len(trades),
            "win_rate": round(win_rate, 1),
            "sharpe_ratio": round(float(sharpe), 2),
            "max_drawdown_pct": round(max_dd, 2),
            "trades": trades[-20:],  # Last 20 trades
        }

        logger.info("Backtest complete: return=%.1f%%, win_rate=%.1f%%, sharpe=%.2f",
                     total_return, win_rate, sharpe)
        return result
