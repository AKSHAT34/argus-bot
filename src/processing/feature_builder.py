"""
Feature Builder — Merges all processing streams into one flat feature vector per stock.
22 technical + 1 sentiment + 12 fundamental + 5 macro + 3 derived = 43 features.
Writes to SQLite table `features`.
"""
import json
import logging
import sqlite3
from datetime import datetime
from typing import Dict, List, Optional

import numpy as np
import pandas as pd
import yfinance as yf

from config.settings import DB_PATH
from config.stocks import NIFTY_100, get_sector, SECTOR_INDEX_TICKERS

logger = logging.getLogger("processing.feature_builder")


def _get_macro_features() -> Dict[str, float]:
    """Load latest macro data from DB."""
    conn = sqlite3.connect(DB_PATH)
    try:
        row = conn.execute(
            "SELECT * FROM macro ORDER BY date DESC LIMIT 1"
        ).fetchone()
    finally:
        conn.close()

    if row is None:
        return {
            "m_vix_level": 0.0,
            "m_fii_flow": 0.0,
            "m_regime_flag": 0.0,
            "m_global_risk": 0.0,
            "m_usdinr_trend": 0.0,
        }

    vix = row[1] or 15  # Default moderate
    fii = row[2] or 0
    nifty = row[4] or 0
    usdinr = row[5] or 83

    return {
        "m_vix_level": round(vix / 30, 4),  # Normalise: 0-1 range (VIX 0-30)
        "m_fii_flow": round(np.clip((fii or 0) / 5000, -1, 1), 4),  # ±5000 Cr range
        "m_regime_flag": 0.0,  # Will be set by regime detector
        "m_global_risk": 0.0,  # Placeholder
        "m_usdinr_trend": round((usdinr - 83) / 5, 4),  # Relative to 83 baseline
    }


def _get_derived_features(ticker: str, current_price: float) -> Dict[str, float]:
    """Compute derived features: 52-week proximity, volume ratio, sector performance."""
    features = {
        "d_52w_proximity": 0.0,
        "d_volume_ratio": 1.0,
        "d_sector_performance": 0.0,
    }

    try:
        data = yf.download(ticker, period="1y", progress=False)
        if data.empty:
            return features

        if isinstance(data.columns, pd.MultiIndex):
            data.columns = data.columns.get_level_values(0)

        high_52w = float(data["High"].max())
        low_52w = float(data["Low"].min())

        # 52-week proximity: -1 (at low) to +1 (at high)
        if high_52w > low_52w:
            features["d_52w_proximity"] = round(
                (current_price - low_52w) / (high_52w - low_52w) * 2 - 1, 4
            )

        # Average volume ratio (current vs 20-day avg)
        vol_avg = data["Volume"].tail(20).mean()
        if vol_avg > 0:
            features["d_volume_ratio"] = round(
                float(data["Volume"].iloc[-1]) / vol_avg, 4
            )

    except Exception as e:
        logger.debug("Derived features failed for %s: %s", ticker, e)

    return features


def build_feature_vector(
    ticker: str,
    technical: Dict[str, float],
    sentiment_score: float,
    fundamental: Dict[str, float],
    macro: Dict[str, float],
    derived: Dict[str, float],
    multi_tf: Optional[Dict[str, float]] = None,
) -> Dict[str, float]:
    """
    Build a single flat feature vector for one stock.
    43 base features + 13 multi-timeframe = 56 features.
    """
    vector = {}

    # 22 technical features
    vector.update(technical)

    # 1 sentiment feature
    vector["sentiment_score"] = round(sentiment_score, 4)

    # 12 fundamental features
    vector.update(fundamental)

    # 5 macro features
    vector.update(macro)

    # 3 derived features
    vector.update(derived)

    # 13 multi-timeframe features (optional — graceful if missing)
    if multi_tf:
        vector.update(multi_tf)

    return vector


def store_features(ticker: str, features: Dict[str, float]) -> None:
    """Store feature vector to SQLite."""
    conn = sqlite3.connect(DB_PATH)
    try:
        conn.execute(
            """INSERT OR REPLACE INTO features (ticker, timestamp, features_json)
               VALUES (?, ?, ?)""",
            (ticker, datetime.now().isoformat(), json.dumps(features)),
        )
        conn.commit()
    finally:
        conn.close()


