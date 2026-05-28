from fastapi import APIRouter
from src.research.market_regime import MarketRegime
from src.universe.screener import StockUniverse, StockUniverse as Screener
from src.ml.models.ensemble import ensemble_scorer
from src.processing.technical import compute_all_indicators
import pandas as pd
import numpy as np

router = APIRouter()

# --- Services (Singleton-ish for prototype) ---
market_regime_service = MarketRegime()
stock_screener = StockUniverse() 
# Inject mock fetcher if needed, or rely on defaults. 
# For prototype demo, we might need a fetcher that returns something valid if yfinance fails.
# We'll handle this dynamically.

@router.get("/market-regime")
def get_market_regime():
    """Returns the current market regime analysis."""
    try:
        data = market_regime_service.determine_regime()
        return data
    except Exception as e:
        return {"error": str(e)}

@router.get("/universe")
def get_universe():
    """Returns the filtered stock universe."""
    tickers = stock_screener.get_universe() 
    # In a real app, we'd return more metadata per ticker
    return {"tickers": tickers, "count": len(tickers)}

@router.get("/signals")
def get_signals():
    """
    Generates signals for a sample of the universe using the ensemble scorer.
    Computes technical features and scores via ML ensemble.
    """
    results = []

    # Run on top 3 stocks for demo speed
    sample_tickers = stock_screener.get_universe()[:3]

    import yfinance as yf

    for ticker in sample_tickers:
        try:
            df = yf.download(ticker, period="1y", progress=False)
            if 'Close' in df.columns:
                if isinstance(df.columns, pd.MultiIndex):
                    df.columns = df.columns.get_level_values(0)

            stock_data = df

            # Compute features and score via ensemble
            features = compute_all_indicators(stock_data)
            score_result = ensemble_scorer.score(features)
            confidence = score_result.get("confidence_score", 0.5)

            if confidence > 0.6:
                signal = "BUY"
                reason = f"Ensemble confidence {confidence:.2f} above threshold"
            elif confidence < 0.4:
                signal = "SELL"
                reason = f"Ensemble confidence {confidence:.2f} below threshold"
            else:
                signal = "HOLD"
                reason = f"Ensemble confidence {confidence:.2f} neutral"

            if signal != "HOLD":
                results.append({
                    "ticker": ticker,
                    "strategy": "Ensemble",
                    "signal": signal,
                    "conviction": round(confidence, 2),
                    "reason": reason,
                    "details": str(score_result)
                })

        except Exception as e:
            print(f"Error processing {ticker}: {e}")

    if not results:
        print("No signals found from real market data")

    return {"results": results, "count": len(results)}

from src.backtest.batch_runner import BatchRunner
import threading
from datetime import datetime, timedelta

# Global runner instance
batch_runner = BatchRunner()

# Store for latest scan results
latest_scan_results = {
    "timestamp": None,
    "market_regime": None,
    "stock_suggestions": [],
    "strategy_allocation": {}
}

@router.post("/backtest/run")
def run_backtest():
    """
    Triggers a batch backtest on 10 stocks.
    """
    results = batch_runner.run_batch()
    return {"status": "Complete", "results": results}

@router.get("/backtest/results")
def get_backtest_results():
    """
    Returns the latest backtest/learning results.
    """
    results = batch_runner.get_results()
    return {"results": results}

@router.post("/scan")
def scan_market():
    """
    Performs a full market scan:
    1. Fetches market regime
    2. Runs batch backtest on all stocks
    3. Generates AI recommendations with potential returns
    """
    global latest_scan_results
    
    import yfinance as yf
    
    # 1. Get Market Regime
    try:
        regime_data = market_regime_service.determine_regime()
    except Exception as e:
        regime_data = {"regime": "Unknown", "trend": "Unknown", "volatility": "Unknown", "error": str(e)}
    
    # 2. Run batch backtest to get best strategy per stock
    backtest_results = batch_runner.run_batch()
    
    # 3. Calculate potential returns and generate suggestions
    stock_suggestions = []
    for result in backtest_results:
        ticker = result.get("ticker", "")
        best_strat = result.get("best_strategy", "None")
        return_pct = result.get("return_pct", 0.0)
        cagr = result.get("cagr", 0.0)
        
        # Calculate potential returns (extrapolate from historical CAGR)
        # These are simplified projections
        annual_return = cagr if cagr != 0 else return_pct
        potential_1m = round(annual_return / 12, 2)
        potential_3m = round(annual_return / 4, 2)
        potential_1y = round(annual_return, 2)
        
        # Determine recommendation
        if return_pct > 5:
            recommendation = "BUY"
            conviction = min(0.9, 0.5 + (return_pct / 100))
        elif return_pct < -5:
            recommendation = "SELL"
            conviction = min(0.9, 0.5 + (abs(return_pct) / 100))
        else:
            recommendation = "HOLD"
            conviction = 0.4
        
        # Generate reason
        if recommendation == "BUY":
            reason = f"{best_strat} shows strong historical performance with {return_pct:.1f}% return."
        elif recommendation == "SELL":
            reason = f"Poor performance with {best_strat}. Consider exiting."
        else:
            reason = "Neutral outlook. Wait for clearer signals."
        
        stock_suggestions.append({
            "ticker": ticker,
            "recommendation": recommendation,
            "best_strategy": best_strat,
            "conviction": round(conviction, 2),
            "potential_returns": {
                "1M": potential_1m,
                "3M": potential_3m,
                "1Y": potential_1y
            },
            "reason": reason,
            "historical_return": round(return_pct, 2),
            "drawdown": result.get("drawdown", 0.0),
            "trades": result.get("trades", 0)
        })
    
    # Sort by conviction (highest first)
    stock_suggestions.sort(key=lambda x: x["conviction"], reverse=True)
    
    # Store results
    latest_scan_results = {
        "timestamp": datetime.now().isoformat(),
        "market_regime": regime_data,
        "stock_suggestions": stock_suggestions,
        "strategy_allocation": {}
    }
    
    return latest_scan_results

