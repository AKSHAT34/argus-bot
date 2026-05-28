"""
Argus Watchdog — Self-monitoring system that detects problems autonomously.
Uses DeepSeek to analyze issues and decide corrective actions.
Sends Telegram alerts for critical problems.

Checks every 10 minutes:
1. Are cycles completing? (crash detection)
2. Is Argus trading? (idle detection)
3. Is the regime call correct? (sanity check)
4. Are there repeated errors? (pattern detection)
5. Is the portfolio healthy? (drawdown detection)
"""
import json
import logging
import os
import re
import sqlite3
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Dict, List, Optional

import requests

from config.settings import DB_PATH, INITIAL_CAPITAL, TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID

logger = logging.getLogger("monitoring.watchdog")

LOGS_DIR = Path("logs")
ERROR_LOG = LOGS_DIR / "argus-error.log"
WATCHDOG_STATE = Path("data/watchdog_state.json")


def _now_ist():
    """Get current time in IST."""
    return datetime.now(timezone.utc) + timedelta(hours=5, minutes=30)


def _send_telegram(message: str):
    """Send alert via Telegram."""
    if not TELEGRAM_BOT_TOKEN or not TELEGRAM_CHAT_ID:
        logger.info("WATCHDOG ALERT (no Telegram): %s", message[:200])
        return
    try:
        url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage"
        requests.post(url, json={
            "chat_id": TELEGRAM_CHAT_ID,
            "text": f"🤖 ARGUS WATCHDOG\n\n{message}",
            "parse_mode": "HTML",
        }, timeout=10)
    except Exception as e:
        logger.debug("Telegram send failed: %s", e)


def _call_deepseek(prompt: str) -> Optional[str]:
    """Ask DeepSeek to analyze a problem."""
    try:
        from dotenv import load_dotenv
        load_dotenv()
        key = os.getenv("DEEPSEEK_API_KEY", "")
        if not key:
            return None
        resp = requests.post(
            "https://api.deepseek.com/v1/chat/completions",
            headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
            json={
                "model": "deepseek-chat",
                "messages": [{"role": "user", "content": prompt}],
                "temperature": 0.1, "max_tokens": 200,
            },
            timeout=15,
        )
        if resp.status_code == 200:
            return resp.json()["choices"][0]["message"]["content"]
    except Exception:
        pass
    return None


def _load_state() -> Dict:
    """Load watchdog state."""
    if WATCHDOG_STATE.exists():
        try:
            return json.load(open(WATCHDOG_STATE))
        except Exception:
            pass
    return {"last_check": None, "alerts_sent": 0, "last_alert": None, "issues": []}


def _save_state(state: Dict):
    """Save watchdog state."""
    WATCHDOG_STATE.parent.mkdir(parents=True, exist_ok=True)
    with open(WATCHDOG_STATE, "w") as f:
        json.dump(state, f, indent=2)



# ── Check Functions ───────────────────────────────────────────────────

def check_cycle_health() -> Dict:
    """Check if 5-minute cycles are completing successfully."""
    if not ERROR_LOG.exists():
        return {"status": "unknown", "detail": "No error log found"}

    try:
        # Read last 500 lines of error log
        with open(ERROR_LOG) as f:
            lines = f.readlines()[-500:]

        # Find recent cycle completions and errors
        completions = []
        errors = []
        for line in lines:
            if "CYCLE COMPLETE" in line:
                match = re.match(r"(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2})", line)
                if match:
                    completions.append(match.group(1))
            if "Intraday cycle error" in line:
                match = re.match(r"(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2})", line)
                if match:
                    errors.append((match.group(1), line.split("error:")[-1].strip()[:100]))

        # Check: any completions in last 30 minutes?
        now = datetime.now()
        recent_completions = [c for c in completions
                              if (now - datetime.fromisoformat(c)).total_seconds() < 1800]
        recent_errors = [e for e in errors
                         if (now - datetime.fromisoformat(e[0])).total_seconds() < 1800]

        if recent_errors and not recent_completions:
            return {
                "status": "CRITICAL",
                "detail": f"Cycles crashing! {len(recent_errors)} errors, 0 completions in 30min",
                "last_error": recent_errors[-1][1] if recent_errors else "",
            }
        elif not recent_completions and not recent_errors:
            return {"status": "WARNING", "detail": "No cycle activity in 30 minutes"}
        else:
            return {"status": "OK", "detail": f"{len(recent_completions)} completions in 30min"}

    except Exception as e:
        return {"status": "ERROR", "detail": str(e)[:100]}


