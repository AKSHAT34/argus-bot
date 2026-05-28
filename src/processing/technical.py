"""
Technical Indicators — All 10 indicators computed via pandas-ta.
Computed on the last 200 candles per stock per cycle.
Output: 20 features per stock (10 numeric values + 10 categorical signals).
"""
import logging
from typing import Dict, Optional, Tuple

import numpy as np
import pandas as pd

from config.indicators import (
    RSI_PERIOD, RSI_OVERBOUGHT, RSI_OVERSOLD,
    MACD_FAST, MACD_SLOW, MACD_SIGNAL,
    BB_PERIOD, BB_STD_DEV,
    EMA_FAST, EMA_SLOW,
    ATR_PERIOD,
    STOCH_K_PERIOD, STOCH_D_PERIOD,
    SUPERTREND_FACTOR, SUPERTREND_ATR_PERIOD,
    ADX_PERIOD, ADX_TRENDING_THRESHOLD, ADX_RANGING_THRESHOLD,
    CANDLES_FOR_INDICATORS,
)

logger = logging.getLogger("processing.technical")


def compute_all_indicators(df: pd.DataFrame) -> Dict[str, float]:
    """
    Compute all 10 technical indicators on a DataFrame with OHLCV columns.
    Uses pandas-ta when available, falls back to manual calculation.

    Args:
        df: DataFrame with columns: Open, High, Low, Close, Volume
            Must have at least CANDLES_FOR_INDICATORS rows.

    Returns:
        Dict with 20 features (10 values + 10 signals) prefixed with t_
    """
    if df is None or len(df) < 50:
        return _empty_features()

    # Use last N candles
    df = df.tail(CANDLES_FOR_INDICATORS).copy()

    # Flatten MultiIndex columns if needed
    if isinstance(df.columns, pd.MultiIndex):
        df.columns = df.columns.get_level_values(0)

    features = {}

    try:
        import pandas_ta as ta

        # 1. RSI
        rsi_series = ta.rsi(df["Close"], length=RSI_PERIOD)
        rsi_val = _safe_last(rsi_series, 50.0)
        features["t_rsi"] = round(rsi_val, 2)
        features["t_rsi_signal"] = (
            1.0 if rsi_val < RSI_OVERSOLD else
            -1.0 if rsi_val > RSI_OVERBOUGHT else
            0.0
        )

        # 2. MACD
        macd_df = ta.macd(df["Close"], fast=MACD_FAST, slow=MACD_SLOW, signal=MACD_SIGNAL)
        if macd_df is not None and not macd_df.empty:
            macd_val = _safe_last(macd_df.iloc[:, 0], 0.0)
            macd_hist = _safe_last(macd_df.iloc[:, 2], 0.0)
            features["t_macd"] = round(macd_val, 4)
            # Signal: crossover direction + histogram slope
            features["t_macd_signal"] = 1.0 if macd_hist > 0 else -1.0
        else:
            features["t_macd"] = 0.0
            features["t_macd_signal"] = 0.0

        # 3. Bollinger Bands
        bb_df = ta.bbands(df["Close"], length=BB_PERIOD, std=BB_STD_DEV)
        if bb_df is not None and not bb_df.empty:
            bb_lower = _safe_last(bb_df.iloc[:, 0], 0.0)
            bb_mid = _safe_last(bb_df.iloc[:, 1], 0.0)
            bb_upper = _safe_last(bb_df.iloc[:, 2], 0.0)
            close = float(df["Close"].iloc[-1])
            bb_width = bb_upper - bb_lower
            bb_pos = ((close - bb_lower) / bb_width * 100) if bb_width > 0 else 50.0
            features["t_bb_position"] = round(bb_pos, 2)
            features["t_bb_signal"] = (
                1.0 if bb_pos < 20 else   # Near lower band — potential bounce
                -1.0 if bb_pos > 80 else   # Near upper band — potential pullback
                0.0
            )
        else:
            features["t_bb_position"] = 50.0
            features["t_bb_signal"] = 0.0

        # 4. EMA Crossover (9/21)
        ema_f = ta.ema(df["Close"], length=EMA_FAST)
        ema_s = ta.ema(df["Close"], length=EMA_SLOW)
        ema_f_val = _safe_last(ema_f, 0.0)
        ema_s_val = _safe_last(ema_s, 0.0)
        ema_dist = ((ema_f_val - ema_s_val) / ema_s_val * 100) if ema_s_val > 0 else 0.0
        features["t_ema_cross"] = round(ema_dist, 4)
        features["t_ema_signal"] = 1.0 if ema_f_val > ema_s_val else -1.0

        # 5. VWAP
        vwap = ta.vwap(df["High"], df["Low"], df["Close"], df["Volume"])
        vwap_val = _safe_last(vwap, 0.0)
        close = float(df["Close"].iloc[-1])
        vwap_dist = ((close - vwap_val) / vwap_val * 100) if vwap_val > 0 else 0.0
        features["t_vwap_dist"] = round(vwap_dist, 4)
        features["t_vwap_signal"] = 1.0 if close > vwap_val else -1.0

        # 6. ATR
        atr = ta.atr(df["High"], df["Low"], df["Close"], length=ATR_PERIOD)
        atr_val = _safe_last(atr, 0.0)
        atr_pct = (atr_val / close * 100) if close > 0 else 0.0
        features["t_atr"] = round(atr_val, 2)
        features["t_atr_signal"] = round(atr_pct, 2)  # % of price (volatility measure)

        # 7. OBV
        obv = ta.obv(df["Close"], df["Volume"])
        obv_val = _safe_last(obv, 0.0)
        obv_prev = float(obv.iloc[-5]) if len(obv) >= 5 else obv_val
        obv_trend = (obv_val - obv_prev) / abs(obv_prev) if obv_prev != 0 else 0.0
        features["t_obv_trend"] = round(obv_trend, 4)
        features["t_obv_signal"] = 1.0 if obv_trend > 0 else -1.0

        # 8. Stochastic
        stoch = ta.stoch(df["High"], df["Low"], df["Close"],
                         k=STOCH_K_PERIOD, d=STOCH_D_PERIOD)
        if stoch is not None and not stoch.empty:
            stoch_k = _safe_last(stoch.iloc[:, 0], 50.0)
            stoch_d = _safe_last(stoch.iloc[:, 1], 50.0)
            features["t_stoch_k"] = round(stoch_k, 2)
            features["t_stoch_signal"] = 1.0 if stoch_k > stoch_d else -1.0
        else:
            features["t_stoch_k"] = 50.0
            features["t_stoch_signal"] = 0.0

        # 9. Supertrend
        st = ta.supertrend(df["High"], df["Low"], df["Close"],
                           length=SUPERTREND_ATR_PERIOD, multiplier=SUPERTREND_FACTOR)
        if st is not None and not st.empty:
            # pandas-ta supertrend: last column is direction (1=up, -1=down)
            st_dir = _safe_last(st.iloc[:, -1], 0.0)
            st_val = _safe_last(st.iloc[:, 0], float(df["Close"].iloc[-1]))
            features["t_supertrend"] = round(st_val, 2)
            features["t_supertrend_signal"] = 1.0 if st_dir > 0 else -1.0
        else:
            features["t_supertrend"] = float(df["Close"].iloc[-1])
            features["t_supertrend_signal"] = 0.0

        # 10. ADX
        adx = ta.adx(df["High"], df["Low"], df["Close"], length=ADX_PERIOD)
        if adx is not None and not adx.empty:
            adx_val = _safe_last(adx.iloc[:, 0], 20.0)
            features["t_adx"] = round(adx_val, 2)
            features["t_adx_signal"] = (
                1.0 if adx_val > ADX_TRENDING_THRESHOLD else
                -1.0 if adx_val < ADX_RANGING_THRESHOLD else
                0.0
            )
        else:
            features["t_adx"] = 20.0
            features["t_adx_signal"] = 0.0
        
        # Volume ratio
        vol_avg = df["Volume"].rolling(20).mean().iloc[-1]
        vol_current = df["Volume"].iloc[-1]
        features["t_volume_ratio"] = round(float(vol_current / vol_avg) if vol_avg > 0 else 1.0, 2)
        features["t_volume_signal"] = 1.0 if features["t_volume_ratio"] > 1.5 else 0.0

    except ImportError:
        logger.warning("pandas-ta not installed — using manual indicator fallback")
        features = _manual_indicators(df)

    return features