@router.get("/recommendations")
def get_recommendations():
    """
    Returns the latest scan results with AI recommendations.
    """
    if latest_scan_results["timestamp"] is None:
        return {"error": "No scan performed yet. Please run /api/scan first."}
    return latest_scan_results

# --- Real-Time Price Endpoints ---
from src.data.indstocks_client import indstocks_client

@router.get("/prices")
def get_realtime_prices():
    """
    Get real-time prices for all stocks in the universe.
    Uses INDstocks API if access token is available, otherwise falls back to demo data.
    """
    tickers = stock_screener.get_universe()
    quotes = indstocks_client.get_full_quotes(tickers)
    
    return {
        "timestamp": datetime.now().isoformat(),
        "source": "indstocks" if not indstocks_client.demo_mode else "demo",
        "prices": quotes
    }

@router.get("/prices/{ticker}")
def get_ticker_price(ticker: str):
    """
    Get real-time price for a specific ticker.
    """
    # Ensure proper format
    if not ticker.endswith(".NS"):
        ticker = f"{ticker}.NS"
    
    quotes = indstocks_client.get_full_quotes([ticker])
    
    if ticker in quotes:
        return {
            "ticker": ticker,
            "source": "indstocks" if not indstocks_client.demo_mode else "demo",
            **quotes[ticker]
        }
    return {"error": f"Could not fetch price for {ticker}"}

# --- Portfolio Endpoints ---

@router.get("/portfolio/holdings")
def get_portfolio_holdings():
    """
    Get user's equity holdings from Demat account.
    Requires valid INDstocks access token.
    """
    data = indstocks_client.get_holdings()
    return data

@router.get("/portfolio/positions")
def get_portfolio_positions(segment: str = "equity", product: str = "cnc"):
    """
    Get user's open positions.
    segment: "equity" or "derivative"
    product: "cnc", "intraday", or "margin"
    """
    data = indstocks_client.get_positions(segment=segment, product=product)
    return data

@router.get("/portfolio/funds")
def get_account_funds():
    """
    Get user's account funds/balance.
    """
    data = indstocks_client.get_funds()
    return data

@router.get("/user/profile")
def get_user_profile():
    """
    Get user profile information.
    """
    data = indstocks_client.get_user_profile()
    return data

@router.get("/portfolio/summary")
def get_portfolio_summary():
    """
    Get complete portfolio summary including holdings, funds, and user info.
    """
    holdings = indstocks_client.get_holdings()
    funds = indstocks_client.get_funds()
    profile = indstocks_client.get_user_profile()
    
    return {
        "timestamp": datetime.now().isoformat(),
        "is_live": not indstocks_client.demo_mode,
        "holdings": holdings,
        "funds": funds,
        "profile": profile
    }

@router.get("/portfolio/mutual-funds")
def get_mutual_funds():
    """
    Get user's mutual fund holdings.
    Attempts to fetch from INDmoney API, falls back to demo data.
    """
    data = indstocks_client.get_mutual_funds()
    return {
        "timestamp": datetime.now().isoformat(),
        "is_live": not indstocks_client.demo_mode and "source" not in str(data),
        **data
    }

@router.get("/portfolio/us-stocks")
def get_us_stocks():
    """
    Get user's US stock holdings.
    Attempts to fetch from INDmoney API, falls back to demo data.
    """
    data = indstocks_client.get_us_stocks()
    return {
        "timestamp": datetime.now().isoformat(),
        "is_live": not indstocks_client.demo_mode and "source" not in str(data),
        **data
    }

