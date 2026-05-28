import datetime

class SEBIGuard:
    """
    Enforces SEBI and Indian Market compliance rules.
    """
    def __init__(self):
        # In a real system, this would fetch live from NSE website
        self.fo_ban_list = ["ZEEL", "PEL"] 
        self.max_order_value = 200000.0 # 2 Lakhs limit for retail safety check
        self.wash_trade_cache = {} # Key: Ticker, Value: Last Trade Time & Side

    def check_order_compliance(self, ticker: str, side: str, qty: int, price: float) -> dict:
        """
        Checks if an order is compliant.
        Returns: { "allowed": bool, "reason": str }
        """
        
        # 1. F&O Ban Check
        # Check if ticker (root) is in ban list
        ticker_root = ticker.replace(".NS", "").replace(".BO", "")
        if ticker_root in self.fo_ban_list and side == "BUY": 
            # Usually allowed to square off (SELL) but not create new positions
            # keeping it simple: No BUYs
            return {"allowed": False, "reason": f"Stock {ticker_root} is in F&O Ban Period"}

        # 2. Order Value Limit (Retail Protection)
        order_value = qty * price
        if order_value > self.max_order_value:
             return {"allowed": False, "reason": f"Order value {order_value} exceeds limit {self.max_order_value}"}
             
        # 3. Wash Trade Check (Self-Match Prevention)
        # Simple heuristic: Don't flip side within 1 second
        last_trade = self.wash_trade_cache.get(ticker)
        current_time = datetime.datetime.now()
        
        if last_trade:
            last_time, last_side = last_trade
            time_diff = (current_time - last_time).total_seconds()
            
            if time_diff < 1.0 and last_side != side:
                return {"allowed": False, "reason": "Potential Wash Trade (High freq flip)"}
                
        # Update cache
        self.wash_trade_cache[ticker] = (current_time, side)
        
        return {"allowed": True, "reason": "Compliant"}
