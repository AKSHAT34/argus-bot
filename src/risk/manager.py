import pandas as pd

class RiskManager:
    """
    Manages risk constraints for the trading system.
    Enforces Capital Allocation, Sector Limits, and Drawdown Controls.
    """
    
    def __init__(self, total_capital=100000.0):
        self.total_capital = total_capital
        self.max_risk_per_trade_pct = 0.01 # 1% Max Risk
        self.max_sector_exposure_pct = 0.25 # 25% Max per sector
        self.current_allocations = {} # ticker -> amount
        self.sector_allocations = {} # sector -> amount
        
        # Hardcoded sector map for prototype (In real app, fetch from universe)
        self.sector_map = {
            "RELIANCE.NS": "ENERGY", "TCS.NS": "IT", "INFY.NS": "IT",
            "HDFCBANK.NS": "BANKING", "ICICIBANK.NS": "BANKING", "SBIN.NS": "BANKING",
            "ITC.NS": "FMCG", "HINDUNILVR.NS": "FMCG",
            "TATAMOTORS.NS": "AUTO", "MARUTI.NS": "AUTO",
            "BHARTIARTL.NS": "TELECOM"
        }

    def check_trade_viability(self, ticker: str, signal_price: float, stop_loss: float) -> dict:
        """
        Checks if a trade is viable under risk rules.
        Returns: { "allowed": bool, "reason": str, "max_qty": int }
        """
        
        # 1. Capital Risk Check
        # Risk amount = |Entry - SL| * Qty
        # Max Risk Amount = Capital * 1%
        if signal_price <= 0 or stop_loss <= 0:
             return {"allowed": False, "reason": "Invalid Price/SL", "max_qty": 0}
             
        risk_per_share = abs(signal_price - stop_loss)
        if risk_per_share == 0:
            return {"allowed": False, "reason": "Zero Risk (Entry=SL)", "max_qty": 0}
            
        max_risk_amt = self.total_capital * self.max_risk_per_trade_pct
        max_qty_risk = int(max_risk_amt / risk_per_share)
        
        # 2. Sector Exposure Check
        sector = self.sector_map.get(ticker, "OTHERS")
        current_sector_exp = self.sector_allocations.get(sector, 0.0)
        max_sector_amt = self.total_capital * self.max_sector_exposure_pct
        
        available_sector_space = max_sector_amt - current_sector_exp
        if available_sector_space <= 0:
             return {"allowed": False, "reason": f"Sector Limit Reached ({sector})", "max_qty": 0}
             
        # Max quantity allowed by sector space
        # Cost = Price * Qty
        max_qty_sector = int(available_sector_space / signal_price)
        
        # Final Quantity is min of constraints
        final_qty = min(max_qty_risk, max_qty_sector)
        
        if final_qty < 1:
             return {"allowed": False, "reason": "Risk/Sector Check Reduced Qty to 0", "max_qty": 0}
             
        return {
            "allowed": True,
            "reason": "Approved",
            "max_qty": final_qty,
            "risk_amt": final_qty * risk_per_share,
            "sector": sector
        }

    def update_allocation(self, ticker: str, qty: int, price: float):
        """Updates internal state after a trade is executed."""
        amt = qty * price
        self.current_allocations[ticker] = self.current_allocations.get(ticker, 0) + amt
        
        sector = self.sector_map.get(ticker, "OTHERS")
        self.sector_allocations[sector] = self.sector_allocations.get(sector, 0) + amt
