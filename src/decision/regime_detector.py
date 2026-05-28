"""
Regime Detector — Determines current market state.
Uses India VIX, Nifty 50 trend (EMA), and FII flow.
Output: BULL_TREND, BEAR_TREND, SIDEWAYS_VOLATILE, SIDEWAYS_CALM
"""
import logging
import sqlite3
from typing import Optional

import pandas as pd
import yfinance as yf

from config.settings import DB_PATH, VIX_LOW_FEAR, VIX_HIGH_FEAR
from config.indicators import EMA_TREND_SHORT, EMA_TREND_LONG

logger = logging.getLogger("decision.regime_detector")


class RegimeDetector:
    """Classifies the current Indian market regime."""

    def __init__(self):
        self.current_regime = "BULL_TREND"
        self.regime_data = {}

    def detect(self) -> str:
        """
        Analyze market data and return the current regime.

        Returns one of:
            BULL_TREND, BEAR_TREND, SIDEWAYS_VOLATILE, SIDEWAYS_CALM
        """
        vix_state = self._get_vix_state()
        nifty_trend = self._get_nifty_trend()
        fii_flow = self._get_fii_flow()

        # ── Decision Matrix ────────────────────────────────────────
        if nifty_trend == "UP":
            if vix_state == "LOW":
                regime = "BULL_TREND"
            elif vix_state == "HIGH":
                regime = "SIDEWAYS_VOLATILE"
            else:
                regime = "BULL_TREND"
        elif nifty_trend == "DOWN":
            if vix_state == "HIGH":
                regime = "BEAR_TREND"
            else:
                regime = "BEAR_TREND"
        else:  # SIDEWAYS
            if vix_state == "HIGH":
                regime = "SIDEWAYS_VOLATILE"
            else:
                regime = "SIDEWAYS_CALM"

        # FII selling overrides to more cautious regime
        if fii_flow == "SELLING" and regime == "BULL_TREND":
            regime = "SIDEWAYS_VOLATILE"

        self.current_regime = regime
        self.regime_data = {
            "regime": regime,
            "vix_state": vix_state,
            "nifty_trend": nifty_trend,
            "fii_flow": fii_flow,
        }

        logger.info("Regime detected: %s (VIX=%s, Trend=%s, FII=%s)",
                     regime, vix_state, nifty_trend, fii_flow)

        return regime

    def _get_vix_state(self) -> str:
        """Classify VIX level: LOW, NORMAL, HIGH."""
        try:
            vix_data = yf.download("^INDIAVIX", period="5d", progress=False)
            if vix_data.empty:
                return "NORMAL"

            if isinstance(vix_data.columns, pd.MultiIndex):
                vix_data.columns = vix_data.columns.get_level_values(0)

            vix = float(vix_data["Close"].iloc[-1])

            if vix < VIX_LOW_FEAR:
                return "LOW"
            elif vix > VIX_HIGH_FEAR:
                return "HIGH"
            return "NORMAL"

        except Exception as e:
            logger.debug("VIX fetch failed: %s", e)
            return "NORMAL"

    def _get_nifty_trend(self) -> str:
        """Determine Nifty 50 trend using EMA crossover + short-term momentum."""
        try:
            nifty = yf.download("^NSEI", period="6mo", progress=False)
            if nifty.empty or len(nifty) < EMA_TREND_LONG:
                return "SIDEWAYS"

            if isinstance(nifty.columns, pd.MultiIndex):
                nifty.columns = nifty.columns.get_level_values(0)

            close = nifty["Close"]
            current = float(close.iloc[-1])
            ema_short = float(close.ewm(span=EMA_TREND_SHORT).mean().iloc[-1])
            ema_long = float(close.ewm(span=EMA_TREND_LONG).mean().iloc[-1])

            # Primary: EMA crossover
            if ema_short > ema_long * 1.01:
                return "UP"
            elif ema_short < ema_long * 0.99:
                # EMA says DOWN — but check short-term momentum override
                # If price is above both EMAs and 5d > 20d, it's a rally
                sma_5 = float(close.tail(5).mean())
                sma_20 = float(close.tail(20).mean())
                if current > ema_short and current > ema_long and sma_5 > sma_20:
                    logger.info("Regime override: EMA says DOWN but short-term momentum is UP "
                                "(price %.0f > EMA20 %.0f > EMA50 %.0f, 5d SMA > 20d SMA)",
                                current, ema_short, ema_long)
                    return "UP"
                return "DOWN"
            return "SIDEWAYS"

        except Exception as e:
            logger.debug("Nifty trend fetch failed: %s", e)
            return "SIDEWAYS"

    def _get_fii_flow(self) -> str:
        """Determine FII flow direction from macro DB."""
        try:
            conn = sqlite3.connect(DB_PATH)
            rows = conn.execute(
                "SELECT fii_net FROM macro ORDER BY date DESC LIMIT 5"
            ).fetchall()
            conn.close()

            if not rows:
                return "NEUTRAL"

            recent_fii = [r[0] for r in rows if r[0] is not None]
            if not recent_fii:
                return "NEUTRAL"

            avg_fii = sum(recent_fii) / len(recent_fii)

            if avg_fii > 500:
                return "BUYING"
            elif avg_fii < -500:
                return "SELLING"
            return "NEUTRAL"

        except Exception as e:
            logger.debug("FII flow fetch failed: %s", e)
            return "NEUTRAL"

    def get_aggressiveness(self) -> dict:
        """
        Get trading aggressiveness parameters based on current regime.
        """
        regime = self.current_regime

        if regime == "BULL_TREND":
            return {
                "confidence_threshold": 0.60,
                "position_size_multiplier": 1.0,
                "stop_width": "normal",
                "preferred_strategy": "trend_following",
            }
        elif regime == "BEAR_TREND":
            return {
                "confidence_threshold": 0.75,
                "position_size_multiplier": 0.5,
                "stop_width": "tight",
                "preferred_strategy": "cash_or_short",
            }
        elif regime == "SIDEWAYS_VOLATILE":
            return {
                "confidence_threshold": 0.70,
                "position_size_multiplier": 0.5,
                "stop_width": "wide",
                "preferred_strategy": "reduced_exposure",
            }
        else:  # SIDEWAYS_CALM
            return {
                "confidence_threshold": 0.60,
                "position_size_multiplier": 0.8,
                "stop_width": "tight",
                "preferred_strategy": "mean_reversion",
            }


# Singleton
regime_detector = RegimeDetector()