def _safe_last(series, default: float = 0.0) -> float:
    """Safely get the last non-NaN value from a pandas Series."""
    if series is None or series.empty:
        return default
    val = series.iloc[-1]
    if pd.isna(val):
        # Try to find last non-NaN
        non_nan = series.dropna()
        if non_nan.empty:
            return default
        return float(non_nan.iloc[-1])
    return float(val)


def _empty_features() -> Dict[str, float]:
    """Return zero-filled features dict."""
    keys = [
        "t_rsi", "t_rsi_signal",
        "t_macd", "t_macd_signal",
        "t_bb_position", "t_bb_signal",
        "t_ema_cross", "t_ema_signal",
        "t_vwap_dist", "t_vwap_signal",
        "t_atr", "t_atr_signal",
        "t_obv_trend", "t_obv_signal",
        "t_stoch_k", "t_stoch_signal",
        "t_supertrend", "t_supertrend_signal",
        "t_adx", "t_adx_signal",
        "t_volume_ratio", "t_volume_signal",
    ]
    return {k: 0.0 for k in keys}


def _manual_indicators(df: pd.DataFrame) -> Dict[str, float]:
    """Fallback: compute indicators without pandas-ta."""
    features = _empty_features()
    close = df["Close"]
    current = float(close.iloc[-1])

    # RSI
    delta = close.diff()
    gain = delta.where(delta > 0, 0).rolling(RSI_PERIOD).mean()
    loss = (-delta.where(delta < 0, 0)).rolling(RSI_PERIOD).mean()
    rs = gain / loss
    rsi = 100 - (100 / (1 + rs))
    rsi_val = _safe_last(rsi, 50.0)
    features["t_rsi"] = round(rsi_val, 2)
    features["t_rsi_signal"] = 1.0 if rsi_val < RSI_OVERSOLD else (-1.0 if rsi_val > RSI_OVERBOUGHT else 0.0)

    # MACD
    ema12 = close.ewm(span=MACD_FAST).mean()
    ema26 = close.ewm(span=MACD_SLOW).mean()
    macd_line = ema12 - ema26
    signal_line = macd_line.ewm(span=MACD_SIGNAL).mean()
    hist = macd_line - signal_line
    features["t_macd"] = round(_safe_last(macd_line), 4)
    features["t_macd_signal"] = 1.0 if _safe_last(hist) > 0 else -1.0

    # Bollinger Bands
    sma = close.rolling(BB_PERIOD).mean()
    std = close.rolling(BB_PERIOD).std()
    bb_upper = _safe_last(sma + BB_STD_DEV * std, current)
    bb_lower = _safe_last(sma - BB_STD_DEV * std, current)
    bb_width = bb_upper - bb_lower
    bb_pos = ((current - bb_lower) / bb_width * 100) if bb_width > 0 else 50.0
    features["t_bb_position"] = round(bb_pos, 2)
    features["t_bb_signal"] = 1.0 if bb_pos < 20 else (-1.0 if bb_pos > 80 else 0.0)

    # EMA Crossover
    ema_f = _safe_last(close.ewm(span=EMA_FAST).mean())
    ema_s = _safe_last(close.ewm(span=EMA_SLOW).mean())
    features["t_ema_cross"] = round(((ema_f - ema_s) / ema_s * 100) if ema_s > 0 else 0, 4)
    features["t_ema_signal"] = 1.0 if ema_f > ema_s else -1.0

    # ATR
    tr = pd.concat([
        df["High"] - df["Low"],
        (df["High"] - close.shift()).abs(),
        (df["Low"] - close.shift()).abs()
    ], axis=1).max(axis=1)
    atr_val = _safe_last(tr.rolling(ATR_PERIOD).mean())
    features["t_atr"] = round(atr_val, 2)
    features["t_atr_signal"] = round((atr_val / current * 100) if current > 0 else 0, 2)
    
    # Volume ratio
    vol_avg = df["Volume"].rolling(20).mean().iloc[-1]
    vol_current = df["Volume"].iloc[-1]
    features["t_volume_ratio"] = round(float(vol_current / vol_avg) if vol_avg > 0 else 1.0, 2)
    features["t_volume_signal"] = 1.0 if features["t_volume_ratio"] > 1.5 else 0.0

    return features
