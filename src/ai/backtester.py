"""
Historical Backtester for Signal Validation
Tests signals against historical data to calculate win rates.
Only passes stocks with >95% historical win rate for similar setups.
"""
import pandas as pd
import numpy as np
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Tuple
import yfinance as yf


class SignalBacktester:
    """
    Backtests trading signals against historical data.
    Validates if similar setups historically achieved targets.
    """
    
    def __init__(self):
        self.lookback_years = 3  # Years of historical data to analyze
        self.hold_periods = [30, 60, 90, 120, 150, 180]  # Days to check target achievement
    
    def backtest_signal(self, ticker: str, current_indicators: dict, 
                       target_return: float = 0.20, stop_loss_pct: float = 0.05) -> dict:
        """
        Backtest current signal against historical similar setups.
        
        Returns dict with:
        - historical_win_rate: % of times similar setup achieved target
        - total_signals: number of similar historical signals found
        - avg_return: average return from similar setups
        - best_hold_period: optimal holding period for this setup
        - passed_validation: True if win rate >= 95%
        """
        try:
            # Fetch 3 years of data
            df = yf.download(ticker, period="3y", progress=False)
            
            if df.empty or len(df) < 250:
                return self._insufficient_data_result()
            
            # Flatten MultiIndex if present
            if isinstance(df.columns, pd.MultiIndex):
                df.columns = df.columns.get_level_values(0)
            
            # Find all historical instances with similar indicators
            similar_signals = self._find_similar_signals(df, current_indicators)
            
            if len(similar_signals) < 5:
                # Not enough historical data for reliable backtest
                return self._insufficient_signals_result(len(similar_signals))
            
            # Calculate win rate for each hold period
            best_result = None
            best_win_rate = 0
            
            for hold_days in self.hold_periods:
                result = self._calculate_win_rate(df, similar_signals, 
                                                  target_return, stop_loss_pct, hold_days)
                if result["win_rate"] > best_win_rate:
                    best_win_rate = result["win_rate"]
                    best_result = result
                    best_result["hold_period_days"] = hold_days
            
            if best_result is None:
                return self._no_profitable_period_result()
            
            # Determine if it passes 95% validation
            passed = best_result["win_rate"] >= 95.0
            
            return {
                "ticker": ticker,
                "historical_win_rate": round(best_result["win_rate"], 1),
                "total_signals_tested": len(similar_signals),
                "wins": best_result["wins"],
                "losses": best_result["losses"],
                "avg_return": round(best_result["avg_return"] * 100, 2),
                "max_return": round(best_result["max_return"] * 100, 2),
                "min_return": round(best_result["min_return"] * 100, 2),
                "best_hold_period": best_result["hold_period_days"],
                "target_achievement_rate": round(best_result["target_hit_rate"], 1),
                "stop_loss_hit_rate": round(best_result["stop_hit_rate"], 1),
                "passed_validation": passed,
                "validation_status": "✅ VALIDATED (>95%)" if passed else "⚠️ NOT VALIDATED",
                "backtest_period": "3 years",
                "signal_criteria": self._describe_criteria(current_indicators)
            }
            
        except Exception as e:
            print(f"Backtest error for {ticker}: {e}")
            return self._error_result(str(e))
    
    def _find_similar_signals(self, df: pd.DataFrame, current_indicators: dict) -> List[int]:
        """
        Find historical dates where indicators were similar to current.
        Uses RSI, MACD direction, and Bollinger position as primary criteria.
        """
        prices = df['Close']
        similar_indices = []
        
        # Current indicator values
        target_rsi = current_indicators.get("rsi", 50)
        target_bb_pos = current_indicators.get("bollinger_position", 50)
        macd_positive = current_indicators.get("macd", 0) > 0
        
        # Calculate historical indicators
        # RSI
        delta = prices.diff()
        gain = (delta.where(delta > 0, 0)).rolling(window=14).mean()
        loss = (-delta.where(delta < 0, 0)).rolling(window=14).mean()
        rs = gain / loss
        historical_rsi = 100 - (100 / (1 + rs))
        
        # MACD
        ema12 = prices.ewm(span=12).mean()
        ema26 = prices.ewm(span=26).mean()
        historical_macd = ema12 - ema26
        
        # Bollinger
        sma20 = prices.rolling(20).mean()
        std20 = prices.rolling(20).std()
        bb_upper = sma20 + 2*std20
        bb_lower = sma20 - 2*std20
        
        # Find matches (leave last 180 days for forward testing)
        for i in range(50, len(df) - 180):
            rsi_val = historical_rsi.iloc[i]
            macd_val = historical_macd.iloc[i]
            
            if pd.isna(rsi_val) or pd.isna(macd_val):
                continue
            
            bb_pos = (prices.iloc[i] - bb_lower.iloc[i]) / (bb_upper.iloc[i] - bb_lower.iloc[i])
            
            # Match criteria (relaxed for more signals, tightened for accuracy)
            rsi_match = abs(rsi_val - target_rsi) < 15  # Within 15 points
            bb_match = abs(bb_pos * 100 - target_bb_pos) < 25  # Within 25%
            macd_match = (macd_val > 0) == macd_positive  # Same direction
            
            # For oversold signals, use stricter RSI matching
            if target_rsi < 35:
                rsi_match = rsi_val < 40  # Any oversold reading
            
            if rsi_match and bb_match and macd_match:
                similar_indices.append(i)
        
        return similar_indices
    
    def _calculate_win_rate(self, df: pd.DataFrame, signal_indices: List[int],
                           target_return: float, stop_loss_pct: float, 
                           hold_days: int) -> dict:
        """
        Calculate win rate for given signals and holding period.
        A win = price reaches target OR doesn't hit stop loss and is profitable.
        """
        prices = df['Close'].values
        wins = 0
        losses = 0
        returns = []
        target_hits = 0
        stop_hits = 0
        
        for idx in signal_indices:
            entry_price = prices[idx]
            target_price = entry_price * (1 + target_return)
            stop_price = entry_price * (1 - stop_loss_pct)
            
            end_idx = min(idx + hold_days, len(prices) - 1)
            
            # Check each day in holding period
            target_hit = False
            stop_hit = False
            max_price = entry_price
            
            for j in range(idx + 1, end_idx + 1):
                current = prices[j]
                max_price = max(max_price, current)
                
                if current >= target_price and not stop_hit:
                    target_hit = True
                    target_hits += 1
                    break
                
                if current <= stop_price and not target_hit:
                    stop_hit = True
                    stop_hits += 1
                    break
            
            # Calculate return
            exit_price = prices[end_idx] if not (target_hit or stop_hit) else (
                target_price if target_hit else stop_price
            )
            trade_return = (exit_price - entry_price) / entry_price
            returns.append(trade_return)
            
            # Determine win/loss
            # Win = hit target OR ended profitable without hitting stop
            if target_hit or (not stop_hit and trade_return > 0):
                wins += 1
            else:
                losses += 1
        
        total = wins + losses
        win_rate = (wins / total * 100) if total > 0 else 0
        
        return {
            "win_rate": win_rate,
            "wins": wins,
            "losses": losses,
            "avg_return": np.mean(returns) if returns else 0,
            "max_return": np.max(returns) if returns else 0,
            "min_return": np.min(returns) if returns else 0,
            "target_hit_rate": (target_hits / total * 100) if total > 0 else 0,
            "stop_hit_rate": (stop_hits / total * 100) if total > 0 else 0
        }
    
    def _describe_criteria(self, indicators: dict) -> str:
        """Generate human-readable description of signal criteria."""
        rsi = indicators.get("rsi", 50)
        if rsi < 30:
            rsi_desc = "RSI Oversold (<30)"
        elif rsi < 40:
            rsi_desc = "RSI Low (30-40)"
        elif rsi > 70:
            rsi_desc = "RSI Overbought (>70)"
        else:
            rsi_desc = f"RSI Neutral ({rsi:.0f})"
        
        macd = indicators.get("macd", 0)
        macd_desc = "MACD Positive" if macd > 0 else "MACD Negative"
        
        bb = indicators.get("bollinger_position", 50)
        if bb < 20:
            bb_desc = "Near Lower Band"
        elif bb > 80:
            bb_desc = "Near Upper Band"
        else:
            bb_desc = "Mid Bollinger"
        
        return f"{rsi_desc} + {macd_desc} + {bb_desc}"
    
    def _insufficient_data_result(self) -> dict:
        return {
            "historical_win_rate": 0,
            "total_signals_tested": 0,
            "passed_validation": False,
            "validation_status": "❌ Insufficient historical data",
            "error": "Need at least 1 year of data"
        }
    
    def _insufficient_signals_result(self, count: int) -> dict:
        return {
            "historical_win_rate": 0,
            "total_signals_tested": count,
            "passed_validation": False,
            "validation_status": f"❌ Only {count} similar signals found",
            "error": "Need at least 5 similar historical signals"
        }
    
    def _no_profitable_period_result(self) -> dict:
        return {
            "historical_win_rate": 0,
            "total_signals_tested": 0,
            "passed_validation": False,
            "validation_status": "❌ No profitable hold period found",
            "error": "Signal not historically profitable"
        }
    
    def _error_result(self, error: str) -> dict:
        return {
            "historical_win_rate": 0,
            "total_signals_tested": 0,
            "passed_validation": False,
            "validation_status": "❌ Backtest failed",
            "error": error
        }


# Singleton
signal_backtester = SignalBacktester()