@router.get("/portfolio/complete")
def get_complete_portfolio():
    """
    Get complete portfolio: Indian equities + Mutual Funds + US Stocks + Funds.
    """
    data = indstocks_client.get_complete_portfolio()
    return {
        "timestamp": datetime.now().isoformat(),
        **data
    }

# --- Advanced AI Scanner Endpoints ---
from src.ai.scanner import ai_scanner

@router.post("/ai-scan")
def run_ai_scan():
    """
    Run the advanced AI market scanner.
    This performs:
    1. News fetching from multiple sources
    2. Technical analysis on 30 stocks
    3. Multi-strategy evaluation (RSI, MACD, Bollinger, Volume, Trend)
    4. 20%+ swing trade potential calculation
    5. AI-based stock ranking and recommendations
    """
    results = ai_scanner.run_full_scan()
    return results

@router.get("/ai-scan/status")
def get_scan_status():
    """Get the current progress of the AI scanner."""
    return {
        "progress_log": ai_scanner.progress_log,
        "is_running": len(ai_scanner.progress_log) > 0 and "completed" not in str(ai_scanner.progress_log[-1].get("status", ""))
    }

@router.get("/ai-scan/latest")
def get_latest_scan():
    """Get the most recent scan results."""
    if not ai_scanner.progress_log:
        return {"error": "No scan has been run yet. POST to /api/ai-scan to start."}
    return {
        "progress_log": ai_scanner.progress_log,
        "completed": len(ai_scanner.progress_log) > 0
    }


# --- ML Training System Endpoints ---
from src.ai.ml_trainer import daily_scheduler, prediction_tracker, weight_optimizer
from src.ai.neural_ml import neural_predictor

@router.get("/training/status")
def get_training_status():
    """Get current ML training system status."""
    return daily_scheduler.get_training_status()

@router.post("/training/run")
def run_training_now():
    """Run training validation immediately."""
    result = daily_scheduler.run_now()
    return {"status": "Training complete", "result": result}

@router.post("/training/start-scheduler")
def start_training_scheduler():
    """Start the daily automatic training scheduler."""
    daily_scheduler.start_scheduler()
    return {"status": "Scheduler started", "next_run": "09:00 IST daily"}

@router.post("/training/stop-scheduler")
def stop_training_scheduler():
    """Stop the daily scheduler."""
    daily_scheduler.stop_scheduler()
    return {"status": "Scheduler stopped"}

@router.get("/training/stats")
def get_training_stats():
    """Get prediction tracking statistics."""
    return prediction_tracker.get_stats()

@router.get("/training/weights")
def get_ml_weights():
    """Get current optimized ML weights."""
    return weight_optimizer.get_weights()

@router.get("/training/predictions")
def get_all_predictions():
    """Get all tracked predictions."""
    return {
        "predictions": prediction_tracker.predictions[-50:],  # Last 50
        "total": len(prediction_tracker.predictions)
    }

@router.post("/training/record-scan")
def record_scan_predictions():
    """Record predictions from the last scan for tracking."""
    from src.ai.scanner import ai_scanner
    
    # Get timeframe recommendations from last scan
    # This would be called automatically after each scan
    results = ai_scanner.run_full_scan()
    
    recorded = []
    if results.get("timeframe_recommendations"):
        for key, rec in results["timeframe_recommendations"].items():
            pred_id = prediction_tracker.record_prediction(rec)
            recorded.append({"id": pred_id, "ticker": rec.get("ticker")})
    
    return {
        "status": "Recorded",
        "predictions_recorded": len(recorded),
        "recorded": recorded,
        "total_tracked": prediction_tracker.accuracy_history["total_predictions"]
    }

@router.get("/training/hourly")
def get_hourly_tracking():
    """Get hourly price tracking for pending predictions."""
    results = prediction_tracker.track_hourly_progress()
    return {
        "is_market_hours": prediction_tracker.is_market_hours(),
        **results
    }

@router.post("/training/validate-now")
def validate_predictions_now():
    """Run validation immediately."""
    results = prediction_tracker.validate_predictions()
    return {
        "status": "Validation complete",
        "results": results,
        "updated_stats": prediction_tracker.get_stats()
    }

@router.post("/training/investment")
def save_investment(data: dict):
    """Save investment amount and buying price for a prediction."""
    prediction_id = data.get("prediction_id")
    amount = data.get("amount")
    buying_price = data.get("buying_price")
    
    # Find and update the prediction
    for pred in prediction_tracker.predictions:
        if pred["id"] == prediction_id:
            pred["invested_amount"] = amount
            pred["buying_price"] = buying_price
            prediction_tracker._save_predictions()
            return {
                "status": "Investment saved",
                "prediction_id": prediction_id,
                "amount": amount,
                "buying_price": buying_price
            }
    
    return {"error": "Prediction not found"}

# --- Neural Network ML Endpoints ---

