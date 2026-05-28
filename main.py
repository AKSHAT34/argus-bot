"""
Nifty 100 AI Trading Bot — Single Entry Point
Initialises the database, starts the scheduler, and runs the bot.
"""
import logging
import signal
import sys
from datetime import datetime

from config.settings import (
    DB_PATH, TRADES_LOG, ERRORS_LOG, PERFORMANCE_LOG, COGNITION_LOG, INITIAL_CAPITAL,
)


# ── Logging Setup ──────────────────────────────────────────────────────
def setup_logging():
    """Configure rotating file + console logging with 10MB cap."""
    from logging.handlers import RotatingFileHandler
    
    fmt = "%(asctime)s | %(levelname)-8s | %(name)s | %(message)s"
    logging.basicConfig(level=logging.INFO, format=fmt)

    MAX_BYTES = 10 * 1024 * 1024  # 10MB
    BACKUP_COUNT = 3  # Keep 3 old files

    # Trade decisions log
    trade_handler = RotatingFileHandler(TRADES_LOG, maxBytes=MAX_BYTES, backupCount=BACKUP_COUNT)
    trade_handler.setFormatter(logging.Formatter(fmt))
    trade_logger = logging.getLogger("trades")
    trade_logger.addHandler(trade_handler)

    # Error log
    error_handler = RotatingFileHandler(ERRORS_LOG, maxBytes=MAX_BYTES, backupCount=BACKUP_COUNT)
    error_handler.setLevel(logging.ERROR)
    error_handler.setFormatter(logging.Formatter(fmt))
    logging.getLogger().addHandler(error_handler)

    # Performance log
    perf_handler = RotatingFileHandler(PERFORMANCE_LOG, maxBytes=MAX_BYTES, backupCount=BACKUP_COUNT)
    perf_handler.setFormatter(logging.Formatter(fmt))
    perf_logger = logging.getLogger("performance")
    perf_logger.addHandler(perf_handler)

    # Cognition log
    cognition_handler = RotatingFileHandler(COGNITION_LOG, maxBytes=MAX_BYTES, backupCount=BACKUP_COUNT)
    cognition_handler.setFormatter(logging.Formatter(fmt))
    cognition_logger = logging.getLogger("cognition")
    cognition_logger.addHandler(cognition_handler)


# ── Database Initialisation ───────────────────────────────────────────
def init_database():
    """Create SQLite tables if they don't exist."""
    import sqlite3

    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()

    c.execute("""
        CREATE TABLE IF NOT EXISTS ohlcv (
            ticker TEXT NOT NULL,
            timestamp TEXT NOT NULL,
            open REAL, high REAL, low REAL, close REAL, volume REAL,
            PRIMARY KEY (ticker, timestamp)
        )
    """)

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

    c.execute("""
        CREATE TABLE IF NOT EXISTS features (
            ticker TEXT NOT NULL,
            timestamp TEXT NOT NULL,
            features_json TEXT,
            PRIMARY KEY (ticker, timestamp)
        )
    """)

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

    c.execute("""
        CREATE TABLE IF NOT EXISTS macro (
            date TEXT PRIMARY KEY,
            vix REAL, fii_net REAL, dii_net REAL,
            nifty_close REAL, usdinr REAL, crude_usd REAL
        )
    """)

    conn.commit()
    conn.close()
    logging.info("Database initialised at %s", DB_PATH)


# ── Main ───────────────────────────────────────────────────────────────
def main():
    setup_logging()
    logger = logging.getLogger("main")

    logger.info("=" * 60)
    logger.info("  Nifty 100 AI Trading Bot — Starting")
    logger.info("  Capital: ₹%s | DB: %s", f"{INITIAL_CAPITAL:,.0f}", DB_PATH)
    logger.info("=" * 60)

    # Startup health check — catch import errors before they hit production
    logger.info("Running startup health check...")
    try:
        from src.ml.models.ensemble import ensemble_scorer
        from src.decision.trade_selector import select_trades
        from src.execution.order_manager import process_signals
        from src.decision.llm_evaluator import evaluate_trade
        from src.ml.continuous_learner import continuous_learner
        from src.ingestion.geopolitical_feed import run_geopolitical_feed
        from src.monitoring.watchdog import run_watchdog_check
        logger.info("Startup health check: ALL IMPORTS OK")
    except ImportError as e:
        logger.error("STARTUP HEALTH CHECK FAILED: %s", e)
        logger.error("Fix the import error before Argus can trade!")
        # Still continue — the watchdog will catch it

    # 1. Init DB
    init_database()

    # 2. Init paper broker
    from src.execution.paper_broker import PaperBroker
    broker = PaperBroker(initial_capital=INITIAL_CAPITAL)
    broker.restore_from_db()  # Restore open positions from previous session
    logger.info("Paper broker ready — Balance: ₹%s, Positions: %d",
                f"{broker.cash:,.2f}", len(broker.positions))

    # 3. Start ingestion scheduler
    from src.ingestion.scheduler import start_scheduler
    scheduler = start_scheduler(broker)
    logger.info("Scheduler started — feeds running")

    # 4. Graceful shutdown
    def shutdown(signum, frame):
        logger.info("Shutting down...")
        scheduler.shutdown(wait=False)
        sys.exit(0)

    signal.signal(signal.SIGINT, shutdown)
    signal.signal(signal.SIGTERM, shutdown)

    logger.info("Bot is live. Press Ctrl+C to stop.")
    logger.info("Dashboard: run 'streamlit run src/dashboard/app.py' in another terminal")

    # Keep main thread alive
    try:
        while True:
            import time
            time.sleep(1)
    except (KeyboardInterrupt, SystemExit):
        shutdown(None, None)


if __name__ == "__main__":
    main()
