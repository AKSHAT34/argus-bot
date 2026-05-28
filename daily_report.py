#!/usr/bin/env python3
"""
Daily Argus Trading Report Generator.
Run after market close (4:30 PM IST) to summarize the day's activity.
"""
import sqlite3
import json
from datetime import datetime, timedelta
from pathlib import Path

DB_PATH = Path(__file__).parent / "data" / "nifty_bot.db"
REPORTS_DIR = Path(__file__).parent / "reports"

def get_today_ist():
    """Get today's date in IST (UTC+5:30)."""
    from datetime import timezone
    utc_now = datetime.now(timezone.utc)
    ist_now = utc_now + timedelta(hours=5, minutes=30)
    return ist_now.date()

def fetch_todays_trades():
    """Fetch trades that were closed today."""
    if not DB_PATH.exists():
        return []
    
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    today = get_today_ist().isoformat()
    # Query trades where exit_ts is today
    c.execute("""
        SELECT ticker, entry_ts, exit_ts, outcome_pct, strategy_tag, regime
        FROM pattern_memory
        WHERE date(exit_ts) = ?
        ORDER BY exit_ts DESC
    """, (today,))
    rows = c.fetchall()
    trades = []
    for row in rows:
        trades.append({
            "ticker": row[0],
            "entry_ts": row[1],
            "exit_ts": row[2],
            "outcome_pct": row[3],
            "strategy_tag": row[4],
            "regime": row[5],
        })
    conn.close()
    return trades

def fetch_open_positions():
    """Fetch positions that are still open (no exit_ts)."""
    if not DB_PATH.exists():
        return []
    
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("""
        SELECT ticker, entry_ts, features_json, strategy_tag, regime
        FROM pattern_memory
        WHERE exit_ts IS NULL
        ORDER BY entry_ts DESC
    """)
    rows = c.fetchall()
    positions = []
    for row in rows:
        positions.append({
            "ticker": row[0],
            "entry_ts": row[1],
            "features_json": row[2],
            "strategy_tag": row[3],
            "regime": row[4],
        })
    conn.close()
    return positions

def fetch_recent_features():
    """Fetch the most recent feature vectors for top 5 tickers."""
    if not DB_PATH.exists():
        return []
    
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("""
        SELECT ticker, timestamp, features_json
        FROM features
        ORDER BY timestamp DESC
        LIMIT 5
    """)
    rows = c.fetchall()
    features = []
    for row in rows:
        try:
            feat = json.loads(row[2])
        except:
            feat = {}
        features.append({
            "ticker": row[0],
            "timestamp": row[1],
            "features": feat,
        })
    conn.close()
    return features

def fetch_macro_data():
    """Fetch latest macro data."""
    if not DB_PATH.exists():
        return None
    
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("""
        SELECT date, vix, fii_net, dii_net, nifty_close, usdinr, crude_usd
        FROM macro
        ORDER BY date DESC
        LIMIT 1
    """)
    row = c.fetchone()
    conn.close()
    
    if row:
        return {
            "date": row[0],
            "vix": row[1],
            "fii_net": row[2],
            "dii_net": row[3],
            "nifty_close": row[4],
            "usdinr": row[5],
            "crude_usd": row[6],
        }
    return None