@router.get("/neural/status")
def get_neural_status():
    """Get neural network model status."""
    return neural_predictor.get_status()

@router.post("/neural/train")
def train_neural_network(epochs: int = 100):
    """Train the neural network on accumulated data."""
    result = neural_predictor.train_model(epochs=epochs)
    return result

@router.post("/neural/predict")
def neural_predict(data: dict):
    """Get neural network win probability for a prediction."""
    win_prob = neural_predictor.predict_win_probability(data)
    return {
        "ticker": data.get("ticker"),
        "neural_win_probability": win_prob,
        "neural_confidence": "High" if win_prob > 70 else ("Medium" if win_prob > 50 else "Low")
    }

@router.get("/training/predictions/deduplicated")
def get_deduplicated_predictions():
    """Get predictions deduplicated by ticker (latest per stock, preserving investment data)."""
    all_predictions = prediction_tracker.predictions
    
    # Group by ticker, keep latest but preserve investment data
    deduplicated = {}
    for pred in all_predictions:
        ticker = pred.get("ticker")
        if ticker:
            if ticker in deduplicated:
                # Keep latest, but preserve investment data from any version
                existing = deduplicated[ticker]
                if existing.get("invested_amount") and not pred.get("invested_amount"):
                    pred["invested_amount"] = existing["invested_amount"]
                    pred["buying_price"] = existing.get("buying_price")
            deduplicated[ticker] = pred
    
    return {
        "predictions": list(deduplicated.values()),
        "total_unique": len(deduplicated),
        "total_all": len(all_predictions)
    }

# --- ML Pipeline Endpoints ---
from src.ai.ml_pipeline import ml_pipeline

@router.get("/ml/status")
def get_ml_pipeline_status():
    """Get comprehensive ML pipeline status."""
    return ml_pipeline.get_status()

@router.post("/ml/train")
def run_ml_training_cycle():
    """Run full ML training cycle (weight optimizer + neural network)."""
    result = ml_pipeline.full_training_cycle()
    return result

@router.get("/ml/weights")
def get_ml_optimized_weights():
    """Get current ML-optimized scoring weights."""
    return {
        "weights": ml_pipeline.get_optimized_weights(),
        "default_weights": ml_pipeline.weight_optimizer.DEFAULT_WEIGHTS
    }

@router.get("/ml/scheduler")
def get_scheduler_status():
    """Get ML scheduler status."""
    return ml_pipeline.get_scheduler_status()

@router.post("/ml/scheduler/start")
def start_ml_scheduler():
    """Start the 20-minute ML training scheduler."""
    return ml_pipeline.start_scheduler()

@router.post("/ml/scheduler/stop")
def stop_ml_scheduler():
    """Stop the ML training scheduler."""
    return ml_pipeline.stop_scheduler()

# --- Zerodha Integration ---
from src.data.zerodha_client import zerodha_client

@router.get("/zerodha/login-url")
def get_zerodha_login():
    """Get the Zerodha login URL."""
    return {"url": zerodha_client.get_login_url()}

@router.post("/zerodha/auth")
def authenticate_zerodha(request_token: str):
    """Authenticate with Zerodha using request token."""
    return zerodha_client.generate_session(request_token)

@router.get("/zerodha/holdings")
def get_zerodha_holdings():
    """Get real portfolio holdings from Zerodha."""
    return zerodha_client.get_holdings()

@router.get("/zerodha/positions")
def get_zerodha_positions():
    """Get real positions from Zerodha."""
    return zerodha_client.get_positions()

@router.get("/zerodha/margins")
def get_zerodha_margins():
    """Get account margins from Zerodha."""
    return zerodha_client.get_margins()

@router.get("/zerodha/profile")
def get_zerodha_profile():
    """Get user profile from Zerodha."""
    return zerodha_client.get_profile()

@router.get("/zerodha/status")
def get_zerodha_status():
    """Check if Zerodha is connected."""
    return {"connected": zerodha_client.is_authenticated()}

# --- Zerodha Order Management ---
@router.post("/zerodha/orders/place")
def place_zerodha_order(order: dict):
    """Place a new order on Zerodha."""
    return zerodha_client.place_order(
        tradingsymbol=order.get("tradingsymbol"),
        transaction_type=order.get("transaction_type"),
        quantity=order.get("quantity"),
        order_type=order.get("order_type", "MARKET"),
        product=order.get("product", "CNC"),
        price=order.get("price"),
        trigger_price=order.get("trigger_price"),
        exchange=order.get("exchange", "NSE")
    )

@router.put("/zerodha/orders/{order_id}")
def modify_zerodha_order(order_id: str, params: dict):
    """Modify an open order."""
    return zerodha_client.modify_order(
        order_id=order_id,
        quantity=params.get("quantity"),
        price=params.get("price"),
        trigger_price=params.get("trigger_price"),
        order_type=params.get("order_type")
    )

