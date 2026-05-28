# 🤖 Argus — AI Trading Bot for the Indian Stock Market

Autonomous, paper-trading bot for the **Nifty 100**. Argus pulls real-time NSE data every 5 minutes, builds a 43-feature vector per stock, runs an XGBoost + LSTM ensemble, applies risk management, executes paper trades, and continuously retrains itself from realised outcomes. A separate Mirofish service can optionally optimise strategy weights.

> Educational / research project. Defaults to paper trading on a ₹50,000 simulated account. **Do not point this at real funds without a thorough review.**

---

## Architecture overview

```
┌─────────────────────────────────────────────────────────────────────┐
│  Data Ingestion (every 5 min during market hours)                   │
│   NSE API • yfinance • RSS news • macro feed (FII/DII, VIX)         │
└──────────────────────────┬──────────────────────────────────────────┘
                           ▼
┌─────────────────────────────────────────────────────────────────────┐
│  Feature Engineering — 43 features per stock                        │
│   22 technical • 12 fundamental • 1 sentiment • 5 macro • 3 derived │
└──────────────────────────┬──────────────────────────────────────────┘
                           ▼
┌─────────────────────────────────────────────────────────────────────┐
│  Machine Learning                                                   │
│   XGBoost (gradient boosting) • LSTM (sequence model) • Ensemble    │
│   Continuous learner retrains on realised trade outcomes            │
└──────────────────────────┬──────────────────────────────────────────┘
                           ▼
┌─────────────────────────────────────────────────────────────────────┐
│  Decision + Risk + Execution                                        │
│   Signal generator • 4% stop-loss • 5% max position size            │
│   Paper broker (₹50k) • Trade logger                                │
└──────────────────────────┬──────────────────────────────────────────┘
                           ▼
┌─────────────────────────────────────────────────────────────────────┐
│  Optimisation + Observability                                       │
│   Mirofish strategy optimiser • Streamlit dashboard • FastAPI       │
│   Telegram alerts • Rotating logs                                   │
└─────────────────────────────────────────────────────────────────────┘
```

Top-level layout:

| Path | Purpose |
| --- | --- |
| `main.py` | Entry point — boots DB, broker, scheduler |
| `bootstrap.py` | One-shot setup: DB schema, seed data, initial ML training |
| `config/` | Settings, indicator params, Nifty 100 list |
| `src/ingestion/` | NSE fetcher, macro feed, sentiment feed, scheduler |
| `src/processing/` | Technicals, fundamentals, NLP sentiment, feature builder |
| `src/ml/` | XGBoost + LSTM models, continuous learner |
| `src/ai/` | ML trainer, neural net, scanner, backtester |
| `src/decision/` | Trade selector, LLM evaluator, regime logic |
| `src/risk/` | Risk manager, stop loss, position sizing |
| `src/execution/` | Paper broker, order manager |
| `src/dashboard/` | Streamlit dashboard pages |
| `src/api/` | FastAPI server + REST endpoints |
| `src/mirofish/` | Mirofish strategy optimiser client |
| `frontend/` | Optional React dashboard |

A complete deep-dive lives in [`ARGUS_ARCHITECTURE.md`](ARGUS_ARCHITECTURE.md).

---

## Quickstart

### 1. Clone and configure

```bash
git clone https://github.com/AKSHAT34/argus-bot.git
cd argus-bot
cp .env.example .env
# fill in your API keys in .env (see Configuration below)
```

### 2. Run with Docker (recommended)

```bash
docker compose up -d --build
docker logs -f argus-bot
```

API: <http://localhost:8000>  
Streamlit dashboard: <http://localhost:8501>

### 3. Run locally with Python

```bash
python3.12 -m venv venv
source venv/bin/activate
pip install -r requirements.txt

# One-time bootstrap (creates DB, trains initial ML models)
python bootstrap.py

# Start the trading loop + scheduler
python main.py

# In another terminal, start the API + dashboard
uvicorn src.api.main:app --host 0.0.0.0 --port 8000
streamlit run src/dashboard/app.py --server.port 8501 --server.address 0.0.0.0
```

### 4. Frontend (optional React dashboard)

```bash
cd frontend
npm install
npm run dev
```

---

## Configuration

All secrets are loaded from `.env`. See `.env.example` for the full list — Argus skips a feed gracefully when its key is missing.

| Key | Used for |
| --- | --- |
| `ZERODHA_API_KEY` / `ZERODHA_API_SECRET` / `ZERODHA_ACCESS_TOKEN` | Zerodha Kite Connect (broker integration) |
| `INDSTOCKS_ACCESS_TOKEN` | IndStocks data feed |
| `TELEGRAM_BOT_TOKEN` / `TELEGRAM_CHAT_ID` | Trade and regime alerts |
| `REDDIT_CLIENT_ID` / `REDDIT_CLIENT_SECRET` | Social sentiment |
| `OLLAMA_API_URL` / `OLLAMA_MODEL` | Local LLM for sentiment + explainability |
| `MIROFISH_API_URL` | Optional strategy optimiser |

Trading parameters (capital, stop-loss, position size, ML thresholds, sector caps) live in `config/settings.py`. Stock universe is defined in `config/stocks.py`.

---

## Key features

- **5-minute scan loop** during market hours (9:15–15:30 IST), 30-min after-hours cycle, 60-second risk loop.
- **43-feature vector** combining technicals, fundamentals, sentiment, macro and derived signals.
- **XGBoost + LSTM ensemble** with confidence-weighted voting; falls back to numpy-based LSTM on CPUs without AVX.
- **Continuous learner** records features → outcomes for every closed trade and retrains models in place.
- **Risk management** with 4% hard stop, 5% per-position cap, daily-loss circuit, weekly drawdown breaker.
- **Paper broker** with persistent positions across restarts (SQLite-backed state).
- **Mirofish integration** for swarm-intelligence strategy optimisation.
- **Streamlit + FastAPI dashboards** showing portfolio, signals, ML performance, sector breakdown.
- **Daily report generator** (`daily_report.py`) producing Markdown summaries of trades and regime.

---

## API

The bot exposes a FastAPI server on port `8000`. Public endpoints are read-only and CORS-open; write methods are blocked from external IPs by middleware.

```bash
curl http://localhost:8000/api/dashboard
curl http://localhost:8000/api/decision-log
curl http://localhost:8000/api/stock/RELIANCE
```

---

## Deployment

Edit `argus.service` and `deploy.sh` for your VPS layout (defaults assume `/root/argus-bot`). The Dockerfile + `docker-compose.yml` give you a one-command setup. Mirofish is optional — uncomment its block in `docker-compose.yml` and supply your own `ZEP_API_KEY`.

---

## Disclaimer

This project is for **educational and research purposes only**. It is not financial advice. Default capital is a paper account of ₹50,000. Trading equities with real money is risky and you can lose your entire balance. The authors accept no liability for any losses incurred from using this code.


## Project status

Sibling project to Zeus — started in late 2023 to apply the same ensemble approach to Indian equities, with NSE-specific feeds (FII/DII flows, India VIX) and Mirofish strategy optimisation. Iterated through 2024–2025. First open-sourced May 2026.

## License

MIT — see [LICENSE](LICENSE).
