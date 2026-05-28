import pandas as pd
import yfinance as yf
import json
import os
import numpy as np
from src.ml.models.ensemble import ensemble_scorer
from src.processing.technical import compute_all_indicators


class BatchRunner:
    """
    Runs ensemble-scored backtests on multiple stocks.
    Uses the ML ensemble scorer instead of prototype strategies.
    """
    def __init__(self):
        self.tickers = [
            'RELIANCE.NS', 'TCS.NS', 'INFY.NS', 'HDFCBANK.NS', 'ICICIBANK.NS',
            'SBIN.NS', 'ITC.NS', 'HINDUNILVR.NS', 'BHARTIARTL.NS', 'LT.NS'
        ]
        self.results_file = "data/learning/model.json"

        if not os.path.exists("data/learning"):
            os.makedirs("data/learning")

    def fetch_batch_data(self, tickers):
        """Fetches data for multiple tickers from yfinance in a single batch."""
        print(f"Fetching batch data for {len(tickers)} tickers...")
        try:
            data = yf.download(tickers, period="1y", group_by='ticker', progress=False, auto_adjust=True)
            return data
        except Exception as e:
            print(f"Batch data fetch failed: {e}")
            return None

    def run_batch(self):
        results = []

        batch_data = self.fetch_batch_data(self.tickers)

        if batch_data is None or batch_data.empty:
            print("No data fetched. Aborting batch run.")
            return []

        for ticker in self.tickers:
            print(f"Processing {ticker}...")

            try:
                if len(self.tickers) > 1:
                    data = batch_data[ticker].copy()
                else:
                    data = batch_data.copy()

                data.dropna(subset=['Close'], inplace=True)

                if data.empty or len(data) < 50:
                    print(f"Insufficient data for {ticker}, skipping.")
                    continue

            except KeyError:
                print(f"Data for {ticker} not found in batch.")
                continue

            # Score using ensemble scorer
            features = compute_all_indicators(data)
            score_result = ensemble_scorer.score(features)
            confidence = score_result.get("confidence_score", 0.5)

            # Simple backtest: buy if confidence > 0.6, sell after 5 days
            initial_capital = 100000.0
            cash = initial_capital
            position_qty = 0
            entry_price = 0.0
            entry_day = 0
            total_trades = 0
            total_pnl = 0.0
            max_equity = initial_capital
            max_drawdown = 0.0

            closes = data['Close'].values
            for i in range(50, len(closes)):
                current_price = float(closes[i])
                equity = cash + (position_qty * current_price)
                max_equity = max(max_equity, equity)
                dd = (max_equity - equity) / max_equity * 100 if max_equity > 0 else 0
                max_drawdown = max(max_drawdown, dd)

                if position_qty == 0 and confidence > 0.6:
                    position_qty = int(cash * 0.95 / current_price)
                    if position_qty > 0:
                        entry_price = current_price
                        entry_day = i
                        cash -= position_qty * current_price

                elif position_qty > 0 and (i - entry_day) >= 5:
                    revenue = position_qty * current_price
                    pnl = revenue - (position_qty * entry_price)
                    total_pnl += pnl
                    cash += revenue
                    position_qty = 0
                    total_trades += 1

            # Close any remaining position
            if position_qty > 0:
                revenue = position_qty * float(closes[-1])
                pnl = revenue - (position_qty * entry_price)
                total_pnl += pnl
                cash += revenue
                total_trades += 1

            final_equity = cash
            total_return = ((final_equity - initial_capital) / initial_capital) * 100
            days = len(closes)
            cagr = ((final_equity / initial_capital) ** (252 / max(days, 1)) - 1) * 100 if final_equity > 0 else 0

            results.append({
                "ticker": ticker,
                "best_strategy": "Ensemble",
                "return_pct": round(total_return, 2),
                "cagr": round(cagr, 2),
                "drawdown": round(max_drawdown, 2),
                "trades": total_trades
            })

        with open(self.results_file, "w") as f:
            json.dump(results, f, indent=2)

        return results

    def get_results(self):
        if os.path.exists(self.results_file):
            with open(self.results_file, "r") as f:
                return json.load(f)
        return []