def check_trading_activity() -> Dict:
    """Check if Argus is actually making trades."""
    try:
        conn = sqlite3.connect(DB_PATH)
        # Last trade entry
        last_entry = conn.execute(
            "SELECT entry_ts FROM pattern_memory ORDER BY entry_ts DESC LIMIT 1"
        ).fetchone()
        # Open positions
        open_count = conn.execute(
            "SELECT COUNT(*) FROM pattern_memory WHERE exit_ts IS NULL"
        ).fetchone()[0]
        conn.close()

        if not last_entry:
            return {"status": "WARNING", "detail": "No trades ever made"}

        last_ts = datetime.fromisoformat(last_entry[0])
        hours_since = (datetime.now() - last_ts).total_seconds() / 3600

        ist = _now_ist()
        is_market_day = ist.weekday() < 5

        if hours_since > 48 and is_market_day:
            return {
                "status": "CRITICAL",
                "detail": f"No new trades in {hours_since:.0f} hours! Last: {last_ts.strftime('%b %d %H:%M')}",
                "open_positions": open_count,
            }
        elif hours_since > 24 and is_market_day:
            return {
                "status": "WARNING",
                "detail": f"No trades in {hours_since:.0f} hours. {open_count} open positions.",
            }
        else:
            return {"status": "OK", "detail": f"Last trade {hours_since:.0f}h ago, {open_count} open"}

    except Exception as e:
        return {"status": "ERROR", "detail": str(e)[:100]}


def check_regime_sanity() -> Dict:
    """Check if the regime detection matches actual market performance."""
    try:
        import yfinance as yf
        import pandas as pd

        d = yf.download("^NSEI", period="10d", progress=False)
        if isinstance(d.columns, pd.MultiIndex):
            d.columns = d.columns.get_level_values(0)

        if d.empty or len(d) < 5:
            return {"status": "unknown", "detail": "Insufficient Nifty data"}

        current = float(d["Close"].iloc[-1])
        week_ago = float(d["Close"].iloc[-5]) if len(d) >= 5 else current
        change_pct = (current / week_ago - 1) * 100

        # Check what regime detector says
        from src.decision.regime_detector import regime_detector
        regime = regime_detector.current_regime

        # Sanity: if market up >3% but regime says BEAR, something's wrong
        if change_pct > 3 and "BEAR" in regime:
            return {
                "status": "CRITICAL",
                "detail": f"Regime says {regime} but Nifty is UP {change_pct:+.1f}% this week!",
                "nifty_change": change_pct,
                "regime": regime,
            }
        elif change_pct < -3 and "BULL" in regime:
            return {
                "status": "WARNING",
                "detail": f"Regime says {regime} but Nifty is DOWN {change_pct:+.1f}%",
            }
        else:
            return {"status": "OK", "detail": f"Regime {regime}, Nifty {change_pct:+.1f}%"}

    except Exception as e:
        return {"status": "ERROR", "detail": str(e)[:100]}


def check_portfolio_health() -> Dict:
    """Check for dangerous drawdowns or anomalies."""
    try:
        conn = sqlite3.connect(DB_PATH)
        # Calculate current portfolio value
        all_closed = conn.execute(
            "SELECT outcome_pct, features_json FROM pattern_memory WHERE exit_ts IS NOT NULL"
        ).fetchall()
        conn.close()

        total_pnl = 0
        for row in all_closed:
            feat = json.loads(row[1]) if row[1] else {}
            ep = feat.get("entry_price", 0)
            total_pnl += ep * (row[0] / 100)

        portfolio_value = INITIAL_CAPITAL + total_pnl
        drawdown = (portfolio_value - INITIAL_CAPITAL) / INITIAL_CAPITAL * 100

        if drawdown < -10:
            return {"status": "CRITICAL", "detail": f"Portfolio down {drawdown:.1f}%! Value: Rs {portfolio_value:,.0f}"}
        elif drawdown < -5:
            return {"status": "WARNING", "detail": f"Portfolio down {drawdown:.1f}%"}
        else:
            return {"status": "OK", "detail": f"Portfolio {drawdown:+.1f}%, Rs {portfolio_value:,.0f}"}

    except Exception as e:
        return {"status": "ERROR", "detail": str(e)[:100]}


