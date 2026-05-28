"""
Multi-Timeframe Feature Engine
Computes weekly and monthly indicators alongside daily features.
Timeframe alignment (daily+weekly+monthly all bullish) is a strong signal.

Adds 13 features: 8 weekly + 4 monthly + 1 alignment score.
"""
import logging
from typing import Dict, Optional
import numpy as np
import pandas as pd

logger = logging.getLogger("processing.multi_timeframe")

# Cache: refreshed once per day, not every 5-min cycle
_weekly_cache: Dict[str, Dict[str, float]] = {}
_monthly_cache: Dict[str, Dict[str, float]] = {}
_cache_date: Optional[str] = None


def _compute_rsi(series: pd.Series, period: int = 14) -> float:
    """Compute RSI from a price series."""
    delta = series.diff()
    gain = delta.where(delta > 0, 0.0).rolling(period).mean()
    loss = (-delta.where(delta < 0, 0.0)).rolling(period).mean()
    if loss.iloc[-1] == 0:
        return 100.0
    rs = gain.iloc[-1] / loss.iloc[-1]
    return round(100 - (100 / (1 + rs)), 2)


def _compute_ema(series: pd.Series, span: int) -> float:
    """Compute latest EMA value."""
    return float(series.ewm(span=span, adjust=False).mean().iloc[-1])


def compute_weekly_features(ticker: str) -> Dict[str, float]:
    """
    Compute weekly timeframe indicators.
    Returns 8 features: w_rsi, w_macd, w_macd_signal, w_ema_cross,
                         w_trend, w_bb_position, w_volume_trend, w_momentum
    """
    global _weekly_cache, _cache_date
    from datetime import date

    today = date.today().isoformat()
    if _cache_date == today and ticker in _weekly_cache:
        return _weekly_cache[ticker]

    empty = {
        "w_rsi": 50.0, "w_macd": 0.0, "w_macd_signal": 0.0,
        "w_ema_cross": 0.0, "w_trend": 0.0, "w_bb_position": 50.0,
        "w_volume_trend": 0.0, "w_momentum": 0.0,
    }

    try:
        import yfinance as yf
        data = yf.download(ticker, period="6mo", interval="1wk", progress=False)
        if data.empty or len(data) < 20:
            return empty

        if isinstance(data.columns, pd.MultiIndex):
            data.columns = data.columns.get_level_values(0)

        close = data["Close"].dropna()
        if len(close) < 20:
            return empty

        # Weekly RSI
        w_rsi = _compute_rsi(close, 14)

        # Weekly MACD
        ema12 = close.ewm(span=12, adjust=False).mean()
        ema26 = close.ewm(span=26, adjust=False).mean()
        macd_line = ema12 - ema26
        signal_line = macd_line.ewm(span=9, adjust=False).mean()
        w_macd = round(float(macd_line.iloc[-1]), 4)
        w_macd_signal = 1.0 if w_macd > float(signal_line.iloc[-1]) else -1.0

        # Weekly EMA cross (9 vs 21)
        ema9 = _compute_ema(close, 9)
        ema21 = _compute_ema(close, 21)
        w_ema_cross = round((ema9 - ema21) / ema21 * 100, 4) if ema21 != 0 else 0.0

        # Weekly trend (price vs 20-week SMA)
        sma20 = float(close.rolling(20).mean().iloc[-1])
        w_trend = 1.0 if float(close.iloc[-1]) > sma20 else -1.0

        # Weekly Bollinger position
        sma = close.rolling(20).mean()
        std = close.rolling(20).std()
        upper = sma + 2 * std
        lower = sma - 2 * std
        bb_range = float(upper.iloc[-1]) - float(lower.iloc[-1])
        w_bb_position = round(
            (float(close.iloc[-1]) - float(lower.iloc[-1])) / bb_range * 100, 2
        ) if bb_range > 0 else 50.0

        # Volume trend (current week vs 4-week avg)
        vol = data["Volume"].dropna()
        if len(vol) >= 5:
            vol_avg = float(vol.iloc[-5:-1].mean())
            w_volume_trend = round(float(vol.iloc[-1]) / vol_avg, 4) if vol_avg > 0 else 1.0
        else:
            w_volume_trend = 1.0

        # Momentum (4-week return)
        if len(close) >= 5:
            w_momentum = round((float(close.iloc[-1]) / float(close.iloc[-5]) - 1) * 100, 4)
        else:
            w_momentum = 0.0

        features = {
            "w_rsi": w_rsi, "w_macd": w_macd, "w_macd_signal": w_macd_signal,
            "w_ema_cross": w_ema_cross, "w_trend": w_trend,
            "w_bb_position": w_bb_position, "w_volume_trend": w_volume_trend,
            "w_momentum": w_momentum,
        }

        _weekly_cache[ticker] = features
        _cache_date = today
        return features

    except Exception as e:
        logger.debug("Weekly features failed for %s: %s", ticker, e)
        return empty


