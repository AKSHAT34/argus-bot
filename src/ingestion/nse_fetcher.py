"""
NSE Data Fetcher — Real-time data from NSE India
Fetches: OHLCV, FII/DII flows, option chain, market breadth
"""
import logging
import requests
from datetime import datetime, timedelta
from typing import Dict, List, Optional
import pandas as pd
import time

logger = logging.getLogger("ingestion.nse_fetcher")

# NSE API endpoints
NSE_BASE_URL = "https://www.nseindia.com"
NSE_HEADERS = {
    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36',
    'Accept': 'application/json',
    'Accept-Language': 'en-US,en;q=0.9',
}


class NSESession:
    """Maintains NSE session with cookies."""
    
    def __init__(self):
        self.session = requests.Session()
        self.session.headers.update(NSE_HEADERS)
        self._init_session()
    
    def _init_session(self):
        """Initialize session by visiting homepage to get cookies."""
        try:
            self.session.get(NSE_BASE_URL, timeout=10)
            logger.info("NSE session initialized")
        except Exception as e:
            logger.error("Failed to initialize NSE session: %s", e)
    
    def get(self, url: str, params: dict = None) -> Optional[dict]:
        """Make GET request with retry logic."""
        for attempt in range(3):
            try:
                response = self.session.get(url, params=params, timeout=15)
                if response.status_code == 200:
                    return response.json()
                elif response.status_code == 401:
                    # Re-initialize session
                    self._init_session()
                    continue
                else:
                    logger.warning("NSE API returned status %d", response.status_code)
            except Exception as e:
                logger.error("NSE API request failed (attempt %d): %s", attempt + 1, e)
                time.sleep(2 ** attempt)  # Exponential backoff
        return None


# Global session
nse_session = NSESession()


def fetch_fii_dii_data() -> Optional[Dict[str, float]]:
    """
    Fetch FII/DII participation data from NSE.
    
    Returns:
        Dict with fii_net and dii_net in crores
    """
    url = f"{NSE_BASE_URL}/api/fiidiiTradeReact"
    
    data = nse_session.get(url)
    if not data:
        logger.error("Failed to fetch FII/DII data")
        return None
    
    try:
        # Parse latest data
        latest = data[0] if isinstance(data, list) and data else data
        
        fii_net = 0.0
        dii_net = 0.0
        
        # FII data
        if 'fii' in latest:
            fii_buy = float(latest['fii'].get('buy', 0))
            fii_sell = float(latest['fii'].get('sell', 0))
            fii_net = (fii_buy - fii_sell) / 100  # Convert to crores
        
        # DII data
        if 'dii' in latest:
            dii_buy = float(latest['dii'].get('buy', 0))
            dii_sell = float(latest['dii'].get('sell', 0))
            dii_net = (dii_buy - dii_sell) / 100  # Convert to crores
        
        logger.info("FII/DII data: FII=%.2f cr, DII=%.2f cr", fii_net, dii_net)
        
        return {
            'fii_net': round(fii_net, 2),
            'dii_net': round(dii_net, 2),
        }
    
    except Exception as e:
        logger.error("Failed to parse FII/DII data: %s", e)
        return None


def fetch_market_status() -> Optional[Dict[str, any]]:
    """
    Fetch current market status from NSE.
    
    Returns:
        Dict with market status info
    """
    url = f"{NSE_BASE_URL}/api/marketStatus"
    
    data = nse_session.get(url)
    if not data:
        logger.error("Failed to fetch market status")
        return None
    
    try:
        market_state = data.get('marketState', [])
        
        # Find equity market status
        equity_status = None
        for market in market_state:
            if market.get('market') == 'Capital Market':
                equity_status = market.get('marketStatus')
                break
        
        return {
            'is_open': equity_status == 'Open',
            'status': equity_status,
            'timestamp': datetime.now().isoformat(),
        }
    
    except Exception as e:
        logger.error("Failed to parse market status: %s", e)
        return None


