#!/usr/bin/env python3
import os, sys
sys.path.insert(0, os.path.dirname(__file__) or ".")
os.chdir(os.path.dirname(__file__) or ".")
import yfinance as yf, pandas as pd
from config.indicators import EMA_TREND_SHORT, EMA_TREND_LONG

d = yf.download("^NSEI", period="6mo", progress=False)
if isinstance(d.columns, pd.MultiIndex):
    d.columns = d.columns.get_level_values(0)
close = d["Close"]
ema_s = float(close.ewm(span=EMA_TREND_SHORT).mean().iloc[-1])
ema_l = float(close.ewm(span=EMA_TREND_LONG).mean().iloc[-1])
current = float(close.iloc[-1])

print(f"Nifty current: {current:.0f}")
print(f"EMA short ({EMA_TREND_SHORT}): {ema_s:.0f}")
print(f"EMA long ({EMA_TREND_LONG}): {ema_l:.0f}")
print(f"Short/Long ratio: {(ema_s/ema_l-1)*100:+.2f}%")
print(f"Current vs Long EMA: {(current/ema_l-1)*100:+.1f}%")
print(f"Regime says: {'UP' if ema_s > ema_l * 1.01 else 'DOWN' if ema_s < ema_l * 0.99 else 'SIDEWAYS'}")
print()

# The fix: also check short-term momentum
sma_5 = float(close.tail(5).mean())
sma_20 = float(close.tail(20).mean())
print(f"5-day SMA: {sma_5:.0f}")
print(f"20-day SMA: {sma_20:.0f}")
print(f"5d vs 20d: {(sma_5/sma_20-1)*100:+.2f}%")
print(f"Current vs 5d SMA: {(current/sma_5-1)*100:+.2f}%")
print()
print(f"PROBLEM: EMA {EMA_TREND_SHORT}/{EMA_TREND_LONG} is lagging.")
print(f"The market rallied 8.7% but EMAs haven't crossed yet.")
print(f"Need to add short-term momentum check to override.")
