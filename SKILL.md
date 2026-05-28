---
name: argus-trading-bot
description: >
  Argus is an autonomous AI trading bot for the Indian stock market (Nifty 100).
  It uses an XGBoost + LSTM ensemble to detect swing and intraday trading setups
  based on technical, fundamental, sentiment, and macro data.
  This skill allows an agent to inspect the bot's portfolio, read trade
  patterns from the local SQLite database, trigger paper trades, and analyse market regimes.
user-invocable: true
---

# Argus Trading Bot Skill

Argus runs as a background autonomous trading system. As an agent, you can interoperate with Argus locally via its command-line scripts and its SQLite database.

## System Components
- **Workspace Dir:** `{baseDir}`
- **Database:** `{baseDir}/data/nifty_bot.db`
- **Background Loop:** `{baseDir}/main.py`
- **Analysis Tester:** `{baseDir}/tmp/run_analysis.py`

## Capabilities

### 1. Identify Market Regimes & Portfolio Status
Inspect the current portfolio and market regime directly via the database, or import `{baseDir}/src/execution/paper_broker.py` to query positions programmatically.

### 2. View Trading History & Patterns
Argus stores its entire learning history in the `pattern_memory` table.
- `sqlite3 data/nifty_bot.db "SELECT ticker, outcome_pct, strategy_tag FROM pattern_memory ORDER BY exit_ts DESC LIMIT 5;"` for recent closed trades.
- `sqlite3 data/nifty_bot.db "SELECT * FROM features ORDER BY date DESC LIMIT 1;"` for the most recent feature vectors.

### 3. Run a Live Analysis
Run `python3 {baseDir}/tmp/run_analysis.py` to fetch fresh OHLCV data, compute the 43-feature vectors, score with the ensemble, and see what Argus would trade right now.

### 4. Modifying Strategy & AI Models
- Ensemble Weights: `data/models/ensemble_weights.json`
- Technical Indicators: `config/indicators.py`
Changes to `config/indicators.py` take effect on the next ingestion cycle.

## Notes
Always review logs in `{baseDir}/data/logs/` if anomalies occur. Do not place live market orders manually — construct them via the broker wrapper or enable live trading explicitly in `main.py`.