def fetch_index_data(index: str = "NIFTY 50") -> Optional[Dict[str, float]]:
    """
    Fetch index data from NSE.
    
    Args:
        index: Index name (e.g., "NIFTY 50", "NIFTY BANK")
    
    Returns:
        Dict with index data
    """
    # Map index names to NSE symbols
    index_map = {
        "NIFTY 50": "NIFTY",
        "NIFTY BANK": "NIFTY BANK",
        "INDIA VIX": "INDIA VIX",
    }
    
    symbol = index_map.get(index, index)
    url = f"{NSE_BASE_URL}/api/equity-stockIndices"
    params = {"index": symbol}
    
    data = nse_session.get(url, params=params)
    if not data:
        logger.error("Failed to fetch index data for %s", index)
        return None
    
    try:
        # Find the index in the data
        index_data = None
        for item in data.get('data', []):
            if item.get('index') == symbol:
                index_data = item
                break
        
        if not index_data:
            logger.error("Index %s not found in response", symbol)
            return None
        
        return {
            'last': float(index_data.get('last', 0)),
            'open': float(index_data.get('open', 0)),
            'high': float(index_data.get('dayHigh', 0)),
            'low': float(index_data.get('dayLow', 0)),
            'change': float(index_data.get('change', 0)),
            'pct_change': float(index_data.get('pChange', 0)),
        }
    
    except Exception as e:
        logger.error("Failed to parse index data: %s", e)
        return None


def fetch_stock_quote(symbol: str) -> Optional[Dict[str, any]]:
    """
    Fetch real-time quote for a stock from NSE.
    
    Args:
        symbol: Stock symbol (e.g., "RELIANCE", "TCS")
    
    Returns:
        Dict with quote data
    """
    # Remove .NS suffix if present
    symbol = symbol.replace('.NS', '')
    
    url = f"{NSE_BASE_URL}/api/quote-equity"
    params = {"symbol": symbol}
    
    data = nse_session.get(url, params=params)
    if not data:
        logger.error("Failed to fetch quote for %s", symbol)
        return None
    
    try:
        price_info = data.get('priceInfo', {})
        
        return {
            'symbol': symbol,
            'last_price': float(price_info.get('lastPrice', 0)),
            'open': float(price_info.get('open', 0)),
            'high': float(price_info.get('intraDayHighLow', {}).get('max', 0)),
            'low': float(price_info.get('intraDayHighLow', {}).get('min', 0)),
            'close': float(price_info.get('close', 0)),
            'change': float(price_info.get('change', 0)),
            'pct_change': float(price_info.get('pChange', 0)),
            'volume': int(data.get('securityWiseDP', {}).get('quantityTraded', 0)),
            'timestamp': datetime.now().isoformat(),
        }
    
    except Exception as e:
        logger.error("Failed to parse quote for %s: %s", symbol, e)
        return None


def fetch_market_breadth() -> Optional[Dict[str, int]]:
    """
    Fetch market breadth (advances/declines) from NSE.
    
    Returns:
        Dict with advances, declines, unchanged counts
    """
    url = f"{NSE_BASE_URL}/api/market-data-pre-open"
    params = {"key": "ALL"}
    
    data = nse_session.get(url, params=params)
    if not data:
        logger.error("Failed to fetch market breadth")
        return None
    
    try:
        advances = 0
        declines = 0
        unchanged = 0
        
        for item in data.get('data', []):
            change = float(item.get('change', 0))
            if change > 0:
                advances += 1
            elif change < 0:
                declines += 1
            else:
                unchanged += 1
        
        return {
            'advances': advances,
            'declines': declines,
            'unchanged': unchanged,
            'advance_decline_ratio': round(advances / declines, 2) if declines > 0 else 0,
        }
    
    except Exception as e:
        logger.error("Failed to parse market breadth: %s", e)
        return None


def run_nse_data_cycle() -> Dict[str, any]:
    """
    Run complete NSE data fetch cycle.
    
    Returns:
        Dict with all NSE data
    """
    logger.info("Starting NSE data fetch cycle...")
    
    results = {
        'timestamp': datetime.now().isoformat(),
        'fii_dii': fetch_fii_dii_data(),
        'market_status': fetch_market_status(),
        'nifty': fetch_index_data("NIFTY 50"),
        'bank_nifty': fetch_index_data("NIFTY BANK"),
        'india_vix': fetch_index_data("INDIA VIX"),
        'market_breadth': fetch_market_breadth(),
    }
    
    # Log summary
    success_count = sum(1 for v in results.values() if v is not None and v != results['timestamp'])
    logger.info("NSE data fetch complete: %d/%d sources successful", success_count, 6)
    
    return results