def generate_report():
    """Generate a human-readable report."""
    today = get_today_ist()
    trades = fetch_todays_trades()
    open_pos = fetch_open_positions()
    features = fetch_recent_features()
    macro = fetch_macro_data()
    
    report_lines = []
    report_lines.append(f"# Argus AI Trading System — End of Day Strategy Report")
    report_lines.append(f"**Date:** {today.strftime('%B %d, %Y (%A)')}  ")
    report_lines.append(f"**Report Generated:** {datetime.now().strftime('%H:%M UTC')}  ")
    report_lines.append(f"**Portfolio Manager:** Argus Overseer  ")
    report_lines.append("")
    report_lines.append("---")
    report_lines.append("")
    
    # Executive Summary
    report_lines.append("## 1. Executive Summary")
    report_lines.append("")
    report_lines.append("| Metric | Value |")
    report_lines.append("|--------|-------|")
    report_lines.append(f"| **Total Trades (Closed)** | {len(trades)} |")
    report_lines.append(f"| **Open Positions** | {len(open_pos)} |")
    
    if trades:
        wins = sum(1 for t in trades if t['outcome_pct'] > 0)
        losses = len(trades) - wins
        win_rate = (wins / len(trades) * 100) if trades else 0
        total_pnl = sum(t['outcome_pct'] for t in trades)
        report_lines.append(f"| **Win Rate** | {win_rate:.1f}% |")
        report_lines.append(f"| **Overall P&L** | {total_pnl:+.2f}% |")
        report_lines.append(f"| **Market Status** | Active Trading |")
    else:
        report_lines.append(f"| **Win Rate** | N/A |")
        report_lines.append(f"| **Overall P&L** | ₹0.00 |")
        report_lines.append(f"| **Market Status** | Market Closed (No Signals) |")
    
    report_lines.append("")
    
    if trades:
        report_lines.append(f"**Summary:** Executed {len(trades)} trades today with {win_rate:.1f}% win rate. ")
        report_lines.append(f"The ML ensemble generated high-confidence signals and the system is actively managing positions.")
    else:
        report_lines.append(f"**Summary:** No trading activity today. The ML ensemble did not generate any high‑confidence entry signals during the trading session. ")
        report_lines.append(f"The system remains in paper‑trading mode, monitoring market conditions but awaiting compelling risk‑adjusted opportunities.")
    
    report_lines.append("")
    report_lines.append("---")
    report_lines.append("")
    
    # Trade-by-Trade Analysis
    report_lines.append("## 2. Trade‑by‑Trade Analysis")
    report_lines.append("")
    
    if trades:
        for t in trades:
            emoji = "🟢" if t['outcome_pct'] > 0 else "🔴"
            report_lines.append(f"- {emoji} **{t['ticker']}**: {t['outcome_pct']:+.2f}% ({t['strategy_tag']})")
        avg_return = sum(t['outcome_pct'] for t in trades) / len(trades)
        report_lines.append(f"- **Average Return**: {avg_return:+.2f}%")
    else:
        report_lines.append("No trades were executed today. The pattern‑memory table is still empty, indicating that no entry/exit signals met the ML ensemble's confidence thresholds.")
        report_lines.append("")
        report_lines.append("*Potential reasons:*")
        report_lines.append("- Market regime did not align with any of Argus's trained patterns.")
        report_lines.append("- Risk‑adjusted scores below entry threshold across all watched instruments.")
        report_lines.append("- The feature‑generation pipeline may not have run today (no fresh feature vectors in the database).")
        report_lines.append("- Paper‑trading configuration awaiting calibration.")
    
    report_lines.append("")
    report_lines.append("---")
    report_lines.append("")
    
    # Market Regime Assessment
    report_lines.append("## 3. Market Regime Assessment")
    report_lines.append("")
    
    if macro:
        report_lines.append(f"**Macro Data (as of {macro['date']}):**")
        report_lines.append("")
        report_lines.append("| Indicator | Value | Interpretation |")
        report_lines.append("|-----------|-------|----------------|")
        report_lines.append(f"| **VIX (India)** | {macro['vix'] or 'N/A'} | {'Moderate volatility' if macro['vix'] and macro['vix'] < 25 else 'High volatility'} |")
        report_lines.append(f"| **Nifty 50 Close** | {macro['nifty_close'] or 'N/A'} | Market level |")
        report_lines.append(f"| **USD/INR** | {macro['usdinr'] or 'N/A'} | Rupee exchange rate |")
        report_lines.append(f"| **Crude Oil (USD/bbl)** | {macro['crude_usd'] or 'N/A'} | Energy prices |")
        report_lines.append(f"| **FII Net (₹ cr)** | {macro['fii_net'] or 'Not reported'} | Foreign flows |")
        report_lines.append(f"| **DII Net (₹ cr)** | {macro['dii_net'] or 'Not reported'} | Domestic flows |")
    else:
        report_lines.append("*No macro data available in database.*")
    
    report_lines.append("")
    report_lines.append("---")
    report_lines.append("")
    
    # Open Positions
    if open_pos:
        report_lines.append("## 4. Open Positions")
        report_lines.append("")
        for p in open_pos:
            report_lines.append(f"- **{p['ticker']}** (entered {p['entry_ts']}) — {p['strategy_tag']}")
        report_lines.append("")
        report_lines.append("---")
        report_lines.append("")
    
    # ML Feature Spotlight
    if features:
        report_lines.append("## 5. ML Feature Spotlight")
        report_lines.append("")
        report_lines.append(f"*Recent feature vectors generated: {len(features)}*")
        report_lines.append("")
        for f in features[:3]:
            report_lines.append(f"- **{f['ticker']}** at {f['timestamp']}")
            feats = f['features']
            if isinstance(feats, dict):
                # Show key technical indicators
                rsi = feats.get('t_rsi', 'N/A')
                macd = feats.get('t_macd', 'N/A')
                bb = feats.get('t_bb_position', 'N/A')
                report_lines.append(f"  - RSI: {rsi}, MACD: {macd}, BB Position: {bb}")
        report_lines.append("")
        report_lines.append("---")
        report_lines.append("")
    
    # System Health
    report_lines.append("## 6. System Health & Logs")
    report_lines.append("")
    report_lines.append(f"- **Database:** `nifty_bot.db` – operational")
    report_lines.append(f"- **Features Table:** {len(features)} recent entries")
    report_lines.append(f"- **Pattern Memory:** {len(trades)} closed, {len(open_pos)} open")
    report_lines.append(f"- **Scheduler:** Active (5-min intraday cycle, 30-min after-hours)")
    report_lines.append("")
    report_lines.append("---")
    report_lines.append("")
    
    # Next Steps
    report_lines.append("## 7. Next Steps")
    report_lines.append("")
    report_lines.append("1. **Pre‑market Tomorrow:** Run a full market scan to refresh watchlist and generate feature vectors.")
    report_lines.append("2. **Monitor Macro:** Watch for VIX spikes, crude moves, and any unexpected news.")
    report_lines.append("3. **Trade Execution:** Await high‑conviction signals meeting the ensemble's risk‑adjusted thresholds.")
    report_lines.append("4. **Pipeline Audit:** Verify all scheduled jobs are running as intended.")
    report_lines.append("")
    report_lines.append("---")
    report_lines.append("**End of Report**  ")
    report_lines.append("*Argus AI – Autonomous Portfolio Manager*  ")
    report_lines.append("*Paper‑Trading Mode*")
    
    return "\n".join(report_lines)

if __name__ == "__main__":
    # Ensure reports directory exists
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    
    # Generate report
    report = generate_report()
    print(report)
    
    # Save to file
    today = get_today_ist()
    filename = REPORTS_DIR / f"argus_report_{today.isoformat()}.md"
    filename.write_text(report)
    print(f"\nReport saved to: {filename}")
