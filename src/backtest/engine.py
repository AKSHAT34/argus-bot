import pandas as pd
from src.risk.manager import RiskManager
from src.backtest.metrics import calculate_metrics, calculate_max_drawdown

class BacktestEngine:
    """
    Simulates strategy performance on historical data.
    """
    
    def __init__(self, strategy, data: pd.DataFrame, initial_capital=100000.0):
        self.strategy = strategy
        self.data = data
        self.initial_capital = initial_capital
        self.cash = initial_capital
        self.portfolio = {} # ticker -> qty
        self.trade_log = []
        self.equity_curve = []
        self.risk_manager = RiskManager(total_capital=initial_capital)

    def run(self):
        """
        Executes the backtest.
        Assumes data is a single DataFrame for one ticker for simplicity in Phase 5.
        (In real system, would iterate date-wise across all tickers).
        """
        if self.data is None or self.data.empty:
            print("No data provided for backtest.")
            return {}

        ticker = "BACKTEST_TICKER" # Generic for single-asset test
        
        # Simple Loop: Window of data provided to strategy
        # We need enough history for indicators.
        # Efficient way: Calculate indicators once for whole DF, then simulate day-by-day logic.
        
        # Let's let the strategy compute indicators on the full DF first
        # (Assuming strategy doesn't look ahead)
        signals_df = self.strategy.generate_signals(self.data) 
        # Note: Strategy.generate_signals currently returns a dict for the *last* candle.
        # We need to adapt it or iterate. For accurate simulation, we iterate.
        
        # Optimization: Pre-calculate indicators if strategy supports it, or just iterate.
        # Iteration is slow but safer to prevent lookahead bias.
        
        min_history = 50 # Start after enough data
        
        for i in range(min_history, len(self.data)):
            # Slice concept: data accessible up to index i
            # To define "today", let's use the index
            current_date = self.data.index[i]
            current_close = self.data.iloc[i]['Close']
            
            # 1. Update Portfolio Value
            current_qty = self.portfolio.get(ticker, 0)
            equity = self.cash + (current_qty * current_close)
            self.equity_curve.append(equity)
            self.risk_manager.total_capital = equity # Dynamic capital
            
            # 2. Get Strategy Signal
            # We pass a window ending at i
            # Note: iloc slicing 0:i+1 includes i (today)
            window_data = self.data.iloc[0:i+1]
            
            signal_res = self.strategy.generate_signals(window_data)
            signal = signal_res["signal"]
            
            # 3. Execution Logic
            if signal == "BUY" and current_qty == 0:
                # Check Risk
                # Assume SL is 5% below close for this simulation if not provided
                stop_loss = current_close * 0.95
                
                risk_check = self.risk_manager.check_trade_viability(ticker, current_close, stop_loss)
                
                if risk_check["allowed"]:
                    qty = risk_check["max_qty"]
                    cost = qty * current_close
                    if self.cash >= cost:
                        self.cash -= cost
                        self.portfolio[ticker] = qty
                        self.trade_log.append({
                            "type": "BUY", "date": current_date, "price": current_close, "qty": qty
                        })
                        
            elif signal == "SELL" and current_qty > 0:
                 # Exit
                 revenue = current_qty * current_close
                 self.cash += revenue
                 self.portfolio[ticker] = 0
                 
                 # Record Trade PnL
                 # Find last buy
                 last_buy = [t for t in self.trade_log if t['type'] == "BUY"][-1]
                 pnl = revenue - (last_buy['qty'] * last_buy['price'])
                 
                 self.trade_log.append({
                     "type": "SELL", "date": current_date, "price": current_close, 
                     "qty": current_qty, "pnl": pnl
                 })

        # Final metrics
        final_equity = self.equity_curve[-1] if self.equity_curve else self.initial_capital
        metrics = calculate_metrics(
            self.trade_log, self.initial_capital, final_equity, 
            self.data.index[0], self.data.index[-1]
        )
        metrics["Max Drawdown %"] = calculate_max_drawdown(self.equity_curve)
        
        return metrics
