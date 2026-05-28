"""
Central settings for the Nifty 100 AI Trading Bot.
All env vars, API keys, thresholds, and paths.
"""
import os
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()

# ── Paths ──────────────────────────────────────────────────────────────
PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_ROOT / "data"
RAW_DIR = DATA_DIR / "raw"
PROCESSED_DIR = DATA_DIR / "processed"
MODELS_DIR = DATA_DIR / "models"
LOGS_DIR = PROJECT_ROOT / "logs"
DB_PATH = DATA_DIR / "nifty_bot.db"

# Ensure dirs exist
for d in [RAW_DIR, PROCESSED_DIR, MODELS_DIR, LOGS_DIR]:
    d.mkdir(parents=True, exist_ok=True)

# ── API Keys ───────────────────────────────────────────────────────────
ZERODHA_API_KEY = os.getenv("ZERODHA_API_KEY", "")
ZERODHA_API_SECRET = os.getenv("ZERODHA_API_SECRET", "")
ZERODHA_ACCESS_TOKEN = os.getenv("ZERODHA_ACCESS_TOKEN", "")
INDSTOCKS_ACCESS_TOKEN = os.getenv("INDSTOCKS_ACCESS_TOKEN", "")
TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "")
TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID", "")
REDDIT_CLIENT_ID = os.getenv("REDDIT_CLIENT_ID", "")
REDDIT_CLIENT_SECRET = os.getenv("REDDIT_CLIENT_SECRET", "")

# ── Ollama Local LLM Settings ──────────────────────────────────────────
OLLAMA_API_URL = os.getenv("OLLAMA_API_URL", "http://localhost:11434/api/generate")
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "llama3.2:3b")
ENABLE_OLLAMA_SENTIMENT = os.getenv("ENABLE_OLLAMA_SENTIMENT", "true").lower() == "true"

# ── Trading Parameters ─────────────────────────────────────────────────
INITIAL_CAPITAL = 50_000.0          # ₹50,000 paper account
MAX_POSITION_PCT = 0.50             # 50% of portfolio per position — concentrated bets on high conviction
MAX_OPEN_RISK_PCT = 0.15            # 15% total open risk
MAX_SECTOR_PCT = 0.30               # 30% max per sector
MAX_CORRELATED_POSITIONS = 3        # Max correlated stocks
HARD_STOP_LOSS_PCT = 0.04           # 4% hard floor per trade
DAILY_LOSS_HALT_PCT = 0.03          # 3% daily loss → halt entries
WEEKLY_DRAWDOWN_CIRCUIT_PCT = 0.08  # 8% weekly → observation mode
SWING_MAX_HOLD_DAYS = 10            # 2-week max hold for swing
TIME_STOP_DAYS = 3                  # Dead money rule: close after 3 days of no move
MAX_HOLD_DAYS = 7                   # Hard max: close any position after 7 trading days

# ── Trailing Profit Lock ─────────────────────────────────────────────
# As price moves up, stop loss ratchets into profit territory
# Tiers: when profit reaches X%, lock stop at Y% profit
PROFIT_LOCK_TIERS = [
    (0.02, 0.005),   # At +2% profit → lock stop at +0.5% (breakeven+)
    (0.03, 0.015),   # At +3% profit → lock stop at +1.5%
    (0.05, 0.03),    # At +5% profit → lock stop at +3%
    (0.08, 0.055),   # At +8% profit → lock stop at +5.5%
    (0.10, 0.075),   # At +10% profit → lock stop at +7.5%
]
# Target extension: when price reaches 80% of target, extend target by 20%
TARGET_EXTENSION_THRESHOLD = 0.80
TARGET_EXTENSION_FACTOR = 1.20
SLIPPAGE_PCT = 0.0005               # 0.05% slippage simulation
BROKERAGE_PER_ORDER = 20.0          # ₹20 flat per order (Zerodha model)
ROUND_TRIP_CHARGES_PCT = 0.001      # ~0.1% STT + exchange charges

# ── ML Thresholds ──────────────────────────────────────────────────────
CONFIDENCE_THRESHOLD_BULL = 0.50    # Raised from 0.40 — take fewer but better trades
CONFIDENCE_THRESHOLD_BEAR = 0.55    # Lowered from 0.75 to bootstrap ML training
SHORT_TERM_TARGET_PCT = 0.02        # +2% in next 5 candles
SWING_TARGET_PCT = 0.05             # 5-10% in 5-10 days
ENSEMBLE_WEIGHTS_DEFAULT = {
    "xgboost": 0.25,
    "lstm": 0.20,
    "sentiment": 0.20,
    "fundamental": 0.10,
    "mirofish": 0.10,
    "rl": 0.15,
}

# ── Cognitive Layer ──────────────────────────────────────────────
ENABLE_COGNITIVE_LAYER = True
COGNITIVE_TOP_K = 5
COGNITIVE_CACHE_SIZE = 100
COGNITIVE_SIMILARITY_THRESHOLD = 0.7
COGNITIVE_MAX_TOKENS = 500
COGNITIVE_TEMPERATURE = 0.3
ENABLE_LLM_REASONING = False  # Rule-based is free; LLM eval in trade_selector handles reasoning
COGNITIVE_TIMEOUT_MS = 500

# ── Take Profit Tiers ─────────────────────────────────────────────────
T1_REWARD_MULTIPLE = 1.5            # Close 50% at 1.5× risk
T2_REWARD_MULTIPLE = 2.5            # Close remaining at 2.5× risk
MOMENTUM_EXTENSION_CONFIDENCE = 0.7 # Hold last 25% if ML still high

# ── Market Hours (IST) ────────────────────────────────────────────────
MARKET_OPEN_HOUR = 9
MARKET_OPEN_MINUTE = 15
MARKET_CLOSE_HOUR = 15
MARKET_CLOSE_MINUTE = 30

# ── Scheduler Intervals ───────────────────────────────────────────────
INTRADAY_INTERVAL_MINUTES = 5       # During market hours
AFTER_HOURS_INTERVAL_MINUTES = 30   # News & fundamentals
RISK_CHECK_INTERVAL_SECONDS = 60    # Risk loop every 60s
WEEKLY_RETRAIN_DAY = "sun"
WEEKLY_RETRAIN_HOUR = 23            # 11 PM Sunday

# ── Regime Thresholds ──────────────────────────────────────────────────
VIX_LOW_FEAR = 14
VIX_HIGH_FEAR = 20

# ── Logging ────────────────────────────────────────────────────────────
TRADES_LOG = LOGS_DIR / "trades.log"
ERRORS_LOG = LOGS_DIR / "errors.log"
PERFORMANCE_LOG = LOGS_DIR / "performance.log"
COGNITION_LOG = LOGS_DIR / "cognition.log"
