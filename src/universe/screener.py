import pandas as pd
import numpy as np

class StockUniverse:
    """
    Manages the universe of stocks for the trading system.
    Applies liquidity, fundamental, and technical filters to select trade-ready stocks.
    """
    
    def __init__(self, data_fetcher=None):
        # Default starting universe (Top liquid stocks)
        self.tickers = [
            "RELIANCE.NS", "TCS.NS", "HDFCBANK.NS", "INFY.NS", "ICICIBANK.NS",
            "SBIN.NS", "BHARTIARTL.NS", "ITC.NS", "KOTAKBANK.NS", "LT.NS",
            "AXISBANK.NS", "HINDUNILVR.NS", "TATAMOTORS.NS", "BAJFINANCE.NS", "MARUTI.NS"
        ]
        self.data_fetcher = data_fetcher # Dependency injection for data source

    def apply_liquidity_filter(self, min_avg_volume_cr=50, lookback_days=20):
        """
        Filters stocks based on Average Daily Traded Value (INR Crores) using Bulk Fetch.
        """
        print(f"Applying Liquidity Filter: Min {min_avg_volume_cr} Cr Avg Daily Value")
        filtered_tickers = []
        
        if not self.data_fetcher:
            # Fallback (Simulated behavior for now if no fetcher)
            # But ideally we want real data.
            # If no fetcher, we might just return all or fail.
            # For this context, assuming data_fetcher might not be used if we fetch directly here
            # OR we should look at how data_fetcher is implemented.
            # Given the previous context, let's assume we can use yfinance directly if needed,
            # or better yet, assume this method handles the fetching itself if data_fetcher is not sophisticated.
            pass

        # We'll use direct yfinance bulk fetch here for speed matching BatchRunner optimization
        import yfinance as yf
        
        try:
             print(f"Fetching bulk data for screening {len(self.tickers)} tickers...")
             data = yf.download(self.tickers, period=f"{lookback_days+5}d", group_by='ticker', progress=False, auto_adjust=True)
             
             if data is None or data.empty:
                 print("No data fetched for screening.")
                 return []
                 
             for ticker in self.tickers:
                 try:
                     if len(self.tickers) > 1:
                         df = data[ticker].copy()
                     else:
                         df = data.copy()
                         
                     # Check if data exists
                     if df.empty or 'Close' not in df.columns or 'Volume' not in df.columns:
                         continue
                         
                     # Calculate Daily Traded Value
                     # Handle NaNs
                     df.dropna(subset=['Close', 'Volume'], inplace=True)
                     if df.empty:
                         continue
                         
                     df['Value'] = df['Close'] * df['Volume']
                     avg_value = df['Value'].tail(lookback_days).mean()
                     
                     # Convert to Crores
                     avg_value_cr = avg_value / 10000000
                     
                     if avg_value_cr >= min_avg_volume_cr:
                         filtered_tickers.append(ticker)
                         
                 except Exception as e:
                     # print(f"Error processing {ticker}: {e}")
                     continue
                     
        except Exception as e:
            print(f"Bulk screen failed: {e}")
            return []
                
        self.tickers = filtered_tickers
        print(f"Screening complete. {len(self.tickers)} tickers passed.")
        return self.tickers

    def apply_fundamental_filter(self, min_roe=10):
        """
        Placeholder for fundamental filtering (ROE, etc).
        Requires fundamental data source.
        """
        print("Applying Fundamental Filter...")
        # In a real scenario, this would check an external database or API
        # For this prototype, we pass all current tickers
        return self.tickers
        
    def get_universe(self):
        return self.tickers
