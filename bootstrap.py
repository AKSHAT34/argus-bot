#!/usr/bin/env python3
"""
Argus Bootstrap Script
Cleans up corrupted data, initializes DB, and prepares system for first run.
Run this ONCE before starting main.py for the first time.
"""
import json
import logging
import sqlite3
from datetime import datetime
from pathlib import Path

# Setup logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-8s | %(message)s"
)
logger = logging.getLogger("bootstrap")

PROJECT_ROOT = Path(__file__).parent
DATA_DIR = PROJECT_ROOT / "data"
DB_PATH = DATA_DIR / "nifty_bot.db"
ML_TRAINING_DIR = DATA_DIR / "ml_training"


def clean_ml_training_data():
    """Clean up corrupted ML training data."""
    logger.info("Cleaning ML training data...")
    
    # Reset predictions.json
    predictions_file = ML_TRAINING_DIR / "predictions.json"
    if predictions_file.exists():
        logger.info("Backing up old predictions.json")
        backup = ML_TRAINING_DIR / f"predictions_backup_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
        predictions_file.rename(backup)
    
    # Create fresh predictions file
    predictions_file.write_text("[]")
    logger.info("Created fresh predictions.json")
    
    # Reset accuracy.json with correct structure
    accuracy_file = ML_TRAINING_DIR / "accuracy.json"
    fresh_accuracy = {
        "total_predictions": 0,
        "validated": 0,
        "wins": 0,
        "losses": 0,
        "pending": 0,
        "win_rate": 0.0,
        "daily_history": [],
        "hourly_snapshots": []
    }
    accuracy_file.write_text(json.dumps(fresh_accuracy, indent=2))
    logger.info("Reset accuracy.json")
    
    # Keep weights.json as is (it has learned values)
    logger.info("ML training data cleaned")


def init_database():
    """Initialize or verify database schema."""
    logger.info("Initializing database at %s", DB_PATH)
    
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    
    # OHLCV table
    c.execute("""
        CREATE TABLE IF NOT EXISTS ohlcv (
            ticker TEXT NOT NULL,
            timestamp TEXT NOT NULL,
            open REAL, high REAL, low REAL, close REAL, volume REAL,
            PRIMARY KEY (ticker, timestamp)
        )
    """)
    
    # Fundamentals table
    c.execute("""
        CREATE TABLE IF NOT EXISTS fundamentals (
            ticker TEXT NOT NULL,
            report_date TEXT NOT NULL,
            pe REAL, pb REAL, roe REAL, roce REAL, debt_eq REAL,
            rev_growth_qoq REAL, rev_growth_yoy REAL,
            pat_margin REAL, ebitda_margin REAL, ev_ebitda REAL,
            current_ratio REAL, promoter_holding REAL,
            fii_holding REAL, pledge_pct REAL,
            earnings_surprise REAL,
            PRIMARY KEY (ticker, report_date)
        )
    """)
    
    # Features table
    c.execute("""
        CREATE TABLE IF NOT EXISTS features (
            ticker TEXT NOT NULL,
            timestamp TEXT NOT NULL,
            features_json TEXT,
            PRIMARY KEY (ticker, timestamp)
        )
    """)
    
    # Pattern memory table
    c.execute("""
        CREATE TABLE IF NOT EXISTS pattern_memory (
            trade_id TEXT PRIMARY KEY,
            ticker TEXT NOT NULL,
            entry_ts TEXT,
            exit_ts TEXT,
            features_json TEXT,
            outcome_pct REAL,
            strategy_tag TEXT,
            regime TEXT
        )
    """)
    
    # Macro table
    c.execute("""
        CREATE TABLE IF NOT EXISTS macro (
            date TEXT PRIMARY KEY,
            vix REAL, fii_net REAL, dii_net REAL,
            nifty_close REAL, usdinr REAL, crude_usd REAL
        )
    """)
    
    conn.commit()
    
    # Check table counts
    tables = ["ohlcv", "fundamentals", "features", "pattern_memory", "macro"]
    for table in tables:
        count = c.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
        logger.info("  %s: %d rows", table, count)
    
    conn.close()
    logger.info("Database initialized")