@router.delete("/zerodha/orders/{order_id}")
def cancel_zerodha_order(order_id: str):
    """Cancel an open order."""
    return zerodha_client.cancel_order(order_id)

@router.get("/zerodha/orders")
def get_zerodha_orders():
    """Get order book."""
    return zerodha_client.get_orders()

# --- GTT (Good Till Triggered) Endpoints ---

@router.post("/zerodha/gtt/place")
def place_gtt_order(gtt: dict):
    """
    Place a GTT OCO (One Cancels Other) order.
    Required fields: tradingsymbol, exchange, quantity, last_price, stoploss_price, target_price
    Optional: product (default: CNC)
    """
    return zerodha_client.place_gtt_oco(
        tradingsymbol=gtt.get("tradingsymbol"),
        exchange=gtt.get("exchange", "NSE"),
        quantity=gtt.get("quantity"),
        last_price=gtt.get("last_price"),
        stoploss_price=gtt.get("stoploss_price"),
        target_price=gtt.get("target_price"),
        product=gtt.get("product", "CNC")
    )

@router.get("/zerodha/gtt")
def get_gtt_orders():
    """Get all active GTT orders."""
    return zerodha_client.get_gtts()

@router.delete("/zerodha/gtt/{trigger_id}")
def cancel_gtt_order(trigger_id: int):
    """Cancel a GTT order."""
    return zerodha_client.cancel_gtt(trigger_id)

# --- Live Dashboard Endpoint ---

