import pandas as pd
import os
import datetime

class TradeReporter:
    """
    Generates reports from trade logs and calculates daily P&L.
    """
    def __init__(self, log_dir="data/logs"):
        self.log_dir = log_dir
        if not os.path.exists(log_dir):
            os.makedirs(log_dir)

    def generate_daily_report(self, trade_log: list) -> str:
        """
        Creates a text summary of daily trading activity.
        """
        if not trade_log:
            return "No trades executed today."
            
        df = pd.DataFrame(trade_log)
        
        # Ensure we have date
        today = datetime.date.today()
        # In a real system, we'd filter for today's date if trade_log contains history
        
        report = [f"--- Daily Trade Report ({today}) ---"]
        
        total_pnl = 0.0
        wins = 0
        losses = 0
        
        for trade in trade_log:
            if trade['type'] == 'SELL':
                pnl = trade.get('pnl', 0.0)
                total_pnl += pnl
                if pnl > 0: wins += 1
                elif pnl < 0: losses += 1
                
                report.append(f"[{trade.get('date', today)}] SOLD {trade['qty']} {trade.get('ticker', 'N/A')} @ {trade['price']} | PnL: {pnl:.2f}")
            elif trade['type'] == 'BUY':
                report.append(f"[{trade.get('date', today)}] BOUGHT {trade['qty']} {trade.get('ticker', 'N/A')} @ {trade['price']}")

        report.append("-" * 30)
        report.append(f"Total PnL: {total_pnl:.2f}")
        report.append(f"Win/Loss: {wins}/{losses}")
        
        return "\n".join(report)

    def save_report(self, report_content: str):
        filename = f"{self.log_dir}/report_{datetime.date.today()}.txt"
        with open(filename, "w") as f:
            f.write(report_content)
        return filename