def create_directories():
    """Ensure all required directories exist."""
    logger.info("Creating directory structure...")
    
    dirs = [
        DATA_DIR / "raw",
        DATA_DIR / "processed",
        DATA_DIR / "models",
        DATA_DIR / "ml_models",
        DATA_DIR / "ml_training",
        DATA_DIR / "logs",
        DATA_DIR / "learning",
        PROJECT_ROOT / "logs",
        PROJECT_ROOT / "reports",
    ]
    
    for d in dirs:
        d.mkdir(parents=True, exist_ok=True)
        logger.info("  ✓ %s", d.relative_to(PROJECT_ROOT))
    
    logger.info("Directories created")


def verify_config():
    """Verify configuration files exist."""
    logger.info("Verifying configuration...")
    
    config_files = [
        PROJECT_ROOT / "config" / "settings.py",
        PROJECT_ROOT / "config" / "stocks.py",
        PROJECT_ROOT / "config" / "indicators.py",
    ]
    
    for cf in config_files:
        if cf.exists():
            logger.info("  ✓ %s", cf.name)
        else:
            logger.error("  ✗ %s MISSING", cf.name)
            return False
    
    logger.info("Configuration verified")
    return True


def check_dependencies():
    """Check if required Python packages are installed."""
    logger.info("Checking dependencies...")
    
    required = [
        "pandas",
        "numpy",
        "yfinance",
        "aiohttp",
        "feedparser",
        "xgboost",
        "scikit-learn",
        "APScheduler",
        "python-dotenv",
        "streamlit",
        "plotly",
        "requests",
        "beautifulsoup4",
    ]
    
    missing = []
    for pkg in required:
        try:
            __import__(pkg.replace("-", "_"))
            logger.info("  ✓ %s", pkg)
        except ImportError:
            logger.warning("  ✗ %s MISSING", pkg)
            missing.append(pkg)
    
    if missing:
        logger.warning("Missing packages: %s", ", ".join(missing))
        logger.warning("Install with: pip install %s", " ".join(missing))
        return False
    
    logger.info("All dependencies installed")
    return True