@router.get("/dashboard")
def get_dashboard():
    """Full dashboard with current prices, unrealised P&L, portfolio value."""
    import sqlite3, json, os
    from config.settings import DB_PATH, INITIAL_CAPITAL

    conn = sqlite3.connect(DB_PATH)
    open_rows = conn.execute(
        "SELECT trade_id, ticker, entry_ts, features_json, strategy_tag, regime "
        "FROM pattern_memory WHERE exit_ts IS NULL ORDER BY entry_ts"
    ).fetchall()
    closed_rows = conn.execute(
        "SELECT trade_id, ticker, entry_ts, exit_ts, outcome_pct, strategy_tag, regime, "
        "features_json, entry_price, exit_price "
        "FROM pattern_memory WHERE exit_ts IS NOT NULL ORDER BY exit_ts DESC LIMIT 50"
    ).fetchall()
    macro_row = conn.execute("SELECT * FROM macro ORDER BY date DESC LIMIT 1").fetchone()
    feature_count = conn.execute("SELECT COUNT(DISTINCT ticker) FROM features").fetchone()[0]
    conn.close()

    positions = []
    total_invested = 0
    total_current_value = 0
    total_unrealised_pnl = 0
    ist_offset = timedelta(hours=5, minutes=30)

    if open_rows:
        import yfinance as yf
        tickers = list(set(r[1] for r in open_rows))
        try:
            price_data = yf.download(tickers, period="1d", progress=False, group_by="ticker")
        except Exception:
            price_data = pd.DataFrame()

        for r in open_rows:
            feat = json.loads(r[3]) if r[3] else {}
            entry = feat.get("entry_price", 0)
            ticker = r[1]
            current_price = entry
            try:
                if len(tickers) > 1 and not price_data.empty:
                    tdf = price_data[ticker]
                elif not price_data.empty:
                    tdf = price_data
                else:
                    tdf = pd.DataFrame()
                if isinstance(tdf.columns, pd.MultiIndex):
                    tdf.columns = tdf.columns.get_level_values(0)
                if not tdf.empty:
                    current_price = float(tdf["Close"].dropna().iloc[-1])
            except Exception:
                pass
            qty = feat.get("qty", 1)
            pnl_pct = ((current_price - entry) / entry) * 100 if entry > 0 else 0
            pnl_abs = (current_price - entry) * qty
            total_current_value += current_price * qty
            total_unrealised_pnl += pnl_abs
            total_invested += entry * qty
            days_held = 0
            try:
                days_held = (datetime.now() - datetime.fromisoformat(r[2])).days
            except Exception:
                pass
            entry_ist = ""
            try:
                entry_ist = (datetime.fromisoformat(r[2]) + ist_offset).strftime("%Y-%m-%d %H:%M")
            except Exception:
                entry_ist = r[2][:16] if r[2] else ""
            positions.append({
                "trade_id": r[0], "ticker": ticker, "entry_ts": entry_ist,
                "qty": qty,
                "entry_price": round(entry, 2), "current_price": round(current_price, 2),
                "pnl_pct": round(pnl_pct, 2), "pnl_abs": round(pnl_abs, 2),
                "invested": round(entry * qty, 2), "current_value": round(current_price * qty, 2),
                "strategy": r[4] or "SIGNAL", "regime": r[5] or "", "days_held": days_held,
            })

    closed = []
    realised_pnl = 0
    wins = 0
    losses = 0
    total_gain = 0
    total_loss = 0
    ist_offset = timedelta(hours=5, minutes=30)
    for r in closed_rows:
        pnl = r[4] or 0
        realised_pnl += pnl
        # Use proper columns, fallback to features_json
        entry_price = r[8] if len(r) > 8 and r[8] else 0
        exit_price = r[9] if len(r) > 9 and r[9] else 0
        if entry_price == 0:
            feat_c = json.loads(r[7]) if len(r) > 7 and r[7] else {}
            entry_price = feat_c.get("entry_price", 0)
        if exit_price == 0 and entry_price > 0:
            exit_price = round(entry_price * (1 + pnl / 100), 2)
        # P&L amount = entry_price * outcome_pct / 100 (consistent with realised_pnl)
        pnl_amount = round(entry_price * (pnl / 100), 2) if entry_price > 0 else 0
        if pnl > 0:
            wins += 1
            total_gain += pnl_amount
        else:
            losses += 1
            total_loss += pnl_amount
        # Convert timestamps to IST
        entry_ist = ""
        exit_ist = ""
        try:
            entry_ist = (datetime.fromisoformat(r[2]) + ist_offset).strftime("%Y-%m-%d %H:%M")
        except Exception:
            entry_ist = r[2][:16] if r[2] else ""
        try:
            exit_ist = (datetime.fromisoformat(r[3]) + ist_offset).strftime("%Y-%m-%d %H:%M")
        except Exception:
            exit_ist = r[3][:16] if r[3] else ""
        closed.append({
            "trade_id": r[0], "ticker": r[1],
            "entry_ts": entry_ist, "exit_ts": exit_ist,
            "pnl_pct": round(pnl, 2),
            "entry_price": round(entry_price, 2),
            "exit_price": round(exit_price, 2),
            "pnl_amount": round(pnl_amount, 2),
            "strategy": r[5] or "", "regime": r[6] or "",
        })

    win_rate = round(wins / (wins + losses) * 100, 1) if (wins + losses) > 0 else 0

    # Portfolio value = Cash + Unrealised P&L + Realised P&L
    # Cash starts at INITIAL_CAPITAL, reduced by currently invested amount
    # Realised P&L comes from closed trades (stored as outcome_pct on entry_price)
    realised_pnl_abs = 0
    for r in closed_rows:
        pnl_pct = r[4] or 0
        # Reconstruct absolute P&L from percentage and entry price
        feat_c = json.loads(r[7]) if len(r) > 7 and r[7] else {} if hasattr(r, '__len__') and len(r) > 7 else {}
        entry_p = feat_c.get("entry_price", 0) if isinstance(feat_c, dict) else 0
        realised_pnl_abs += entry_p * (pnl_pct / 100)

    # Fetch full closed trades with features for accurate realised P&L
    conn2 = sqlite3.connect(DB_PATH)
    all_closed = conn2.execute(
        "SELECT outcome_pct, features_json FROM pattern_memory WHERE exit_ts IS NOT NULL"
    ).fetchall()
    conn2.close()
    realised_pnl_abs = 0
    for row in all_closed:
        pct = row[0] or 0
        feat = json.loads(row[1]) if row[1] else {}
        ep = feat.get("entry_price", 0)
        realised_pnl_abs += ep * (pct / 100)

    cash = INITIAL_CAPITAL - total_invested + realised_pnl_abs
    portfolio_value = cash + total_current_value

    # Deduct simulated fees from portfolio value for net calculation
    # Fees: brokerage (buy+sell per trade) + STT + slippage
    from config.settings import BROKERAGE_PER_ORDER, ROUND_TRIP_CHARGES_PCT, SLIPPAGE_PCT
    open_count_fees = len(positions)
    closed_count_fees = len(all_closed)
    total_orders = open_count_fees + (closed_count_fees * 2)  # open=buy only, closed=buy+sell
    total_brokerage = total_orders * BROKERAGE_PER_ORDER

    # STT on all invested (open = buy side, closed = full round trip)
    total_entry_value = 0
    for row in all_closed:
        feat = json.loads(row[1]) if row[1] else {}
        total_entry_value += feat.get("entry_price", 0)
    total_entry_value += total_invested  # add open positions

    total_stt = total_entry_value * ROUND_TRIP_CHARGES_PCT
    total_slippage = total_entry_value * SLIPPAGE_PCT * 2
    total_fees = round(total_brokerage + total_stt + total_slippage, 2)

    # Net values
    net_realised_pnl = realised_pnl_abs - total_fees
    net_portfolio_value = portfolio_value - total_fees
    net_return_pct = round((net_portfolio_value - INITIAL_CAPITAL) / INITIAL_CAPITAL * 100, 2)

    macro = {}
    if macro_row:
        macro = {
            "date": macro_row[0], "vix": macro_row[1], "fii_net": macro_row[2],
            "dii_net": macro_row[3], "nifty_close": macro_row[4],
            "usdinr": macro_row[5], "crude_usd": macro_row[6],
        }

    mirofish_data = {}
    try:
        mf_file = os.path.join(os.path.dirname(__file__), "..", "..", "data", "mirofish_latest.json")
        if os.path.exists(mf_file):
            with open(mf_file) as f:
                mirofish_data = json.load(f)
    except Exception:
        pass

    # LLM reasoning (recent trade analysis)
    llm_reasoning = []
    try:
        from src.decision.llm_reasoner import get_recent_reasoning
        llm_reasoning = get_recent_reasoning(5)
    except Exception:
        pass

    # Fees calculation (already done above for net values)

    return {
        "timestamp": datetime.now().isoformat(),
        "portfolio": {
            "initial_capital": INITIAL_CAPITAL, "cash": round(cash, 2),
            "invested": round(total_invested, 2), "current_value": round(total_current_value, 2),
            "portfolio_value": round(net_portfolio_value, 2),
            "unrealised_pnl": round(total_unrealised_pnl, 2),
            "realised_pnl": round(net_realised_pnl, 2),
            "total_return_pct": net_return_pct,
        },
        "positions": {"open": positions, "open_count": len(positions)},
        "trades": {
            "closed": closed, "closed_count": len(closed), "wins": wins,
            "losses": losses, "win_rate": win_rate, "total_pnl_pct": round(realised_pnl, 2),
            "total_gain": round(total_gain, 2), "total_loss": round(total_loss, 2),
            "net_gain": round(total_gain + total_loss, 2),
        },
        "market": macro,
        "mirofish": {
            "sector_sentiment": mirofish_data.get("sector_sentiment", {}),
            "posts_count": mirofish_data.get("posts_count", 0),
            "last_run": mirofish_data.get("timestamp", "never"),
        },
        "llm_reasoning": llm_reasoning,
        "fees": {
            "total_fees": total_fees,
            "brokerage": round(total_brokerage, 2),
            "stt_charges": round(total_stt, 2),
            "slippage": round(total_slippage, 2),
            "total_orders": total_orders,
        },
        "system": {
            "features_tickers": feature_count,
            "status": "active",
            "ai_components": {
                "finbert": True,
                "multi_timeframe": True,
                "correlation_graph": True,
                "lstm_predictor": False,
                "rl_sizer": False,
                "llm_reasoner": bool(os.getenv("DEEPSEEK_API_KEY")),
            },
        },
    }


