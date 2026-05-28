from abc import ABC, abstractmethod
import time
import random

class OrderExecutor(ABC):
    @abstractmethod
    def place_order(self, ticker: str, side: str, qty: int, price: float = 0.0):
        pass
        
    @abstractmethod
    def cancel_order(self, order_id: str):
        pass

class MockExecutor(OrderExecutor):
    """
    Simulates order execution for development and testing.
    """
    def __init__(self, latency_ms=100):
        self.latency_ms = latency_ms
        self.orders = {}

    def place_order(self, ticker: str, side: str, qty: int, price: float = 0.0):
        """
        Simulates placing an order.
        """
        # Simulate network latency
        time.sleep(self.latency_ms / 1000.0)
        
        order_id = f"ORD_{int(time.time()*1000)}_{random.randint(100,999)}"
        
        # Simulate Fill
        # In mock, we assume instant fill for Market orders (price=0)
        # or Limit orders if price is reasonable.
        status = "FILLED"
        avg_price = price if price > 0 else 100.0 # Mock fills market at 100
        
        order_details = {
            "id": order_id,
            "ticker": ticker,
            "side": side,
            "qty": qty,
            "price": avg_price,
            "status": status,
            "timestamp": time.time()
        }
        
        self.orders[order_id] = order_details
        return order_details

    def cancel_order(self, order_id: str):
        if order_id in self.orders:
            self.orders[order_id]["status"] = "CANCELLED"
            return True
        return False
