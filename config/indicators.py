"""
Technical indicator parameters for the Nifty 100 AI Trading Bot.
All indicator configs in one place for easy tuning.
"""

# ── RSI ────────────────────────────────────────────────────────────────
RSI_PERIOD = 14
RSI_OVERBOUGHT = 70
RSI_OVERSOLD = 30

# ── MACD ───────────────────────────────────────────────────────────────
MACD_FAST = 12
MACD_SLOW = 26
MACD_SIGNAL = 9

# ── Bollinger Bands ────────────────────────────────────────────────────
BB_PERIOD = 20
BB_STD_DEV = 2

# ── EMA Crossover ──────────────────────────────────────────────────────
EMA_FAST = 9
EMA_SLOW = 21
# For regime detection
EMA_TREND_SHORT = 20
EMA_TREND_LONG = 50

# ── VWAP ───────────────────────────────────────────────────────────────
# Daily reset — computed from intraday candles

# ── ATR ────────────────────────────────────────────────────────────────
ATR_PERIOD = 14
ATR_STOP_MULTIPLIER = 2.0       # Initial stop = 2× ATR
ATR_TRAIL_MULTIPLIER = 1.5      # Trailing stop = 1.5× ATR behind price

# ── OBV ────────────────────────────────────────────────────────────────
# Rolling — no special params, computed cumulatively

# ── Stochastic Oscillator ──────────────────────────────────────────────
STOCH_K_PERIOD = 14
STOCH_D_PERIOD = 3

# ── Supertrend ─────────────────────────────────────────────────────────
SUPERTREND_FACTOR = 3
SUPERTREND_ATR_PERIOD = 10

# ── ADX ────────────────────────────────────────────────────────────────
ADX_PERIOD = 14
ADX_TRENDING_THRESHOLD = 25     # >25 = trending
ADX_RANGING_THRESHOLD = 20      # <20 = ranging

# ── Candle History ─────────────────────────────────────────────────────
CANDLES_FOR_INDICATORS = 200    # Compute on last 200 candles per stock
CANDLES_FOR_LSTM = 50           # LSTM input sequence length
LSTM_FEATURES = 15              # Features per candle for LSTM

# ── Feature Counts ─────────────────────────────────────────────────────
TECHNICAL_FEATURES = 22         # 11 indicators × (value + signal) — includes volume_ratio/signal
SENTIMENT_FEATURES = 1          # Single sentiment_score
FUNDAMENTAL_FEATURES = 12       # Normalised fundamental ratios
MACRO_FEATURES = 5              # VIX, FII, regime, global, USDINR
DERIVED_FEATURES = 3            # 52w proximity, volume ratio, sector perf
TOTAL_FEATURES = (
    TECHNICAL_FEATURES + SENTIMENT_FEATURES + FUNDAMENTAL_FEATURES +
    MACRO_FEATURES + DERIVED_FEATURES
)  # = 43
