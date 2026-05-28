"""
Live Broker — Wraps existing ZerodhaClient for future live trading.
This is a stub ready for the switch from paper to live.
"""
import logging
from typing import Dict, Optional

logger = logging.getLogger("execution.live_broker")


class LiveBroker:
    """
    Zerodha Kite Connect live broker wrapper.
    Currently a stub — wraps the existing ZerodhaClient.
    """

    def __init__(self):
        self._client = None
        self._initialised = False

    def _init_client(self):
        """Lazy-init the Zerodha client."""
        if self._initialised:
            return

        try:
            from config.settings import (
                ZERODHA_API_KEY, ZERODHA_API_SECRET, ZERODHA_ACCESS_TOKEN,
            )

            if not all([ZERODHA_API_KEY, ZERODHA_API_SECRET, ZERODHA_ACCESS_TOKEN]):
                logger.warning("Zerodha credentials not configured")
                return

            from src.data.zerodha_client import ZerodhaClient
            self._client = ZerodhaClient(
                api_key=ZERODHA_API_KEY,
                api_secret=ZERODHA_API_SECRET,
                access_token=ZERODHA_ACCESS_TOKEN,
            )
            self._initialised = True
            logger.info("Zerodha client initialised")

        except ImportError:
            logger.warning("ZerodhaClient not available")
        except Exception as e:
            logger.error("Zerodha init failed: %s", e)

    def buy(self, ticker: str, qty: int, price: float = None, order_type: str = "MARKET") -> dict:
        """Place a live buy order via Zerodha."""
        self._init_client()
        if not self._client:
            return {"status": "error", "reason": "Zerodha client not available"}

        # Convert ticker format (RELIANCE.NS → RELIANCE)
        symbol = ticker.replace(".NS", "").replace(".BO", "")

        try:
            result = self._client.place_order(
                variety="regular",
                exchange="NSE",
                tradingsymbol=symbol,
                transaction_type="BUY",
                quantity=qty,
                price=price or 0,
                product="CNC",
                order_type=order_type,
            )
            logger.info("LIVE BUY: %d %s — order_id=%s", qty, symbol, result)
            return {"status": "placed", "order_id": result}

        except Exception as e:
            logger.error("Live buy failed: %s", e)
            return {"status": "error", "reason": str(e)}

    def sell(self, ticker: str, qty: int, price: float = None, order_type: str = "MARKET") -> dict:
        """Place a live sell order via Zerodha."""
        self._init_client()
        if not self._client:
            return {"status": "error", "reason": "Zerodha client not available"}

        symbol = ticker.replace(".NS", "").replace(".BO", "")

        try:
            result = self._client.place_order(
                variety="regular",
                exchange="NSE",
                tradingsymbol=symbol,
                transaction_type="SELL",
                quantity=qty,
                price=price or 0,
                product="CNC",
                order_type=order_type,
            )
            logger.info("LIVE SELL: %d %s — order_id=%s", qty, symbol, result)
            return {"status": "placed", "order_id": result}

        except Exception as e:
            logger.error("Live sell failed: %s", e)
            return {"status": "error", "reason": str(e)}

    def get_positions(self) -> list:
        """Get current positions from Zerodha."""
        self._init_client()
        if not self._client:
            return []
        try:
            return self._client.get_positions()
        except Exception:
            return []

    def get_holdings(self) -> list:
        """Get current holdings from Zerodha."""
        self._init_client()
        if not self._client:
            return []
        try:
            return self._client.get_holdings()
        except Exception:
            return []