def check_error_patterns() -> Dict:
    """Detect repeated errors that indicate systemic problems."""
    if not ERROR_LOG.exists():
        return {"status": "OK", "detail": "No error log"}

    try:
        with open(ERROR_LOG) as f:
            lines = f.readlines()[-200:]

        # Count error types in last 200 lines
        error_counts = {}
        for line in lines:
            if "| ERROR" in line:
                # Extract the error message
                parts = line.split("| ERROR")
                if len(parts) > 1:
                    msg = parts[1].strip()[:80]
                    error_counts[msg] = error_counts.get(msg, 0) + 1

        # Find repeated errors (>5 occurrences)
        repeated = {k: v for k, v in error_counts.items() if v > 5}

        if repeated:
            top_error = max(repeated, key=repeated.get)
            return {
                "status": "WARNING",
                "detail": f"Repeated error ({repeated[top_error]}x): {top_error[:60]}",
                "errors": repeated,
            }
        return {"status": "OK", "detail": f"{len(error_counts)} unique errors, none repeated >5x"}

    except Exception as e:
        return {"status": "ERROR", "detail": str(e)[:100]}



# ── Main Watchdog Loop ────────────────────────────────────────────────

def run_watchdog_check() -> Dict:
    """
    Run all watchdog checks. If critical issues found, ask DeepSeek
    for diagnosis and send Telegram alert.
    """
    ist = _now_ist()
    logger.info("=== WATCHDOG CHECK %s IST ===", ist.strftime("%H:%M"))

    results = {
        "timestamp": ist.isoformat(),
        "cycles": check_cycle_health(),
        "trading": check_trading_activity(),
        "regime": check_regime_sanity(),
        "portfolio": check_portfolio_health(),
        "errors": check_error_patterns(),
    }

    # Determine overall status
    statuses = [r.get("status", "OK") for r in results.values()]
    critical = [k for k, v in results.items() if v.get("status") == "CRITICAL"]
    warnings = [k for k, v in results.items() if v.get("status") == "WARNING"]

    if critical:
        # Ask DeepSeek to diagnose
        problem_summary = "\n".join(
            f"- {k}: {results[k]['detail']}" for k in critical
        )
        if warnings:
            problem_summary += "\nWarnings:\n" + "\n".join(
                f"- {k}: {results[k]['detail']}" for k in warnings
            )

        diagnosis = _call_deepseek(
            f"You are Argus, an AI trading bot. Your watchdog detected these problems:\n\n"
            f"{problem_summary}\n\n"
            f"In 2-3 sentences: What's likely wrong and what should be done? "
            f"Be specific and actionable."
        )

        alert_msg = f"⚠️ CRITICAL ISSUES DETECTED\n\n"
        for k in critical:
            alert_msg += f"🔴 {k.upper()}: {results[k]['detail']}\n"
        for k in warnings:
            alert_msg += f"🟡 {k.upper()}: {results[k]['detail']}\n"
        if diagnosis:
            alert_msg += f"\n🧠 DeepSeek Analysis:\n{diagnosis[:300]}"

        _send_telegram(alert_msg)
        logger.warning("WATCHDOG: %d critical, %d warnings\n%s",
                        len(critical), len(warnings), alert_msg[:200])

    elif warnings:
        warn_summary = ", ".join(f"{k}: {results[k]['detail'][:40]}" for k in warnings)
        logger.info("WATCHDOG: %d warnings — %s", len(warnings), warn_summary)
    else:
        logger.info("WATCHDOG: All systems OK")

    # Save state
    state = _load_state()
    state["last_check"] = ist.isoformat()
    state["last_result"] = {k: v.get("status") for k, v in results.items()}
    if critical:
        state["alerts_sent"] = state.get("alerts_sent", 0) + 1
        state["last_alert"] = ist.isoformat()
        state["last_alert_detail"] = [results[k]["detail"] for k in critical]
    _save_state(state)

    return results


def get_watchdog_status() -> Dict:
    """Get the latest watchdog state for the dashboard."""
    state = _load_state()
    return state
