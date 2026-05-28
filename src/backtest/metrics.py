import pandas as pd
import numpy as np

def calculate_metrics(trade_log: list, initial_capital: float, final_capital: float, start_date, end_date):
    """
    Calculates key performance metrics for a backtest.
    """
    
    total_return_pct = ((final_capital - initial_capital) / initial_capital) * 100
    
    # CAGR
    days = (pd.to_datetime(end_date) - pd.to_datetime(start_date)).days
    years = days / 365.25
    if years > 0:
        cagr = (final_capital / initial_capital) ** (1 / years) - 1
    else:
        cagr = 0.0
        
    metrics = {
        "Initial Capital": initial_capital,
        "Final Capital": round(final_capital, 2),
        "Total Return %": round(total_return_pct, 2),
        "CAGR %": round(cagr * 100, 2),
        "Total Trades": len(trade_log),
        "Win Rate %": 0.0,
        "Max Drawdown %": 0.0 # calculate if equity curve is available
    }
    
    if not trade_log:
        return metrics
        
    # Win Rate
    # Win Rate
    headers = [t for t in trade_log if 'pnl' in t]
    if len(headers) > 0:
        wins = [t for t in headers if t['pnl'] > 0]
        metrics["Win Rate %"] = round((len(wins) / len(headers)) * 100, 2)
    else:
         metrics["Win Rate %"] = 0.0
    
    return metrics

def calculate_max_drawdown(equity_curve: list):
    """
    Calculates Max Drawdown from a list of portfolio values.
    """
    if not equity_curve:
        return 0.0
        
    peak = equity_curve[0]
    max_dd = 0.0
    
    for value in equity_curve:
        if value > peak:
            peak = value
        
        dd = (peak - value) / peak
        if dd > max_dd:
            max_dd = dd
            
    return round(max_dd * 100, 2)