def bootstrap_ml_models():
    """
    Bootstrap ML models by downloading historical data, computing features,
    labeling, and training XGBoost (and LSTM if torch is available).
    Uses top 20 Nifty tickers for speed.
    """
    import numpy as np
    import pandas as pd

    try:
        import yfinance as yf
    except ImportError:
        logger.warning("yfinance not installed — skipping ML bootstrap")
        return

    from src.processing.technical import _manual_indicators
    from src.ml.models.xgboost_model import XGBoostScorer

    MODELS_DIR = DATA_DIR / "models"
    MODELS_DIR.mkdir(parents=True, exist_ok=True)

    # Top 20 Nifty tickers (by market cap) — enough for bootstrap
    TOP_20 = [
        "RELIANCE.NS", "TCS.NS", "HDFCBANK.NS", "INFY.NS", "ICICIBANK.NS",
        "HINDUNILVR.NS", "SBIN.NS", "BHARTIARTL.NS", "ITC.NS", "KOTAKBANK.NS",
        "LT.NS", "AXISBANK.NS", "ASIANPAINT.NS", "MARUTI.NS", "TITAN.NS",
        "SUNPHARMA.NS", "BAJFINANCE.NS", "HCLTECH.NS", "NTPC.NS", "POWERGRID.NS",
    ]

    logger.info("Bootstrapping ML models with %d tickers...", len(TOP_20))

    all_features = []
    all_labels = []
    feature_names = None

    for ticker in TOP_20:
        try:
            df = yf.download(ticker, period="3mo", interval="1d", progress=False)
            if df is None or len(df) < 60:
                logger.warning("  %s: insufficient data (%d rows), skipping",
                               ticker, len(df) if df is not None else 0)
                continue

            # Flatten MultiIndex columns if present
            if isinstance(df.columns, pd.MultiIndex):
                df.columns = df.columns.get_level_values(0)

            # Compute technical indicators using manual fallback
            for i in range(50, len(df) - 5):
                window = df.iloc[:i + 1].copy()
                features = _manual_indicators(window)

                if feature_names is None:
                    feature_names = sorted(features.keys())

                # Label: 1 if price rose 2%+ in next 5 trading days
                current_close = float(df["Close"].iloc[i])
                future_close = float(df["Close"].iloc[min(i + 5, len(df) - 1)])
                pct_change = (future_close - current_close) / current_close
                label = 1 if pct_change >= 0.02 else 0

                row = [features.get(k, 0.0) for k in feature_names]
                all_features.append(row)
                all_labels.append(label)

            logger.info("  %s: processed %d days", ticker, len(df) - 55)

        except Exception as e:
            logger.warning("  %s: failed — %s", ticker, e)
            continue

    if len(all_features) < 50:
        logger.warning("Only %d samples collected — not enough to train. Skipping.",
                       len(all_features))
        return

    X = np.array(all_features, dtype=np.float32)
    y = np.array(all_labels, dtype=np.float32)

    # Replace NaN/inf with 0
    X = np.nan_to_num(X, nan=0.0, posinf=0.0, neginf=0.0)

    logger.info("Training data: %d samples, %d features, %.1f%% positive",
                len(X), X.shape[1], y.mean() * 100)

    # Train XGBoost
    try:
        scorer = XGBoostScorer()
        result = scorer.train(X, y, feature_names=feature_names)
        logger.info("XGBoost bootstrap: %s", result)
    except Exception as e:
        logger.error("XGBoost training failed: %s", e)

    # Train LSTM only if torch is available
    try:
        from src.ml.models.lstm_model import TORCH_AVAILABLE, LSTMSwingScorer
        if TORCH_AVAILABLE:
            from config.indicators import LSTM_FEATURES, CANDLES_FOR_LSTM
            # Build sequences for LSTM: (N, seq_len, features)
            # Pad feature vector to LSTM_FEATURES size
            seq_features = min(X.shape[1], LSTM_FEATURES)
            sequences = []
            seq_labels = []
            for i in range(CANDLES_FOR_LSTM, len(X)):
                seq = X[i - CANDLES_FOR_LSTM:i, :seq_features]
                # Pad if needed
                if seq.shape[1] < LSTM_FEATURES:
                    pad = np.zeros((CANDLES_FOR_LSTM, LSTM_FEATURES - seq.shape[1]),
                                   dtype=np.float32)
                    seq = np.concatenate([seq, pad], axis=1)
                sequences.append(seq)
                seq_labels.append(y[i])

            if len(sequences) > 50:
                X_lstm = np.array(sequences, dtype=np.float32)
                y_lstm = np.array(seq_labels, dtype=np.float32)
                X_lstm = np.nan_to_num(X_lstm, nan=0.0, posinf=0.0, neginf=0.0)

                lstm_scorer = LSTMSwingScorer()
                result = lstm_scorer.train(X_lstm, y_lstm, epochs=30)
                logger.info("LSTM bootstrap: %s", result)
            else:
                logger.warning("Not enough sequences for LSTM training (%d)",
                               len(sequences))
        else:
            logger.info("PyTorch not available — skipping LSTM training")
    except Exception as e:
        logger.error("LSTM training failed: %s", e)

    logger.info("ML model bootstrap complete")


def main():
    """Run bootstrap sequence."""
    logger.info("=" * 60)
    logger.info("  Argus Bootstrap — System Initialization")
    logger.info("=" * 60)
    
    # Step 1: Create directories
    create_directories()
    
    # Step 2: Verify config
    if not verify_config():
        logger.error("Configuration verification failed")
        return 1
    
    # Step 3: Check dependencies
    if not check_dependencies():
        logger.warning("Some dependencies missing — system may not work correctly")
    
    # Step 4: Initialize database
    init_database()
    
    # Step 5: Clean ML training data
    clean_ml_training_data()

    # Step 6: Bootstrap ML models
    bootstrap_ml_models()
    
    logger.info("=" * 60)
    logger.info("  Bootstrap Complete!")
    logger.info("  You can now run: python main.py")
    logger.info("=" * 60)
    
    return 0


if __name__ == "__main__":
    exit(main())