@router.get("/stock/{ticker}")
def get_stock_detail(ticker: str):
    """Detailed stock view: features, reasoning, why Argus picked it."""
    import sqlite3, json, os
    from config.settings import DB_PATH
    from config.stocks import get_sector

    if not ticker.endswith(".NS"):
        ticker = ticker + ".NS"

    conn = sqlite3.connect(DB_PATH)

    # Get trade info
    trade = conn.execute(
        "SELECT trade_id, ticker, entry_ts, exit_ts, outcome_pct, strategy_tag, "
        "regime, features_json FROM pattern_memory WHERE ticker = ? "
        "ORDER BY entry_ts DESC LIMIT 1", (ticker,)
    ).fetchone()

    if not trade:
        conn.close()
        return {"error": f"No trade found for {ticker}"}

    features = json.loads(trade[7]) if trade[7] else {}
    entry_price = features.get("entry_price", 0)

    # Current price
    current_price = entry_price
    try:
        import yfinance as yf
        data = yf.download(ticker, period="1d", progress=False)
        if not data.empty:
            if isinstance(data.columns, pd.MultiIndex):
                data.columns = data.columns.get_level_values(0)
            current_price = float(data["Close"].dropna().iloc[-1])
    except Exception:
        pass

    pnl_pct = ((current_price - entry_price) / entry_price * 100) if entry_price > 0 else 0

    # Categorize features for display
    technical = {k: round(v, 4) if isinstance(v, float) else v
                 for k, v in features.items() if k.startswith("t_")}
    fundamental = {k: round(v, 4) if isinstance(v, float) else v
                   for k, v in features.items() if k.startswith("f_")}
    macro = {k: round(v, 4) if isinstance(v, float) else v
             for k, v in features.items() if k.startswith("m_")}
    derived = {k: round(v, 4) if isinstance(v, float) else v
               for k, v in features.items() if k.startswith("d_")}

    # Build "why picked" reasoning from features
    reasons = []
    rsi = features.get("t_rsi", 50)
    if rsi < 35:
        reasons.append(f"RSI oversold at {rsi:.1f} — potential bounce")
    elif rsi > 65:
        reasons.append(f"RSI strong momentum at {rsi:.1f}")

    macd_sig = features.get("t_macd_signal", 0)
    if macd_sig > 0:
        reasons.append("MACD bullish crossover")
    elif macd_sig < 0:
        reasons.append("MACD bearish — contrarian entry")

    ema_sig = features.get("t_ema_signal", 0)
    if ema_sig > 0:
        reasons.append("EMA trend aligned bullish")

    st_sig = features.get("t_supertrend_signal", 0)
    if st_sig > 0:
        reasons.append("Supertrend buy signal active")

    bb = features.get("t_bb_position", 50)
    if bb < 20:
        reasons.append(f"Near Bollinger lower band ({bb:.0f}%) — oversold")
    elif bb > 80:
        reasons.append(f"Near Bollinger upper band ({bb:.0f}%) — momentum")

    vol = features.get("t_volume_ratio", 1)
    if vol > 1.5:
        reasons.append(f"Volume surge {vol:.1f}x average")

    sent = features.get("sentiment_score", 0)
    if sent > 0.3:
        reasons.append(f"Positive news sentiment ({sent:.2f})")
    elif sent < -0.3:
        reasons.append(f"Negative sentiment ({sent:.2f}) — contrarian")

    prox = features.get("d_52w_proximity", 0)
    if prox < -0.5:
        reasons.append("Near 52-week low — value opportunity")
    elif prox > 0.5:
        reasons.append("Near 52-week high — momentum play")

    growth = features.get("f_growth_score", 0)
    quality = features.get("f_quality_score", 0)
    value = features.get("f_value_score", 0)
    if growth > 0.5:
        reasons.append(f"Strong growth score ({growth:.2f})")
    if quality > 0.5:
        reasons.append(f"High quality score ({quality:.2f})")
    if value > 0.5:
        reasons.append(f"Attractive valuation ({value:.2f})")

    if not reasons:
        reasons.append("Ensemble confidence above threshold — multi-signal alignment")

    # LLM reasoning if available
    llm = None
    try:
        llm_row = conn.execute(
            "SELECT reasoning, confidence_adj, risk_flag, timestamp "
            "FROM llm_reasoning WHERE ticker = ? ORDER BY id DESC LIMIT 1",
            (ticker,)
        ).fetchone()
        if llm_row:
            llm = {
                "reasoning": llm_row[0],
                "confidence_adj": llm_row[1],
                "risk_flag": bool(llm_row[2]),
                "timestamp": llm_row[3],
            }
    except Exception:
        pass

    conn.close()

    sector = get_sector(ticker)

    qty = features.get("qty", 1)
    invested = round(entry_price * qty, 2)
    current_value = round(current_price * qty, 2)
    total_pnl = round((current_price - entry_price) * qty, 2)

    # Convert entry_date to IST
    entry_date_ist = trade[2] or ""
    try:
        entry_date_ist = (datetime.fromisoformat(trade[2]) + timedelta(hours=5, minutes=30)).strftime("%Y-%m-%d %H:%M IST")
    except Exception:
        pass

    return {
        "ticker": ticker,
        "sector": sector,
        "entry_price": round(entry_price, 2),
        "current_price": round(current_price, 2),
        "pnl_pct": round(pnl_pct, 2),
        "pnl_abs": round(current_price - entry_price, 2),
        "qty": qty,
        "invested": invested,
        "current_value": current_value,
        "total_pnl": total_pnl,
        "entry_date": entry_date_ist,
        "strategy": trade[5] or "SIGNAL",
        "regime": trade[6] or "",
        "days_held": (datetime.now() - datetime.fromisoformat(trade[2])).days if trade[2] else 0,
        "why_picked": reasons,
        "llm_reasoning": llm,
        "features": {
            "technical": technical,
            "fundamental": fundamental,
            "macro": macro,
            "derived": derived,
            "sentiment_score": features.get("sentiment_score", 0),
        },
        "signals": {
            "rsi": rsi,
            "macd_signal": macd_sig,
            "ema_signal": ema_sig,
            "supertrend": st_sig,
            "bb_position": bb,
            "volume_ratio": vol,
            "adx": features.get("t_adx", 0),
            "stochastic": features.get("t_stoch_k", 50),
        },
    }


# ── Decision Log Endpoint ─────────────────────────────────────────────
from src.api.decision_log import get_decision_log

@router.get("/decision-log")
def decision_log(category: str = "all", limit: int = 100, offset: int = 0):
    """
    Get the Argus decision log — all decisions in natural language.
    Aggregates: trades, ML predictions, scans, cognition, sentiment.
    
    Query params:
        category: all | trade | ml | scan | cognition | sentiment
        limit: max entries (default 100)
        offset: pagination offset
    """
    return get_decision_log(category=category, limit=limit, offset=offset)
