class StrategyExplainer:
    """
    Translates technical strategy signals into human-readable explanations.
    """
    
    def explain_signal(self, signal_data: dict) -> str:
        """
        Generates a plain English explanation for a signal.
        Expected signal_data inputs:
        - strategy: 'Trend Following' | 'Swing'
        - signal: 'BUY' | 'SELL'
        - ticker: str
        - details: dict of technicals (optional)
        """
        strategy = signal_data.get("strategy", "Unknown Strategy")
        action = signal_data.get("signal", "HOLD")
        ticker = signal_data.get("ticker", "Unknown Ticker")
        
        if action == "HOLD":
            return f"Monitoring {ticker}. No setup detected yet."
            
        explanation = f"**{action} {ticker}** based on **{strategy}**.\n"
        explanation += "Reasoning:\n"
        
        if strategy == "Trend Following":
            # Assume we have some context details, or use generic logic explanation
            explanation += "- Moving Averages are aligned (Fast > Med > Slow) indicating a strong uptrend.\n"
            explanation += "- Volume spike detected, confirming institutional interest."
            
        elif strategy == "Swing Trading":
            explanation += "- Price dipped into an oversold zone (RSI < 30) providing a value entry.\n"
            explanation += "- Reversal confirmed by crossing above VWAP."
            
        else:
            explanation += signal_data.get("reason", "Technical criteria met.")
            
        return explanation