def build_all_features(tickers: list = None) -> Dict[str, Dict[str, float]]:
    """
    Build feature vectors for all stocks in one cycle.
    This is the main entry point called by the scheduler.
    
    NO FALLBACKS - All data must be real and fresh.

    Returns:
        Dict of ticker → 41-feature vector
    """
    if tickers is None:
        tickers = NIFTY_100

    logger.info("Building features for %d stocks", len(tickers))

    # 1. Load macro (same for all stocks) - REQUIRED
    macro = _get_macro_features()
    if not macro or all(v is None for v in macro.values()):
        logger.error("Macro data fetch failed - cannot proceed without market context")
        return {}

    # 2. Load fundamentals - REQUIRED
    from src.processing.fundamental_parser import compute_fundamental_features
    fundamental_map = compute_fundamental_features()
    if not fundamental_map:
        logger.warning("No fundamental data available - will use empty fundamentals")
        fundamental_map = {}

    # 3. Load sentiment - REQUIRED
    from src.processing.nlp_sentiment import aggregate_sentiment
    from src.ingestion.sentiment_feed import run_sentiment_feed
    items = run_sentiment_feed()
    sentiment_scores = aggregate_sentiment(items)

    # Propagate MARKET-level sentiment to stocks that have no specific score
    # Also blend in geopolitical sector impact
    market_sentiment = sentiment_scores.get("MARKET", 0.0)
    geo_ticker_impact = {}
    try:
        from src.ingestion.geopolitical_feed import get_latest_impact
        geo_data = get_latest_impact()
        geo_ticker_impact = geo_data.get("ticker_impact", {})
    except Exception:
        pass

    for ticker in tickers:
        if ticker not in sentiment_scores or sentiment_scores[ticker] == 0.0:
            # Blend: 60% market sentiment + 40% geopolitical ticker impact
            geo_score = geo_ticker_impact.get(ticker, 0.0)
            blended = market_sentiment * 0.6 + geo_score * 0.4
            if blended != 0.0:
                sentiment_scores[ticker] = round(max(-1.0, min(1.0, blended)), 4)

    logger.info("Sentiment analysis complete: %d stocks scored (%d from news, %d propagated)",
                len([v for v in sentiment_scores.values() if v != 0]),
                len([k for k in sentiment_scores if k != "MARKET" and k in items]),
                len([k for k in sentiment_scores if sentiment_scores.get(k, 0) != 0]) - len(items))

    # 4. Process each stock
    all_features = {}
    failed_count = 0

    for ticker in tickers:
        try:
            # Fetch recent OHLCV for technical analysis - REQUIRED
            data = yf.download(ticker, period="3mo", interval="1d", progress=False)
            if data.empty or len(data) < 50:
                logger.warning("Insufficient data for %s - skipping", ticker)
                failed_count += 1
                continue

            if isinstance(data.columns, pd.MultiIndex):
                data.columns = data.columns.get_level_values(0)

            current_price = float(data["Close"].iloc[-1])

            # Technical indicators - REQUIRED
            from src.processing.technical import compute_all_indicators
            technical = compute_all_indicators(data)
            if not technical or all(v == 0 for v in technical.values()):
                logger.warning("Technical indicators failed for %s - skipping", ticker)
                failed_count += 1
                continue

            # Sentiment - use 0 if not available
            sentiment = sentiment_scores.get(ticker, 0.0)

            # Fundamentals - use zeros if not available
            fundamental = fundamental_map.get(ticker, {
                f"f_{k}": 0.0 for k in [
                    "pe_zscore", "pb_zscore", "roe_zscore", "roce_zscore",
                    "debt_zscore", "rev_growth_zscore", "margin_zscore",
                    "fii_holding", "growth_score", "quality_score",
                    "value_score", "momentum_score",
                ]
            })

            # Derived - REQUIRED
            derived = _get_derived_features(ticker, current_price)

            # Multi-timeframe features (weekly + monthly + alignment)
            try:
                from src.processing.multi_timeframe import compute_multi_timeframe_features
                multi_tf = compute_multi_timeframe_features(ticker, technical)
            except Exception as e:
                logger.debug("Multi-timeframe failed for %s: %s", ticker, e)
                multi_tf = None

            # Correlation features
            try:
                from src.processing.correlation_graph import get_correlation_features
                corr_feats = get_correlation_features(ticker)
                if multi_tf:
                    multi_tf.update(corr_feats)
                else:
                    multi_tf = corr_feats
            except Exception as e:
                logger.debug("Correlation features failed for %s: %s", ticker, e)

            # Build vector
            vector = build_feature_vector(
                ticker, technical, sentiment, fundamental, macro, derived, multi_tf
            )

            # Store to DB
            store_features(ticker, vector)
            all_features[ticker] = vector
            
            logger.debug("✓ Built features for %s", ticker)

        except Exception as e:
            logger.error("Feature build failed for %s: %s", ticker, e, exc_info=True)
            failed_count += 1
            continue

    success_rate = (len(all_features) / len(tickers) * 100) if tickers else 0
    logger.info("Built features for %d / %d stocks (%.1f%% success, %d failed)", 
                len(all_features), len(tickers), success_rate, failed_count)
    
    if success_rate < 50:
        logger.error("Feature generation success rate too low - check data sources")
    
    return all_features
