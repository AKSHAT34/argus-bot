# 🤖 ARGUS AI Trading Bot - Complete Architecture Documentation

**Version:** 1.0.0  
**Date:** March 19, 2026  
**Server:** <YOUR_VPS_HOST> (Hostinger)  
**Status:** Production - Live Trading

---

## 📋 Table of Contents

1. [System Overview](#system-overview)
2. [Architecture Design](#architecture-design)
3. [Data Flow](#data-flow)
4. [Component Details](#component-details)
5. [Machine Learning Pipeline](#machine-learning-pipeline)
6. [Database Schema](#database-schema)
7. [API Integrations](#api-integrations)
8. [Deployment & Operations](#deployment--operations)
9. [Code Reference](#code-reference)
10. [Monitoring & Maintenance](#monitoring--maintenance)

---

## 🎯 System Overview

### What is Argus?

Argus is an AI-powered trading bot that:
- Analyzes 100 Nifty stocks in real-time
- Fetches data from NSE API every 5 minutes
- Calculates 43 features per stock (technical, fundamental, macro)
- Uses ML (XGBoost + LSTM) for trade predictions
- Executes paper trades with ₹50,000 capital
- Learns continuously from trade outcomes
- Optimizes strategies via Mirofish integration
- Displays everything on a Streamlit dashboard

### Key Principles

1. **NO FALLBACKS** - Only real data from NSE, yfinance, news feeds
2. **Continuous Learning** - Trains ML every 5 minutes based on trade outcomes
3. **Risk Management** - 4% stop-loss, 5% max position size
4. **Strategy Optimization** - Mirofish evaluates what works best
5. **Transparency** - All trades, features, predictions visible on dashboard

### Technology Stack

- **Language:** Python 3.12
- **Database:** SQLite (nifty_bot.db)
- **ML:** XGBoost, LSTM (Keras/TensorFlow)
- **Data:** NSE API, yfinance, RSS feeds
- **Dashboard:** Streamlit
- **Scheduler:** APScheduler
- **Strategy Optimizer:** Mirofish (localhost:8000)

---


## 🏗️ Architecture Design

### High-Level Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│                         ARGUS TRADING BOT                        │
└─────────────────────────────────────────────────────────────────┘

┌─────────────────────────────────────────────────────────────────┐
│                      DATA INGESTION LAYER                        │
├─────────────────────────────────────────────────────────────────┤
│  NSE API          yfinance        RSS Feeds      Macro Data     │
│  (Real-time)      (Historical)    (Sentiment)    (FII/DII/VIX)  │
│     ↓                 ↓               ↓              ↓           │
│  Stock Quotes     OHLCV Data      News Items    Market Flows    │
└─────────────────────────────────────────────────────────────────┘
                              ↓
┌─────────────────────────────────────────────────────────────────┐
│                     PROCESSING LAYER                             │
├─────────────────────────────────────────────────────────────────┤
│  Technical        Fundamental      Sentiment      Macro          │
│  Indicators       Parser           Analyzer       Processor      │
│  (22 features)    (12 features)    (1 feature)   (5 features)   │
│     ↓                 ↓               ↓              ↓           │
│                  Feature Builder (43 features)                   │
└─────────────────────────────────────────────────────────────────┘
                              ↓
┌─────────────────────────────────────────────────────────────────┐
│                    MACHINE LEARNING LAYER                        │
├─────────────────────────────────────────────────────────────────┤
│  XGBoost Model              LSTM Model                           │
│  (Gradient Boosting)        (Time Series)                        │
│  Trains: 30+ data points    Trains: 50+ trades                  │
│     ↓                           ↓                                │
│              Ensemble Predictions                                │
│              (BUY/SELL/HOLD + Confidence)                        │
└─────────────────────────────────────────────────────────────────┘
                              ↓
┌─────────────────────────────────────────────────────────────────┐
│                    DECISION & EXECUTION LAYER                    │
├─────────────────────────────────────────────────────────────────┤
│  Signal Generator  →  Risk Manager  →  Paper Broker             │
│  (ML + Technical)     (4% SL, 5% PS)   (₹50K capital)           │
│                              ↓                                   │
│                      Trade Execution                             │
└─────────────────────────────────────────────────────────────────┘
                              ↓
┌─────────────────────────────────────────────────────────────────┐
│                    LEARNING & OPTIMIZATION                       │
├─────────────────────────────────────────────────────────────────┤
│  Continuous Learner         Mirofish Optimizer                   │
│  (Every 5 min)              (Strategy evaluation)                │
│  - Check positions          - Backtest strategies                │
│  - Calculate P&L            - Optimize weights                   │
│  - Retrain ML               - Update parameters                  │
└─────────────────────────────────────────────────────────────────┘
                              ↓
┌─────────────────────────────────────────────────────────────────┐
│                    STORAGE & MONITORING                          │
├─────────────────────────────────────────────────────────────────┤
│  SQLite Database            Streamlit Dashboard                  │
│  - OHLCV (7,678 rows)       - Real-time trades                   │
│  - Features                 - Portfolio metrics                  │
│  - Trades                   - ML performance                     │
│  - Fundamentals             - Risk analytics                     │
│  - Macro data               - Strategy breakdown                 │
└─────────────────────────────────────────────────────────────────┘
```

### Directory Structure

```
argus-bot/
├── main.py                      # Entry point - starts everything
├── bootstrap.py                 # System initialization
├── monitor.sh                   # Status monitoring
├── argus.service                # Systemd service file
│
├── config/
│   ├── settings.py              # System configuration
│   ├── stocks.py                # Nifty 100 list + sectors
│   └── indicators.py            # Indicator parameters
│
├── src/
│   ├── ingestion/               # Data fetching
│   │   ├── nse_fetcher.py       # NSE API client
│   │   ├── macro_feed.py        # Macro data (FII/DII/VIX)
│   │   ├── sentiment_feed.py    # RSS news feeds
│   │   └── scheduler.py         # 5-min cycle orchestrator
│   │
│   ├── processing/              # Data processing
│   │   ├── technical.py         # Technical indicators
│   │   ├── fundamental_parser.py # Fundamental analysis
│   │   ├── nlp_sentiment.py     # Sentiment scoring
│   │   └── feature_builder.py   # Feature engineering
│   │
│   ├── ml/                      # Machine learning
│   │   ├── models/
│   │   │   └── ensemble.py      # XGBoost + LSTM
│   │   └── continuous_learner.py # 5-min learning cycle
│   │
│   ├── ai/                      # AI components
│   │   ├── ml_trainer.py        # Model training
│   │   ├── ml_pipeline.py       # ML workflow
│   │   ├── neural_ml.py         # Neural network
│   │   ├── scanner.py           # Pattern detection
│   │   └── backtester.py        # Signal backtesting
│   │
│   ├── execution/               # Trade execution
│   │   └── paper_broker.py      # Paper trading broker
│   │
│   ├── mirofish/                # Strategy optimization
│   │   └── strategy_optimizer.py # Mirofish client
│   │
│   ├── dashboard/               # Web interface
│   │   ├── app.py               # Main dashboard
│   │   ├── alerts.py            # Alert system
│   │   └── pages/               # Dashboard pages
│   │
│   └── api/                     # REST API (optional)
│       ├── main.py              # FastAPI server
│       └── endpoints.py         # API routes
│
├── data/
│   ├── nifty_bot.db             # SQLite database
│   ├── ml_models/               # Trained models
│   ├── ml_training/             # Training data
│   └── learning/                # Learning logs
│
├── logs/
│   ├── trades.log               # Trade history
│   ├── errors.log               # Error logs
│   └── performance.log          # Performance metrics
│
└── venv/                        # Python virtual environment
```

---


## 🔄 Data Flow

### Complete 5-Minute Cycle

```
START (Every 5 minutes during market hours: 9:15 AM - 3:30 PM IST)
  ↓
┌─────────────────────────────────────────────────────────────────┐
│ STEP 1: DATA INGESTION (src/ingestion/)                         │
├─────────────────────────────────────────────────────────────────┤
│ 1.1 NSE API (nse_fetcher.py)                                    │
│     - fetch_fii_dii_data() → FII/DII flows                      │
│     - fetch_market_status() → Market open/closed                │
│     - fetch_stock_quote() → Real-time prices                    │
│     - fetch_index_data() → Nifty 50, Bank Nifty, VIX           │
│                                                                  │
│ 1.2 yfinance (via feature_builder.py)                           │
│     - Download 3-month OHLCV for each stock                     │
│     - Store in database: ohlcv table                            │
│                                                                  │
│ 1.3 RSS Feeds (sentiment_feed.py)                               │
│     - Fetch from MoneyControl, Economic Times, etc.             │
│     - Parse news items with stock mentions                      │
│                                                                  │
│ 1.4 Macro Data (macro_feed.py)                                  │
│     - Aggregate FII/DII, VIX, Nifty trends                      │
│     - Store in database: macro table                            │
└─────────────────────────────────────────────────────────────────┘
  ↓
┌─────────────────────────────────────────────────────────────────┐
│ STEP 2: FEATURE ENGINEERING (src/processing/)                   │
├─────────────────────────────────────────────────────────────────┤
│ For each of 100 Nifty stocks:                                   │
│                                                                  │
│ 2.1 Technical Indicators (technical.py)                         │
│     compute_all_indicators(df) → 22 features                    │
│     - t_rsi, t_rsi_signal                                       │
│     - t_macd, t_macd_signal                                     │
│     - t_bb_position, t_bb_signal                                │
│     - t_ema_cross, t_ema_signal                                 │
│     - t_vwap_dist, t_vwap_signal                                │
│     - t_atr_pct, t_volume_surge                                 │
│     - t_momentum, t_roc                                         │
│     - t_stoch, t_stoch_signal                                   │
│     - t_adx, t_cci                                              │
│     - t_obv_trend, t_mfi                                        │
│                                                                  │
│ 2.2 Fundamental Features (fundamental_parser.py)                │
│     compute_fundamental_features() → 12 features                │
│     - f_pe_zscore, f_pb_zscore                                  │
│     - f_roe_zscore, f_roce_zscore                               │
│     - f_debt_zscore, f_rev_growth_zscore                        │
│     - f_margin_zscore, f_fii_holding                            │
│     - f_growth_score, f_quality_score                           │
│     - f_value_score, f_momentum_score                           │
│                                                                  │
│ 2.3 Sentiment Analysis (nlp_sentiment.py)                       │
│     aggregate_sentiment(news_items) → 1 feature                 │
│     - sentiment_score (-1 to +1)                                │
│                                                                  │
│ 2.4 Macro Features (_get_macro_features())                      │
│     → 5 features                                                │
│     - m_vix_level (normalized)                                  │
│     - m_fii_flow (normalized)                                   │
│     - m_regime_flag                                             │
│     - m_global_risk                                             │
│     - m_usdinr_trend                                            │
│                                                                  │
│ 2.5 Derived Features (_get_derived_features())                  │
│     → 4 features                                                │
│     - d_52w_proximity                                           │
│     - d_volume_ratio                                            │
│     - d_sector_performance                                      │
│                                                                  │
│ 2.6 Feature Builder (feature_builder.py)                        │
│     build_all_features() → Combines all into 43-feature vector  │
│     Store in database: features table                           │
└─────────────────────────────────────────────────────────────────┘
  ↓
┌─────────────────────────────────────────────────────────────────┐
│ STEP 3: MACHINE LEARNING PREDICTION (src/ml/)                   │
├─────────────────────────────────────────────────────────────────┤
│ 3.1 Load Models (ensemble.py)                                   │
│     - XGBoost: data/ml_models/xgboost_model.json               │
│     - LSTM: data/ml_models/lstm_model.h5                       │
│                                                                  │
│ 3.2 Make Predictions                                            │
│     For each stock with 43 features:                            │
│     - XGBoost predicts: 0 (SELL), 1 (HOLD), 2 (BUY)           │
│     - LSTM predicts: probability of price increase              │
│     - Ensemble combines both predictions                        │
│     - Output: action + confidence score                         │
│                                                                  │
│ 3.3 Signal Generation                                           │
│     - Filter predictions with confidence > threshold            │
│     - Apply technical confirmation (RSI, MACD alignment)        │
│     - Check sector trends                                       │
│     - Generate BUY/SELL signals                                 │
└─────────────────────────────────────────────────────────────────┘
  ↓
┌─────────────────────────────────────────────────────────────────┐
│ STEP 4: RISK MANAGEMENT & EXECUTION (src/execution/)            │
├─────────────────────────────────────────────────────────────────┤
│ 4.1 Risk Checks                                                  │
│     - Max 10 concurrent positions                               │
│     - Max 5% of capital per position                            │
│     - Check available cash                                      │
│     - Verify no existing position in same stock                 │
│                                                                  │
│ 4.2 Position Sizing                                             │
│     - Calculate quantity based on 5% rule                       │
│     - Set stop-loss at 4% below entry                           │
│     - Set target based on risk-reward ratio                     │
│                                                                  │
│ 4.3 Trade Execution (paper_broker.py)                           │
│     - broker.buy(symbol, quantity, price)                       │
│     - broker.sell(symbol, quantity, price)                      │
│     - Update cash and positions                                 │
│     - Log trade in database: pattern_memory table               │
│     - Log to trades.log file                                    │
└─────────────────────────────────────────────────────────────────┘
  ↓
┌─────────────────────────────────────────────────────────────────┐
│ STEP 5: CONTINUOUS LEARNING (src/ml/continuous_learner.py)      │
├─────────────────────────────────────────────────────────────────┤
│ 5.1 Check Open Positions                                        │
│     - Get all positions from broker                             │
│     - Check if stop-loss or target hit                          │
│     - Close positions if conditions met                         │
│                                                                  │
│ 5.2 Calculate Outcomes                                          │
│     For each closed trade:                                      │
│     - Calculate P&L percentage                                  │
│     - Extract features at entry time                            │
│     - Label: 1 (profit) or 0 (loss)                            │
│                                                                  │
│ 5.3 Retrain ML Models                                           │
│     - Add new trade data to training set                        │
│     - If enough data (30+ for XGBoost, 50+ for LSTM):          │
│       * Retrain models with new data                            │
│       * Save updated models                                     │
│       * Log accuracy metrics                                    │
│                                                                  │
│ 5.4 Mirofish Optimization (strategy_optimizer.py)               │
│     - Send trade outcome to Mirofish                            │
│     - Mirofish evaluates strategy performance                   │
│     - Returns optimized strategy weights                        │
│     - Update strategy parameters                                │
└─────────────────────────────────────────────────────────────────┘
  ↓
┌─────────────────────────────────────────────────────────────────┐
│ STEP 6: MONITORING & LOGGING                                    │
├─────────────────────────────────────────────────────────────────┤
│ 6.1 Update Dashboard (src/dashboard/app.py)                     │
│     - Refresh portfolio metrics                                 │
│     - Update trade list                                         │
│     - Show ML predictions                                       │
│     - Display risk analytics                                    │
│                                                                  │
│ 6.2 Log Performance                                             │
│     - Write to logs/performance.log                             │
│     - Track cycle execution time                                │
│     - Monitor memory usage                                      │
│     - Record API call counts                                    │
└─────────────────────────────────────────────────────────────────┘
  ↓
WAIT 5 MINUTES → REPEAT
```

---


## 📦 Component Details

### 1. Main Entry Point (main.py)

**Purpose:** Initialize and start the entire system

**Key Functions:**
```python
def setup_logging():
    # Configure rotating file + console logging
    # Creates: trades.log, errors.log, performance.log

def init_database():
    # Create SQLite tables if they don't exist
    # Tables: ohlcv, fundamentals, features, pattern_memory, macro

def main():
    # 1. Setup logging
    # 2. Initialize database
    # 3. Create paper broker with ₹50,000
    # 4. Start scheduler (5-min cycles)
    # 5. Handle graceful shutdown (SIGINT, SIGTERM)
```

**Execution Flow:**
1. Logs to console + files
2. Creates database tables
3. Initializes paper broker
4. Starts APScheduler with 4 jobs
5. Keeps main thread alive
6. Handles Ctrl+C gracefully

---

### 2. Data Ingestion Layer

#### 2.1 NSE Fetcher (src/ingestion/nse_fetcher.py)

**Purpose:** Fetch real-time data from NSE India

**Key Components:**
```python
class NSESession:
    # Maintains session with cookies for NSE API
    def _init_session(): # Get cookies from homepage
    def get(url, params): # Make GET request with retry

# Functions:
def fetch_fii_dii_data() → Dict[str, float]:
    # Returns: {'fii_net': float, 'dii_net': float}
    # Source: /api/fiidiiTradeReact

def fetch_market_status() → Dict[str, any]:
    # Returns: {'is_open': bool, 'status': str, 'timestamp': str}
    # Source: /api/marketStatus

def fetch_stock_quote(symbol) → Dict[str, any]:
    # Returns: {price, open, high, low, volume, change, pct_change}
    # Source: /api/quote-equity?symbol=RELIANCE

def fetch_index_data(index) → Dict[str, float]:
    # Returns: {last, open, high, low, change, pct_change}
    # Indices: NIFTY 50, NIFTY BANK, INDIA VIX

def fetch_market_breadth() → Dict[str, int]:
    # Returns: {advances, declines, unchanged, advance_decline_ratio}

def run_nse_data_cycle() → Dict[str, any]:
    # Runs complete NSE fetch cycle
    # Returns all data in one dict
```

**API Endpoints Used:**
- `https://www.nseindia.com/api/fiidiiTradeReact` - FII/DII flows
- `https://www.nseindia.com/api/marketStatus` - Market status
- `https://www.nseindia.com/api/quote-equity` - Stock quotes
- `https://www.nseindia.com/api/equity-stockIndices` - Index data
- `https://www.nseindia.com/api/market-data-pre-open` - Market breadth

**Error Handling:**
- 3 retry attempts with exponential backoff
- Session re-initialization on 401 errors
- Logs all failures to errors.log

---

#### 2.2 Macro Feed (src/ingestion/macro_feed.py)

**Purpose:** Aggregate macro indicators (FII/DII, VIX, Nifty trends)

**Key Functions:**
```python
async def fetch_macro_snapshot() → Dict[str, float]:
    # Fetches:
    # - FII/DII flows from NSE
    # - India VIX from NSE
    # - Nifty 50 close
    # - USD/INR (if available)
    # - Crude oil price (if available)
    
    # Returns: {vix, fii_net, dii_net, nifty_close, usdinr, crude_usd}
    # Stores in database: macro table

def store_macro_data(data):
    # INSERT OR REPLACE INTO macro (date, vix, fii_net, ...)
```

---

#### 2.3 Sentiment Feed (src/ingestion/sentiment_feed.py)

**Purpose:** Fetch news from RSS feeds for sentiment analysis

**RSS Sources:**
```python
RSS_FEEDS = [
    "https://www.moneycontrol.com/rss/latestnews.xml",
    "https://economictimes.indiatimes.com/markets/rssfeeds/1977021501.cms",
    "https://www.business-standard.com/rss/markets-106.rss",
    "https://www.reddit.com/r/IndianStreetBets/.rss",
    "https://www.reddit.com/r/IndiaInvestments/.rss",
]
```

**Key Functions:**
```python
def run_sentiment_feed() → List[dict]:
    # Fetches all RSS feeds
    # Parses news items
    # Returns: [{title, link, published, summary, source}]
```

---

#### 2.4 Scheduler (src/ingestion/scheduler.py)

**Purpose:** Orchestrate all data fetching and processing cycles

**Jobs Configured:**
```python
def start_scheduler(broker):
    scheduler = BackgroundScheduler()
    
    # Job 1: 5-minute intraday cycle (market hours only)
    scheduler.add_job(
        intraday_cycle,
        trigger='interval',
        minutes=5,
        args=[broker]
    )
    
    # Job 2: 30-minute after-hours cycle
    scheduler.add_job(
        after_hours_cycle,
        trigger='interval',
        minutes=30,
        args=[broker]
    )
    
    # Job 3: 60-second risk check
    scheduler.add_job(
        risk_check_cycle,
        trigger='interval',
        seconds=60,
        args=[broker]
    )
    
    # Job 4: Weekly model retrain
    scheduler.add_job(
        weekly_retrain,
        trigger='cron',
        day_of_week='sun',
        hour=2,
        args=[broker]
    )
```

**Cycle Functions:**
```python
async def intraday_cycle(broker):
    # 1. Fetch NSE data
    # 2. Build features for all stocks
    # 3. Generate ML predictions
    # 4. Execute trades
    # 5. Run continuous learning
    # 6. Update dashboard

async def after_hours_cycle(broker):
    # 1. Update fundamentals
    # 2. Fetch news sentiment
    # 3. Calculate sector performance
    # 4. Prepare for next day

def risk_check_cycle(broker):
    # 1. Check all open positions
    # 2. Verify stop-loss levels
    # 3. Close positions if needed
    # 4. Log risk metrics

async def weekly_retrain(broker):
    # 1. Full ML model retraining
    # 2. Backtest strategies
    # 3. Optimize parameters
    # 4. Generate performance report
```

---

### 3. Processing Layer

#### 3.1 Technical Indicators (src/processing/technical.py)

**Purpose:** Calculate 22 technical indicators from OHLCV data

**Main Function:**
```python
def compute_all_indicators(df: pd.DataFrame) → Dict[str, float]:
    # Input: DataFrame with columns [Open, High, Low, Close, Volume]
    # Output: Dict with 22 technical features
    
    # Indicators calculated:
    # 1. RSI (14-period) + signal
    # 2. MACD (12,26,9) + signal
    # 3. Bollinger Bands position + signal
    # 4. EMA crossover (20,50) + signal
    # 5. VWAP distance + signal
    # 6. ATR percentage
    # 7. Volume surge
    # 8. Momentum (10-period)
    # 9. ROC (Rate of Change)
    # 10. Stochastic + signal
    # 11. ADX (trend strength)
    # 12. CCI (Commodity Channel Index)
    # 13. OBV trend
    # 14. MFI (Money Flow Index)
```

**Indicator Details:**
```python
# RSI (Relative Strength Index)
t_rsi = RSI(close, 14)  # 0-100 scale
t_rsi_signal = 1 if rsi > 70 else -1 if rsi < 30 else 0

# MACD (Moving Average Convergence Divergence)
t_macd = MACD_line - Signal_line
t_macd_signal = 1 if macd > 0 and macd_hist > 0 else -1 if macd < 0 else 0

# Bollinger Bands
t_bb_position = (close - bb_lower) / (bb_upper - bb_lower) * 100
t_bb_signal = 1 if close > bb_upper else -1 if close < bb_lower else 0

# EMA Crossover
t_ema_cross = (EMA20 - EMA50) / close * 100
t_ema_signal = 1 if ema20 > ema50 else -1

# VWAP (Volume Weighted Average Price)
t_vwap_dist = (close - vwap) / close * 100
t_vwap_signal = 1 if close > vwap else -1

# ATR (Average True Range)
t_atr_pct = ATR(14) / close * 100

# Volume Surge
t_volume_surge = volume / avg_volume_20

# Momentum
t_momentum = (close - close_10_days_ago) / close_10_days_ago * 100

# ROC (Rate of Change)
t_roc = (close - close_12_days_ago) / close_12_days_ago * 100

# Stochastic Oscillator
t_stoch = (close - low_14) / (high_14 - low_14) * 100
t_stoch_signal = 1 if stoch > 80 else -1 if stoch < 20 else 0

# ADX (Average Directional Index)
t_adx = ADX(14)  # Trend strength

# CCI (Commodity Channel Index)
t_cci = (typical_price - SMA_typical_price) / (0.015 * mean_deviation)

# OBV (On-Balance Volume)
t_obv_trend = 1 if obv_slope > 0 else -1

# MFI (Money Flow Index)
t_mfi = 100 - (100 / (1 + money_flow_ratio))
```

**Fallback Mechanism:**
- Tries to use `pandas-ta` library if installed
- Falls back to manual calculations if not available
- All calculations use numpy for performance

---


#### 3.2 Fundamental Parser (src/processing/fundamental_parser.py)

**Purpose:** Calculate 12 fundamental features from company data

**Key Functions:**
```python
def compute_fundamental_features() → Dict[str, Dict[str, float]]:
    # Returns: {ticker: {f_pe_zscore, f_pb_zscore, ...}}
    
    # Features calculated:
    # 1. f_pe_zscore - P/E ratio z-score (sector-relative)
    # 2. f_pb_zscore - P/B ratio z-score
    # 3. f_roe_zscore - Return on Equity z-score
    # 4. f_roce_zscore - Return on Capital Employed z-score
    # 5. f_debt_zscore - Debt/Equity ratio z-score
    # 6. f_rev_growth_zscore - Revenue growth z-score
    # 7. f_margin_zscore - Profit margin z-score
    # 8. f_fii_holding - FII holding percentage
    # 9. f_growth_score - Composite growth score
    # 10. f_quality_score - Composite quality score
    # 11. f_value_score - Composite value score
    # 12. f_momentum_score - Price momentum score
```

**Z-Score Calculation:**
```python
def sector_zscore(group):
    # Calculate z-score within sector
    # z = (x - mean) / std
    # Normalizes metrics relative to sector peers
    return (group - group.mean()) / group.std()
```

**Composite Scores:**
```python
# Growth Score = avg(rev_growth_zscore, earnings_growth_zscore)
# Quality Score = avg(roe_zscore, roce_zscore, -debt_zscore)
# Value Score = avg(-pe_zscore, -pb_zscore)
# Momentum Score = price_change_3m / volatility
```

---

#### 3.3 Sentiment Analyzer (src/processing/nlp_sentiment.py)

**Purpose:** Analyze news sentiment for each stock

**Key Functions:**
```python
def aggregate_sentiment(news_items: List[dict]) → Dict[str, float]:
    # Input: List of news items from RSS feeds
    # Output: {ticker: sentiment_score}
    
    # Process:
    # 1. Extract stock mentions from title/summary
    # 2. Score sentiment using keyword matching
    # 3. Aggregate scores per stock
    # 4. Normalize to -1 (negative) to +1 (positive)

def score_sentiment(text: str) → float:
    # Positive keywords: profit, growth, surge, rally, bullish
    # Negative keywords: loss, decline, crash, bearish, warning
    # Returns: -1 to +1 score
```

**Sentiment Keywords:**
```python
POSITIVE_KEYWORDS = [
    'profit', 'growth', 'surge', 'rally', 'bullish', 'gain',
    'rise', 'jump', 'soar', 'strong', 'beat', 'upgrade'
]

NEGATIVE_KEYWORDS = [
    'loss', 'decline', 'crash', 'bearish', 'warning', 'fall',
    'drop', 'plunge', 'weak', 'miss', 'downgrade', 'concern'
]
```

---

#### 3.4 Feature Builder (src/processing/feature_builder.py)

**Purpose:** Combine all features into 43-feature vector per stock

**Main Function:**
```python
def build_all_features(tickers=None) → Dict[str, Dict[str, float]]:
    # Input: List of tickers (default: NIFTY_100)
    # Output: {ticker: {43 features}}
    
    # Process:
    # 1. Load macro features (same for all stocks)
    # 2. Load fundamentals from database
    # 3. Fetch sentiment scores
    # 4. For each stock:
    #    a. Fetch 3-month OHLCV from yfinance
    #    b. Calculate technical indicators (22)
    #    c. Get fundamental features (12)
    #    d. Get sentiment score (1)
    #    e. Get macro features (5)
    #    f. Calculate derived features (4)
    #    g. Combine into 43-feature vector
    #    h. Store in database
    
    # NO FALLBACKS - requires real data for all components
```

**Feature Vector Structure:**
```python
{
    # Technical (22)
    't_rsi': float,
    't_rsi_signal': float,
    't_macd': float,
    't_macd_signal': float,
    't_bb_position': float,
    't_bb_signal': float,
    't_ema_cross': float,
    't_ema_signal': float,
    't_vwap_dist': float,
    't_vwap_signal': float,
    't_atr_pct': float,
    't_volume_surge': float,
    't_momentum': float,
    't_roc': float,
    't_stoch': float,
    't_stoch_signal': float,
    't_adx': float,
    't_cci': float,
    't_obv_trend': float,
    't_mfi': float,
    't_williams_r': float,
    't_trix': float,
    
    # Fundamental (12)
    'f_pe_zscore': float,
    'f_pb_zscore': float,
    'f_roe_zscore': float,
    'f_roce_zscore': float,
    'f_debt_zscore': float,
    'f_rev_growth_zscore': float,
    'f_margin_zscore': float,
    'f_fii_holding': float,
    'f_growth_score': float,
    'f_quality_score': float,
    'f_value_score': float,
    'f_momentum_score': float,
    
    # Sentiment (1)
    'sentiment_score': float,
    
    # Macro (5)
    'm_vix_level': float,
    'm_fii_flow': float,
    'm_regime_flag': float,
    'm_global_risk': float,
    'm_usdinr_trend': float,
    
    # Derived (4)
    'd_52w_proximity': float,
    'd_volume_ratio': float,
    'd_sector_performance': float,
    'd_correlation_nifty': float,
}
```

---

### 4. Machine Learning Layer

#### 4.1 ML Ensemble (src/ml/models/ensemble.py)

**Purpose:** Combine XGBoost and LSTM for predictions

**Class Structure:**
```python
class MLEnsemble:
    def __init__(self):
        self.xgb_model = None
        self.lstm_model = None
        self.scaler = StandardScaler()
    
    def train_xgboost(self, X, y):
        # Train XGBoost classifier
        # Input: X (features), y (labels: 0=SELL, 1=HOLD, 2=BUY)
        # Saves to: data/ml_models/xgboost_model.json
    
    def train_lstm(self, X, y):
        # Train LSTM neural network
        # Input: X (sequence of features), y (price direction)
        # Architecture: 2 LSTM layers + Dense output
        # Saves to: data/ml_models/lstm_model.h5
    
    def predict(self, features):
        # Make ensemble prediction
        # 1. XGBoost predicts class (0/1/2)
        # 2. LSTM predicts probability
        # 3. Combine predictions with weights
        # Returns: {action: str, confidence: float}
```

**XGBoost Configuration:**
```python
xgb_params = {
    'objective': 'multi:softmax',
    'num_class': 3,  # SELL, HOLD, BUY
    'max_depth': 6,
    'learning_rate': 0.1,
    'n_estimators': 100,
    'subsample': 0.8,
    'colsample_bytree': 0.8,
    'random_state': 42
}
```

**LSTM Architecture:**
```python
model = Sequential([
    LSTM(64, return_sequences=True, input_shape=(sequence_length, n_features)),
    Dropout(0.2),
    LSTM(32, return_sequences=False),
    Dropout(0.2),
    Dense(16, activation='relu'),
    Dense(1, activation='sigmoid')  # Probability of price increase
])

model.compile(
    optimizer='adam',
    loss='binary_crossentropy',
    metrics=['accuracy']
)
```

**Ensemble Logic:**
```python
def ensemble_predict(xgb_pred, lstm_pred):
    # XGBoost weight: 0.6
    # LSTM weight: 0.4
    
    if xgb_pred == 2 and lstm_pred > 0.6:  # Strong BUY
        return {'action': 'BUY', 'confidence': 0.9}
    elif xgb_pred == 0 and lstm_pred < 0.4:  # Strong SELL
        return {'action': 'SELL', 'confidence': 0.9}
    elif xgb_pred == 1:  # HOLD
        return {'action': 'HOLD', 'confidence': 0.5}
    else:  # Mixed signals
        return {'action': 'HOLD', 'confidence': 0.3}
```

---

#### 4.2 Continuous Learner (src/ml/continuous_learner.py)

**Purpose:** Train ML models every 5 minutes based on trade outcomes

**Key Functions:**
```python
class ContinuousLearner:
    def __init__(self, db):
        self.db = db
        self.ensemble = MLEnsemble()
    
    async def learning_cycle(self):
        # 1. Check all open positions
        # 2. Identify closed trades
        # 3. Calculate P&L for each
        # 4. Extract features at entry
        # 5. Create training samples
        # 6. Retrain models if enough data
        # 7. Send outcomes to Mirofish
    
    def check_positions(self, broker):
        # Get all open positions
        # Check if stop-loss or target hit
        # Close positions if needed
        # Return list of closed trades
    
    def create_training_sample(self, trade):
        # Extract features from trade entry
        # Label: 1 if profit, 0 if loss
        # Return: (features, label)
    
    def retrain_models(self, X, y):
        # Check if enough data
        # XGBoost: needs 30+ samples
        # LSTM: needs 50+ samples
        # Retrain and save models
        # Log accuracy metrics
```

**Learning Process:**
```python
async def learning_cycle(self):
    # Every 5 minutes:
    
    # 1. Get closed trades
    closed_trades = self.check_positions(broker)
    
    # 2. For each closed trade:
    for trade in closed_trades:
        # Calculate P&L
        pnl_pct = (trade.exit_price - trade.entry_price) / trade.entry_price * 100
        
        # Extract features
        features = json.loads(trade.features_json)
        
        # Create label
        label = 1 if pnl_pct > 0 else 0
        
        # Add to training set
        training_data.append((features, label))
    
    # 3. Retrain if enough data
    if len(training_data) >= 30:
        X = [sample[0] for sample in training_data]
        y = [sample[1] for sample in training_data]
        
        self.ensemble.train_xgboost(X, y)
        
        if len(training_data) >= 50:
            self.ensemble.train_lstm(X, y)
    
    # 4. Send to Mirofish
    for trade in closed_trades:
        await mirofish_client.optimize_strategy(trade)
```

---

### 5. Execution Layer

#### 5.1 Paper Broker (src/execution/paper_broker.py)

**Purpose:** Simulate trade execution with paper money

**Class Structure:**
```python
class PaperBroker:
    def __init__(self, initial_capital=50000):
        self.cash = initial_capital
        self.positions = {}  # {symbol: {qty, entry_price, entry_time, sl, target}}
        self.trade_history = []
    
    def buy(self, symbol, quantity, price):
        # Check if enough cash
        # Calculate cost = quantity * price
        # Deduct from cash
        # Add to positions
        # Log trade
    
    def sell(self, symbol, quantity, price):
        # Check if position exists
        # Calculate proceeds = quantity * price
        # Add to cash
        # Remove from positions
        # Calculate P&L
        # Log trade
    
    def get_portfolio_value(self):
        # Cash + value of all positions
        return self.cash + sum(pos['qty'] * current_price for pos in self.positions.values())
    
    def check_stop_loss(self):
        # For each position:
        # If current_price <= stop_loss:
        #     sell(symbol, qty, current_price)
    
    def check_target(self):
        # For each position:
        # If current_price >= target:
        #     sell(symbol, qty, current_price)
```

**Risk Management:**
```python
def calculate_position_size(self, symbol, price):
    # Max 5% of capital per position
    max_investment = self.cash * 0.05
    quantity = int(max_investment / price)
    return quantity

def set_stop_loss(self, entry_price):
    # 4% below entry
    return entry_price * 0.96

def set_target(self, entry_price, risk_reward_ratio=2):
    # Risk: 4%, Reward: 8% (2:1 ratio)
    return entry_price * 1.08
```

---

### 6. Mirofish Integration

#### 6.1 Strategy Optimizer (src/mirofish/strategy_optimizer.py)

**Purpose:** Optimize trading strategies using Mirofish

**Class Structure:**
```python
class MirofishClient:
    def __init__(self, base_url="http://localhost:8000"):
        self.base_url = base_url
    
    async def optimize_strategy(self, trade_outcome):
        # Send trade outcome to Mirofish
        # Mirofish evaluates strategy performance
        # Returns optimized parameters
    
    async def backtest_strategy(self, strategy_params):
        # Send strategy to Mirofish for backtesting
        # Returns: win_rate, sharpe_ratio, max_drawdown
    
    async def get_strategy_weights(self):
        # Get current strategy weights from Mirofish
        # Returns: {momentum: 0.3, mean_reversion: 0.2, ...}
```

**Integration Points:**
```python
# After each trade closes:
outcome = {
    'symbol': trade.symbol,
    'entry_price': trade.entry_price,
    'exit_price': trade.exit_price,
    'pnl': trade.pnl,
    'strategy': trade.strategy,
    'indicators': trade.indicators,
    'hold_duration': trade.duration
}

result = await mirofish_client.optimize_strategy(outcome)

# Update strategy weights
if result['success']:
    update_strategy_weights(result['weights'])
```

---


## 🗄️ Database Schema

### SQLite Database: data/nifty_bot.db

#### Table 1: ohlcv
```sql
CREATE TABLE ohlcv (
    ticker TEXT NOT NULL,
    timestamp TEXT NOT NULL,
    open REAL,
    high REAL,
    low REAL,
    close REAL,
    volume REAL,
    PRIMARY KEY (ticker, timestamp)
);
```
**Purpose:** Store OHLCV (candlestick) data  
**Current Rows:** 7,678 (6 months of data)  
**Updated:** Every 5 minutes during market hours

#### Table 2: fundamentals
```sql
CREATE TABLE fundamentals (
    ticker TEXT NOT NULL,
    report_date TEXT NOT NULL,
    pe REAL,
    pb REAL,
    roe REAL,
    roce REAL,
    debt_eq REAL,
    rev_growth_qoq REAL,
    rev_growth_yoy REAL,
    pat_margin REAL,
    ebitda_margin REAL,
    ev_ebitda REAL,
    current_ratio REAL,
    promoter_holding REAL,
    fii_holding REAL,
    pledge_pct REAL,
    earnings_surprise REAL,
    PRIMARY KEY (ticker, report_date)
);
```
**Purpose:** Store fundamental metrics  
**Current Rows:** 4  
**Updated:** Weekly or on earnings announcements

#### Table 3: features
```sql
CREATE TABLE features (
    ticker TEXT NOT NULL,
    timestamp TEXT NOT NULL,
    features_json TEXT,
    PRIMARY KEY (ticker, timestamp)
);
```
**Purpose:** Store 43-feature vectors  
**Current Rows:** 3 (growing)  
**Updated:** Every 5 minutes  
**Format:** JSON string with all 43 features

#### Table 4: pattern_memory
```sql
CREATE TABLE pattern_memory (
    trade_id TEXT PRIMARY KEY,
    ticker TEXT NOT NULL,
    entry_ts TEXT,
    exit_ts TEXT,
    features_json TEXT,
    outcome_pct REAL,
    strategy_tag TEXT,
    regime TEXT
);
```
**Purpose:** Store trade history for ML training  
**Current Rows:** 0 (will grow with trades)  
**Updated:** On trade entry and exit

#### Table 5: macro
```sql
CREATE TABLE macro (
    date TEXT PRIMARY KEY,
    vix REAL,
    fii_net REAL,
    dii_net REAL,
    nifty_close REAL,
    usdinr REAL,
    crude_usd REAL
);
```
**Purpose:** Store macro indicators  
**Current Rows:** 2  
**Updated:** Daily

---

## 🔌 API Integrations

### 1. NSE India API

**Base URL:** `https://www.nseindia.com`

**Endpoints Used:**
- `/api/fiidiiTradeReact` - FII/DII flows
- `/api/marketStatus` - Market status
- `/api/quote-equity?symbol=SYMBOL` - Stock quotes
- `/api/equity-stockIndices?index=INDEX` - Index data
- `/api/market-data-pre-open?key=ALL` - Market breadth

**Authentication:** Cookie-based (session initialized from homepage)

**Rate Limits:** None specified, but uses 3-retry logic with exponential backoff

**Error Handling:**
- 401: Re-initialize session
- 404: Log and continue
- Timeout: Retry with backoff

---

### 2. yfinance (Yahoo Finance)

**Library:** `yfinance` Python package

**Usage:**
```python
import yfinance as yf

# Fetch historical data
data = yf.download("RELIANCE.NS", period="3mo", interval="1d")

# Returns DataFrame with: Open, High, Low, Close, Volume
```

**Symbols:** NSE stocks with `.NS` suffix (e.g., `RELIANCE.NS`)

**Periods:** 1d, 5d, 1mo, 3mo, 6mo, 1y, 2y, 5y, 10y, ytd, max

**Intervals:** 1m, 2m, 5m, 15m, 30m, 60m, 90m, 1h, 1d, 5d, 1wk, 1mo, 3mo

---

### 3. RSS Feeds

**Sources:**
- MoneyControl: `https://www.moneycontrol.com/rss/latestnews.xml`
- Economic Times: `https://economictimes.indiatimes.com/markets/rssfeeds/1977021501.cms`
- Business Standard: `https://www.business-standard.com/rss/markets-106.rss`
- Reddit ISB: `https://www.reddit.com/r/IndianStreetBets/.rss`
- Reddit II: `https://www.reddit.com/r/IndiaInvestments/.rss`

**Library:** `feedparser`

**Update Frequency:** Every 30 minutes

---

### 4. Mirofish API

**Base URL:** `http://localhost:8000`

**Endpoints:**
- `POST /optimize` - Optimize strategy based on trade outcome
- `POST /backtest` - Backtest strategy
- `GET /weights` - Get current strategy weights

**Authentication:** None (local service)

**Request Format:**
```json
{
    "symbol": "RELIANCE",
    "entry_price": 2500.0,
    "exit_price": 2550.0,
    "pnl": 50.0,
    "strategy": "momentum",
    "indicators": {
        "t_rsi": 65.0,
        "t_macd": 15.0
    }
}
```

**Response Format:**
```json
{
    "success": true,
    "weights": {
        "momentum": 0.35,
        "mean_reversion": 0.25,
        "breakout": 0.20,
        "trend_following": 0.20
    },
    "confidence": 0.85
}
```

---

## 🚀 Deployment & Operations

### System Requirements

**Hardware:**
- CPU: 2+ cores
- RAM: 4GB minimum, 8GB recommended
- Disk: 10GB free space
- Network: Stable internet connection

**Software:**
- OS: Linux (Ubuntu 20.04+ or similar)
- Python: 3.12
- SQLite: 3.x
- Systemd: For service management

---

### Installation Steps

```bash
# 1. Clone/upload code to server
cd ~/argus-bot

# 2. Create virtual environment
python3.12 -m venv venv

# 3. Install dependencies
./venv/bin/pip install -r requirements.txt

# 4. Initialize system
./venv/bin/python bootstrap.py

# 5. Start Argus
./venv/bin/python main.py

# 6. Start API (separate terminal)
./venv/bin/uvicorn src.api.main:app --host 0.0.0.0 --port 8000
```

---

### Systemd Service Setup

```bash
# 1. Copy service file
sudo cp argus.service /etc/systemd/system/

# 2. Reload systemd
sudo systemctl daemon-reload

# 3. Enable auto-start
sudo systemctl enable argus

# 4. Start service
sudo systemctl start argus

# 5. Check status
sudo systemctl status argus

# 6. View logs
sudo journalctl -u argus -f
```

**Service File (argus.service):**
```ini
[Unit]
Description=Argus AI Trading Bot
After=network.target

[Service]
Type=simple
User=root
WorkingDirectory=/root/argus-bot
ExecStart=/root/argus-bot/venv/bin/python /root/argus-bot/main.py
Restart=always
RestartSec=10
StandardOutput=append:/root/argus-bot/logs/argus.log
StandardError=append:/root/argus-bot/logs/argus-error.log

[Install]
WantedBy=multi-user.target
```

---

### Configuration Files

#### config/settings.py
```python
# Database
DB_PATH = "data/nifty_bot.db"

# Capital
INITIAL_CAPITAL = 50000  # ₹50,000

# Risk Management
MAX_POSITION_SIZE = 0.05  # 5% of capital
STOP_LOSS_PCT = 0.04      # 4% stop-loss
MAX_POSITIONS = 10         # Max concurrent positions

# Trading Hours (IST)
MARKET_OPEN = "09:15"
MARKET_CLOSE = "15:30"

# Logging
TRADES_LOG = "logs/trades.log"
ERRORS_LOG = "logs/errors.log"
PERFORMANCE_LOG = "logs/performance.log"

# ML
MIN_TRAINING_SAMPLES_XGB = 30
MIN_TRAINING_SAMPLES_LSTM = 50
MODEL_RETRAIN_FREQUENCY = "weekly"

# Mirofish
MIROFISH_URL = "http://localhost:8000"
```

#### config/stocks.py
```python
# Nifty 100 stock list
NIFTY_100 = [
    "RELIANCE.NS", "TCS.NS", "HDFCBANK.NS", "INFY.NS", "ICICIBANK.NS",
    # ... 95 more stocks
]

# Sector mapping
SECTOR_MAP = {
    "RELIANCE.NS": "ENERGY",
    "TCS.NS": "IT",
    # ... mappings for all 100 stocks
}

# Index tickers
INDEX_TICKERS = {
    "nifty_50": "^NSEI",
    "bank_nifty": "^NSEBANK",
    "india_vix": "^INDIAVIX",
}
```

#### config/indicators.py
```python
# Technical indicator parameters
RSI_PERIOD = 14
MACD_FAST = 12
MACD_SLOW = 26
MACD_SIGNAL = 9
BB_PERIOD = 20
BB_STD = 2
EMA_SHORT = 20
EMA_LONG = 50
ATR_PERIOD = 14
STOCH_PERIOD = 14
ADX_PERIOD = 14
```

---


## 📊 Monitoring & Maintenance

### Dashboard Access

**URL:** `http://<YOUR_VPS_HOST>:8501`

**Features:**
- Real-time portfolio value
- Open positions with P&L
- Completed trades history
- ML model performance metrics
- Risk analytics
- Strategy breakdown
- Technical indicators chart
- News sentiment feed

---

### Monitoring Commands

```bash
# Check if Argus is running
ps aux | grep "python.*main.py"

# Check system status
cd ~/argus-bot && ./monitor.sh

# View live trade logs
tail -f logs/trades.log

# View error logs
tail -f logs/errors.log

# Check database stats
sqlite3 data/nifty_bot.db "SELECT COUNT(*) FROM ohlcv;"
sqlite3 data/nifty_bot.db "SELECT COUNT(*) FROM features;"
sqlite3 data/nifty_bot.db "SELECT COUNT(*) FROM pattern_memory;"

# Check recent trades
sqlite3 data/nifty_bot.db "SELECT * FROM pattern_memory ORDER BY entry_ts DESC LIMIT 10;"

# Check ML models
ls -lh data/ml_models/

# Check dashboard status
netstat -tuln | grep 8501

# View system resource usage
top -p $(pgrep -f "python.*main.py")
```

---

### Log Files

#### logs/trades.log
```
2026-03-19 10:15:23 | INFO | BUY RELIANCE @ ₹1,384.80 | Qty: 18 | SL: ₹1,329.41 | Target: ₹1,495.58
2026-03-19 10:20:45 | INFO | SELL TCS @ ₹2,356.00 | Qty: 10 | P&L: +₹450.00 (+1.95%)
```

#### logs/errors.log
```
2026-03-19 10:15:23 | ERROR | NSE API failed for INFY: Timeout after 3 retries
2026-03-19 10:20:45 | ERROR | Feature building failed for WIPRO: Insufficient data
```

#### logs/performance.log
```
2026-03-19 10:15:23 | INFO | Cycle completed in 45.2s | Stocks processed: 98/100
2026-03-19 10:20:45 | INFO | ML prediction time: 2.3s | Features: 43 | Stocks: 100
```

---

### Health Checks

**Daily Checks:**
1. Verify Argus process is running
2. Check dashboard is accessible
3. Review error logs for issues
4. Verify data is being fetched (check latest timestamp in ohlcv table)
5. Check disk space usage

**Weekly Checks:**
1. Review ML model performance
2. Check trade win rate
3. Verify Mirofish integration
4. Review strategy performance
5. Backup database

**Monthly Checks:**
1. Full system audit
2. Review and optimize parameters
3. Analyze P&L trends
4. Update stock universe if needed
5. Archive old logs

---

### Backup & Recovery

**Database Backup:**
```bash
# Manual backup
cp data/nifty_bot.db data/backups/nifty_bot_$(date +%Y%m%d).db

# Automated daily backup (add to crontab)
0 2 * * * cd /root/argus-bot && cp data/nifty_bot.db data/backups/nifty_bot_$(date +%Y%m%d).db
```

**ML Models Backup:**
```bash
# Backup trained models
tar -czf ml_models_backup_$(date +%Y%m%d).tar.gz data/ml_models/
```

**Full System Backup:**
```bash
# Backup everything except venv
tar -czf argus_backup_$(date +%Y%m%d).tar.gz \
    --exclude='venv' \
    --exclude='*.pyc' \
    --exclude='__pycache__' \
    argus-bot/
```

**Recovery:**
```bash
# Restore database
cp data/backups/nifty_bot_20260319.db data/nifty_bot.db

# Restore ML models
tar -xzf ml_models_backup_20260319.tar.gz

# Restart system
systemctl restart argus
```

---

## 💻 Code Examples

### Example 1: Manual Trade Execution

```python
from src.execution.paper_broker import PaperBroker

# Initialize broker
broker = PaperBroker(initial_capital=50000)

# Buy stock
broker.buy("RELIANCE.NS", quantity=18, price=1384.80)

# Check positions
print(broker.positions)
# Output: {'RELIANCE.NS': {'qty': 18, 'entry_price': 1384.80, ...}}

# Sell stock
broker.sell("RELIANCE.NS", quantity=18, price=1450.00)

# Check P&L
print(f"Profit: ₹{(1450.00 - 1384.80) * 18:.2f}")
# Output: Profit: ₹1,173.60
```

---

### Example 2: Fetch NSE Data

```python
from src.ingestion import nse_fetcher

# Fetch FII/DII data
fii_dii = nse_fetcher.fetch_fii_dii_data()
print(f"FII: {fii_dii['fii_net']} cr, DII: {fii_dii['dii_net']} cr")

# Fetch stock quote
quote = nse_fetcher.fetch_stock_quote("RELIANCE")
print(f"RELIANCE: ₹{quote['last_price']} ({quote['pct_change']:+.2f}%)")

# Fetch market status
status = nse_fetcher.fetch_market_status()
print(f"Market: {status['status']}")
```

---

### Example 3: Calculate Technical Indicators

```python
import yfinance as yf
from src.processing import technical

# Fetch data
data = yf.download("RELIANCE.NS", period="60d")

# Calculate indicators
indicators = technical.compute_all_indicators(data)

# Print results
print(f"RSI: {indicators['t_rsi']:.2f}")
print(f"MACD: {indicators['t_macd']:.2f}")
print(f"BB Position: {indicators['t_bb_position']:.2f}")
```

---

### Example 4: Build Features

```python
from src.processing import feature_builder

# Build features for specific stocks
features = feature_builder.build_all_features(["RELIANCE.NS", "TCS.NS", "INFY.NS"])

# Access features for a stock
reliance_features = features["RELIANCE.NS"]
print(f"Total features: {len(reliance_features)}")
print(f"RSI: {reliance_features['t_rsi']:.2f}")
print(f"P/E Z-Score: {reliance_features['f_pe_zscore']:.2f}")
print(f"Sentiment: {reliance_features['sentiment_score']:.2f}")
```

---

### Example 5: ML Prediction

```python
from src.ml.models import ensemble
import pandas as pd

# Initialize ensemble
ml_ensemble = ensemble.MLEnsemble()

# Prepare features
features_df = pd.DataFrame([reliance_features])

# Make prediction
prediction = ml_ensemble.predict(features_df)

print(f"Action: {prediction['action']}")
print(f"Confidence: {prediction['confidence']:.2f}")
```

---

### Example 6: Query Database

```python
import sqlite3
import pandas as pd

# Connect to database
conn = sqlite3.connect("data/nifty_bot.db")

# Get recent OHLCV data
df = pd.read_sql("""
    SELECT ticker, timestamp, close 
    FROM ohlcv 
    WHERE ticker = 'RELIANCE.NS'
    ORDER BY timestamp DESC 
    LIMIT 10
""", conn)

print(df)

# Get trade history
trades = pd.read_sql("""
    SELECT ticker, entry_ts, exit_ts, outcome_pct
    FROM pattern_memory
    ORDER BY entry_ts DESC
""", conn)

print(f"Total trades: {len(trades)}")
print(f"Win rate: {(trades['outcome_pct'] > 0).mean() * 100:.1f}%")

conn.close()
```

---

## 🎯 Key Concepts

### 1. NO FALLBACKS Philosophy

Argus is designed to work ONLY with real data:
- NSE API for real-time quotes
- yfinance for historical data
- RSS feeds for news sentiment
- NO mock data, NO simulated data, NO fallback values

If data is unavailable, the system:
- Logs the error
- Skips that stock for the cycle
- Continues with available data
- Does NOT use placeholder values

---

### 2. Continuous Learning

Every 5 minutes:
1. Check all open positions
2. Identify closed trades (stop-loss or target hit)
3. Calculate P&L for each closed trade
4. Extract features that led to the trade
5. Create training sample: (features, profit/loss label)
6. Add to training dataset
7. If enough data (30+ for XGBoost, 50+ for LSTM):
   - Retrain models
   - Save updated models
   - Log accuracy metrics
8. Send trade outcome to Mirofish for strategy optimization

This creates a feedback loop where the system learns from its own trading decisions.

---

### 3. Risk Management

**Position Sizing:**
- Max 5% of capital per trade
- Example: ₹50,000 capital → Max ₹2,500 per trade
- If stock price is ₹1,000 → Buy 2 shares

**Stop-Loss:**
- 4% below entry price
- Example: Entry at ₹1,000 → Stop-loss at ₹960
- Automatically closes position if hit

**Portfolio Limits:**
- Max 10 concurrent positions
- Prevents over-concentration
- Ensures diversification

**Risk Checks:**
- Every 60 seconds
- Monitors all positions
- Closes positions if stop-loss hit
- Logs all risk events

---

### 4. Feature Engineering

**Why 43 Features?**
- Technical (22): Capture price/volume patterns
- Fundamental (12): Capture company quality
- Sentiment (1): Capture market mood
- Macro (5): Capture market regime
- Derived (4): Capture relative performance

**Feature Naming Convention:**
- `t_*`: Technical indicators
- `f_*`: Fundamental metrics
- `m_*`: Macro indicators
- `d_*`: Derived features

**Feature Normalization:**
- Z-scores for fundamentals (sector-relative)
- Percentages for technical indicators
- -1 to +1 for sentiment
- 0 to 1 for normalized macro

---

### 5. ML Ensemble Strategy

**Why Two Models?**
- XGBoost: Good at classification (BUY/SELL/HOLD)
- LSTM: Good at time-series patterns
- Ensemble: Combines strengths of both

**Training Requirements:**
- XGBoost: 30+ data points (achievable in 2-3 hours)
- LSTM: 50+ trades (achievable in 1-2 weeks)

**Prediction Logic:**
- If both models agree → High confidence
- If models disagree → Low confidence (HOLD)
- Confidence threshold: 0.6 for trade execution

---

## 📚 Understanding Argus

### System Philosophy

Argus is built on three core principles:

1. **Data-Driven:** Every decision based on real market data
2. **Self-Learning:** Improves from its own trading experience
3. **Risk-Aware:** Never risks more than defined limits

---

### How Argus Makes Trading Decisions

```
Real Data → Features → ML Prediction → Risk Check → Trade Execution → Learn from Outcome
```

**Step-by-Step:**

1. **Data Collection (5-min cycle)**
   - Fetch NSE quotes for 100 stocks
   - Get FII/DII flows, VIX, indices
   - Fetch news for sentiment

2. **Feature Engineering**
   - Calculate 22 technical indicators per stock
   - Get 12 fundamental metrics
   - Score sentiment from news
   - Add 5 macro indicators
   - Calculate 4 derived features
   - Result: 43 features per stock

3. **ML Prediction**
   - Feed features to XGBoost → Class (0/1/2)
   - Feed features to LSTM → Probability
   - Combine predictions → Action + Confidence
   - Filter by confidence threshold (0.6)

4. **Signal Generation**
   - Apply technical confirmation
   - Check sector trends
   - Verify no conflicting signals
   - Generate BUY/SELL signals

5. **Risk Management**
   - Check available cash
   - Calculate position size (5% max)
   - Set stop-loss (4% below entry)
   - Set target (8% above entry, 2:1 R:R)
   - Verify max positions limit (10)

6. **Trade Execution**
   - Execute via paper broker
   - Log trade in database
   - Update portfolio
   - Set monitoring alerts

7. **Continuous Learning**
   - Monitor position every 5 minutes
   - Close if stop-loss or target hit
   - Calculate P&L
   - Extract entry features
   - Create training sample
   - Retrain ML models
   - Update Mirofish strategies

---

### What Makes Argus Different?

1. **Real Data Only:** No simulations, no fallbacks
2. **Continuous Learning:** Learns from every trade
3. **Multi-Source:** NSE + yfinance + news + macro
4. **Multi-Model:** XGBoost + LSTM ensemble
5. **Strategy Optimization:** Mirofish integration
6. **Full Transparency:** Dashboard shows everything
7. **Risk-First:** 4% stop-loss on every trade
8. **Automated:** Runs 24/7 without intervention

---

## 🚀 Current Status

**System:** ✅ LIVE & OPERATIONAL  
**Server:** <YOUR_VPS_HOST>  
**Process ID:** 613523  
**Dashboard:** http://<YOUR_VPS_HOST>:8501  
**Capital:** ₹50,000  
**Universe:** 100 Nifty stocks  
**Data Frequency:** Every 5 minutes  
**Database:** 7,678 OHLCV rows (6 months)  
**Features:** 3 rows (growing)  
**Trades:** 0 (will start when signals detected)  
**ML Models:** Ready to train (need 30 data points)  
**Mirofish:** Connected  
**Learning:** Active  

---

## 📞 Quick Reference

**Start System:**
```bash
cd ~/argus-bot
./venv/bin/python main.py
```

**Start Dashboard:**
```bash
./venv/bin/streamlit run src/dashboard/app.py --server.port 8501 --server.address 0.0.0.0
```

**Check Status:**
```bash
./monitor.sh
```

**View Logs:**
```bash
tail -f logs/trades.log
```

**Access Dashboard:**
```
http://<YOUR_VPS_HOST>:8501
```

**Database Location:**
```
data/nifty_bot.db
```

**ML Models:**
```
data/ml_models/xgboost_model.json
data/ml_models/lstm_model.h5
```

---

## 📝 Summary

Argus is a production-ready AI trading bot that:

- Analyzes 100 Nifty stocks every 5 minutes
- Uses 43 features (technical + fundamental + sentiment + macro)
- Predicts with XGBoost + LSTM ensemble
- Executes paper trades with strict risk management
- Learns continuously from trade outcomes
- Optimizes strategies via Mirofish
- Displays everything on a real-time dashboard

**The system is LIVE, learning, and ready to trade!**

---

**Document Version:** 1.0.0  
**Last Updated:** March 19, 2026  
**Author:** Argus Development Team  
**For:** the team & Team

---

