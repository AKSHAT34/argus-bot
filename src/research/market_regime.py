import yfinance as yf
import pandas as pd
import numpy as np
from datetime import datetime, timedelta

class MarketRegime:
    """
    Classifies the current Indian market regime based on NIFTY 50 and India VIX.
    Regimes: Bull, Bear, Sideways, High Volatility
    """
    
    def __init__(self):
        self.nifty_ticker = "^NSEI"
        self.vix_ticker = "^INDIAVIX"
        self.lookback_period = "2y" # Sufficient for recent trend analysis
        
    def fetch_data(self):
        """Fetches historical data for NIFTY and VIX."""
        tickers = f"{self.nifty_ticker} {self.vix_ticker}"
        data = yf.download(tickers, period=self.lookback_period, progress=False)
        # yfinance returns MultiIndex columns, flatten them or access properly
        if 'Close' in data.columns:
            df = data['Close'].copy()
        else:
            raise ValueError("Could not fetch Close prices.")
            
        return df

    def determine_regime(self) -> dict:
        """
        Analyzes the market data to determine the current regime.
        Returns a dictionary with regime details.
        """
        try:
            df = self.fetch_data()
            
            nifty_prices = df[self.nifty_ticker]
            vix_prices = df[self.vix_ticker]
            
            # 1. Technical Trend (NIFTY)
            current_price = nifty_prices.iloc[-1]
            sma_50 = nifty_prices.rolling(window=50).mean().iloc[-1]
            sma_200 = nifty_prices.rolling(window=200).mean().iloc[-1]
            
            trend = "Sideways"
            if current_price > sma_50 and sma_50 > sma_200:
                trend = "Bull"
            elif current_price < sma_50 and sma_50 < sma_200:
                trend = "Bear"
            
            # 2. Volatility Context (India VIX)
            current_vix = vix_prices.iloc[-1]
            # VIX > 20 usually indicates high volatility/fear in Indian markets
            # VIX < 12-13 usually indicates complacency
            volatility_status = "Normal"
            if current_vix > 20:
                volatility_status = "High"
            elif current_vix < 12:
                volatility_status = "Low"
                
            # 3. Overall Regime Classification
            regime = trend
            if volatility_status == "High":
                regime = f"{trend} (Volatile)"
            elif trend == "Sideways" and volatility_status == "Low":
                regime = "Sideways (Accumulation/Distribution)"
                
            return {
                "regime": regime,
                "trend": trend,
                "volatility": volatility_status,
                "market_data": {
                    "NIFTY_price": round(current_price, 2),
                    "NIFTY_SMA_50": round(sma_50, 2),
                    "NIFTY_SMA_200": round(sma_200, 2),
                    "INDIA_VIX": round(current_vix, 2)
                },
                "timestamp": datetime.now().isoformat()
            }
            
        except Exception as e:
            return {"error": str(e)}

if __name__ == "__main__":
    mr = MarketRegime()
    result = mr.determine_regime()
    print("Market Regime Analysis:")
    print(result)