def compute_monthly_features(ticker: str) -> Dict[str, float]:
    """
    Compute monthly timeframe indicators.
    Returns 4 features: mo_rsi, mo_trend, mo_momentum, mo_volatility
    """
    global _monthly_cache, _cache_date
    from datetime import date

    today = date.today().isoformat()
    if _cache_date == today and ticker in _monthly_cache:
        return _monthly_cache[ticker]

    empty = {"mo_rsi": 50.0, "mo_trend": 0.0, "mo_momentum": 0.0, "mo_volatility": 0.0}

    try:
        import yfinance as yf
        data = yf.download(ticker, period="2y", interval="1mo", progress=False)
        if data.empty or len(data) < 12:
            return empty

        if isinstance(data.columns, pd.MultiIndex):
            data.columns = data.columns.get_level_values(0)

        close = data["Close"].dropna()
        if len(close) < 12:
            return empty

        # Monthly RSI
        mo_rsi = _compute_rsi(close, 14) if len(close) >= 15 else 50.0

        # Monthly trend (price vs 12-month SMA)
        sma12 = float(close.rolling(12).mean().iloc[-1])
        mo_trend = 1.0 if float(close.iloc[-1]) > sma12 else -1.0

        # Monthly momentum (3-month return)
        if len(close) >= 4:
            mo_momentum = round((float(close.iloc[-1]) / float(close.iloc[-4]) - 1) * 100, 4)
        else:
            mo_momentum = 0.0

        # Monthly volatility (std of monthly returns)
        returns = close.pct_change().dropna()
        mo_volatility = round(float(returns.std()) * 100, 4) if len(returns) > 3 else 0.0

        features = {
            "mo_rsi": mo_rsi, "mo_trend": mo_trend,
            "mo_momentum": mo_momentum, "mo_volatility": mo_volatility,
        }

        _monthly_cache[ticker] = features
        _cache_date = today
        return features

    except Exception as e:
        logger.debug("Monthly features failed for %s: %s", ticker, e)
        return empty


def compute_alignment_score(
    daily_features: Dict[str, float],
    weekly_features: Dict[str, float],
    monthly_features: Dict[str, float],
) -> float:
    """
    Compute timeframe alignment score.
    +1.0 = all timeframes bullish (strong buy signal)
    -1.0 = all timeframes bearish (strong sell signal)
     0.0 = mixed signals
    """
    signals = []

    # Daily: RSI > 50 and EMA cross positive = bullish
    d_rsi = daily_features.get("t_rsi", 50)
    d_ema = daily_features.get("t_ema_signal", 0)
    d_macd = daily_features.get("t_macd_signal", 0)
    daily_bull = (1 if d_rsi > 50 else -1) + (d_ema) + (d_macd)
    signals.append(1.0 if daily_bull > 0 else (-1.0 if daily_bull < 0 else 0.0))

    # Weekly
    w_rsi = weekly_features.get("w_rsi", 50)
    w_trend = weekly_features.get("w_trend", 0)
    w_macd = weekly_features.get("w_macd_signal", 0)
    weekly_bull = (1 if w_rsi > 50 else -1) + w_trend + w_macd
    signals.append(1.0 if weekly_bull > 0 else (-1.0 if weekly_bull < 0 else 0.0))

    # Monthly
    mo_trend = monthly_features.get("mo_trend", 0)
    mo_rsi = monthly_features.get("mo_rsi", 50)
    monthly_bull = (1 if mo_rsi > 50 else -1) + mo_trend
    signals.append(1.0 if monthly_bull > 0 else (-1.0 if monthly_bull < 0 else 0.0))

    return round(sum(signals) / len(signals), 4)


def compute_multi_timeframe_features(
    ticker: str, daily_features: Dict[str, float]
) -> Dict[str, float]:
    """
    Main entry point: compute all multi-timeframe features for a ticker.
    Returns 13 features (8 weekly + 4 monthly + 1 alignment).
    """
    weekly = compute_weekly_features(ticker)
    monthly = compute_monthly_features(ticker)
    alignment = compute_alignment_score(daily_features, weekly, monthly)

    result = {}
    result.update(weekly)
    result.update(monthly)
    result["mtf_alignment"] = alignment
    return result
