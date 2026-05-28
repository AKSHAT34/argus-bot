"""
Decision Log API — Aggregates all Argus decisions into a natural-language feed.
Pulls from: pattern_memory, llm_reasoning, ML predictions, scan results/history,
cognition log, mirofish sentiment, weight optimization, cognitive strategy stats.
"""
import json
import sqlite3
import os
import logging
import re
from datetime import datetime, timedelta
from pathlib import Path
from typing import List, Dict

from config.settings import DB_PATH, LOGS_DIR

logger = logging.getLogger("api.decision_log")

DATA_DIR = Path("data")
ML_DIR = DATA_DIR / "ml_training"
TRADE_LOG = LOGS_DIR / "trade_decisions.jsonl"
COGNITION_LOG_FILE = LOGS_DIR / "cognition.log"
SCAN_RESULTS = DATA_DIR / "scan_results.json"
SCAN_HISTORY = DATA_DIR / "scan_history.json"
MIROFISH_FILE = DATA_DIR / "mirofish_latest.json"
WEIGHTS_FILE = ML_DIR / "weights.json"
ACCURACY_FILE = ML_DIR / "accuracy.json"
PREDICTIONS_FILE = ML_DIR / "predictions.json"


def _safe_json(path: Path):
    try:
        if path.exists():
            with open(path) as f:
                return json.load(f)
    except Exception:
        pass
    return None


def _ago(ts_str: str) -> str:
    """Convert ISO timestamp to relative time string."""
    try:
        dt = datetime.fromisoformat(ts_str.replace("Z", "+00:00"))
        diff = datetime.now() - dt
        secs = diff.total_seconds()
        if secs < 0:
            return "just now"
        if secs < 60:
            return "just now"
        if secs < 3600:
            return f"{int(secs/60)}m ago"
        if secs < 86400:
            return f"{int(secs/3600)}h ago"
        days = int(secs / 86400)
        if days == 1:
            return "yesterday"
        return f"{days}d ago"
    except Exception:
        return ""


def _ticker_clean(t: str) -> str:
    return t.replace(".NS", "") if t else "?"



# ── Individual Source Collectors ──────────────────────────────────────

def _collect_trade_decisions() -> List[Dict]:
    """Collect trade entries/exits from pattern_memory."""
    entries = []
    try:
        conn = sqlite3.connect(DB_PATH)
        rows = conn.execute(
            "SELECT ticker, entry_ts, exit_ts, outcome_pct, strategy_tag, "
            "regime, features_json FROM pattern_memory "
            "ORDER BY entry_ts DESC LIMIT 100"
        ).fetchall()
        conn.close()

        for r in rows:
            ticker = _ticker_clean(r[0])
            entry_ts = r[1] or ""
            exit_ts = r[2]
            pnl = r[3]
            strategy = r[4] or "SIGNAL"
            regime = r[5] or "unknown"
            feat = json.loads(r[6]) if r[6] else {}

            rsi = feat.get("t_rsi", feat.get("rsi"))
            macd_sig = feat.get("t_macd_signal", feat.get("macd_signal"))
            bb_pos = feat.get("t_bb_position", feat.get("bb_position"))
            vol_ratio = feat.get("d_volume_ratio", feat.get("volume_ratio"))
            entry_price = feat.get("entry_price", 0)

            # Build natural language for ENTRY
            params = []
            if rsi is not None:
                rsi_v = round(float(rsi), 1)
                if rsi_v < 30:
                    params.append(f"RSI was deeply oversold at {rsi_v}")
                elif rsi_v < 40:
                    params.append(f"RSI was low at {rsi_v}")
                elif rsi_v > 70:
                    params.append(f"RSI was overbought at {rsi_v}")
                else:
                    params.append(f"RSI at {rsi_v}")
            if macd_sig is not None:
                sig = int(float(macd_sig))
                params.append("MACD was bullish" if sig > 0 else "MACD was bearish" if sig < 0 else "MACD neutral")
            if bb_pos is not None:
                bp = round(float(bb_pos), 1)
                if bp < 20:
                    params.append(f"price near lower Bollinger Band ({bp}%)")
                elif bp > 80:
                    params.append(f"price near upper Bollinger Band ({bp}%)")
            if vol_ratio is not None:
                vr = round(float(vol_ratio), 2)
                if vr > 1.5:
                    params.append(f"volume surged {vr}x above average")
                elif vr > 1.2:
                    params.append(f"volume elevated at {vr}x")

            param_text = ", ".join(params) if params else "technical signals aligned"
            price_text = f" at ₹{entry_price:,.2f}" if entry_price else ""

            entries.append({
                "timestamp": entry_ts,
                "ago": _ago(entry_ts),
                "category": "trade",
                "icon": "📊",
                "title": f"Entered {ticker} — {strategy}",
                "description": f"Argus opened a {strategy.replace('_', ' ').title()} position on {ticker}{price_text} because {param_text}. Market regime: {regime.replace('_', ' ').title()}.",
                "params": {
                    "ticker": ticker, "action": "ENTRY", "strategy": strategy,
                    "rsi": rsi, "macd_signal": macd_sig, "bb_position": bb_pos,
                    "volume_ratio": vol_ratio, "entry_price": entry_price, "regime": regime,
                },
            })

            # EXIT decision
            if exit_ts and pnl is not None:
                pnl_r = round(pnl, 2)
                outcome = "profit" if pnl_r > 0 else "loss"
                emoji = "✅" if pnl_r > 0 else "❌"
                if pnl_r >= 10:
                    reason = "target was hit — full profit booked"
                elif pnl_r > 0:
                    reason = "trailing stop locked in gains"
                elif pnl_r <= -4:
                    reason = "hard stop-loss was triggered at -4%"
                else:
                    reason = "position was closed by risk management"

                entries.append({
                    "timestamp": exit_ts,
                    "ago": _ago(exit_ts),
                    "category": "trade",
                    "icon": emoji,
                    "title": f"Exited {ticker} — {pnl_r:+.2f}% {outcome}",
                    "description": f"Argus closed {ticker} with {pnl_r:+.2f}% {outcome} because {reason}. Strategy: {strategy.replace('_', ' ').title()}.",
                    "params": {
                        "ticker": ticker, "action": "EXIT", "pnl_pct": pnl_r,
                        "strategy": strategy, "outcome": outcome,
                    },
                })
    except Exception as e:
        logger.debug("Trade decisions error: %s", e)
    return entries



def _collect_llm_reasoning() -> List[Dict]:
    """Collect LLM reasoning entries from SQLite."""
    entries = []
    try:
        conn = sqlite3.connect(DB_PATH)
        rows = conn.execute(
            "SELECT ticker, timestamp, reasoning, confidence_adj, risk_flag "
            "FROM llm_reasoning ORDER BY id DESC LIMIT 50"
        ).fetchall()
        conn.close()

        for r in rows:
            ticker = _ticker_clean(r[0])
            ts = r[1] or ""
            reasoning = r[2] or "No reasoning provided"
            conf_adj = r[3] or 0
            risk_flag = bool(r[4])

            adj_text = f"confidence adjusted by {conf_adj:+.0%}" if conf_adj != 0 else "no confidence change"
            risk_text = " ⚠️ Risk flag raised!" if risk_flag else ""

            entries.append({
                "timestamp": ts,
                "ago": _ago(ts),
                "category": "llm",
                "icon": "🤖",
                "title": f"AI Analysis — {ticker}",
                "description": f"DeepSeek analyzed {ticker}: \"{reasoning}\" — {adj_text}.{risk_text}",
                "params": {
                    "ticker": ticker, "reasoning": reasoning,
                    "confidence_adj": conf_adj, "risk_flag": risk_flag,
                },
            })
    except Exception as e:
        logger.debug("LLM reasoning error: %s", e)
    return entries


def _collect_ml_predictions() -> List[Dict]:
    """Collect ML prediction tracking entries."""
    entries = []
    data = _safe_json(PREDICTIONS_FILE)
    if not data or not isinstance(data, list):
        return entries

    for pred in data[-50:]:
        ticker = _ticker_clean(pred.get("ticker", ""))
        ts = pred.get("created_at", "")
        status = pred.get("status", "pending")
        score = pred.get("score", 0)
        ml_conf = pred.get("ml_confidence", 0)
        entry_price = pred.get("entry_price", 0)
        target_price = pred.get("target_price", 0)
        neural_prob = pred.get("neural_win_probability", 0)
        return_pct = pred.get("return_pct")

        if status == "pending":
            icon = "⏳"
            title = f"ML Prediction — {ticker} (Pending)"
            desc = (f"Argus predicted {ticker} would reach ₹{target_price:,.0f} from ₹{entry_price:,.0f}. "
                    f"ML confidence: {ml_conf}%, Neural win probability: {neural_prob}%, Score: {score}. "
                    f"Waiting for outcome validation.")
        elif status == "win":
            icon = "🏆"
            title = f"ML Prediction Won — {ticker}"
            ret = f"{return_pct:+.1f}%" if return_pct else "target hit"
            desc = f"Prediction for {ticker} was correct! Result: {ret}. ML confidence was {ml_conf}%, Neural: {neural_prob}%. This outcome will improve future predictions."
        elif status == "loss":
            icon = "📉"
            title = f"ML Prediction Lost — {ticker}"
            ret = f"{return_pct:+.1f}%" if return_pct else "stop hit"
            desc = f"Prediction for {ticker} did not work out. Result: {ret}. ML confidence was {ml_conf}%. Argus will learn from this to adjust weights."
        else:
            icon = "⏰"
            title = f"ML Prediction Expired — {ticker}"
            desc = f"Prediction for {ticker} expired without hitting target or stop. Score was {score}."

        entries.append({
            "timestamp": ts, "ago": _ago(ts), "category": "ml",
            "icon": icon, "title": title, "description": desc,
            "params": {"ticker": ticker, "status": status, "score": score,
                       "ml_confidence": ml_conf, "neural_probability": neural_prob},
        })
    return entries


def _collect_scan_decisions() -> List[Dict]:
    """Collect scan results and history."""
    entries = []

    # Scan history
    history = _safe_json(SCAN_HISTORY)
    if history and isinstance(history, list):
        for scan in history[-20:]:
            ts = scan.get("timestamp", "")
            top_pick = _ticker_clean(scan.get("top_pick", ""))
            score = scan.get("score", 0)
            scan_id = scan.get("scan_id", "")

            entries.append({
                "timestamp": ts, "ago": _ago(ts), "category": "scan",
                "icon": "🔍",
                "title": f"Market Scan Completed",
                "description": f"Argus scanned the market and selected {top_pick} as the top pick with score {score}. Scan ID: {scan_id}.",
                "params": {"scan_id": scan_id, "top_pick": top_pick, "score": score},
            })

    # Latest scan results — top picks with reasoning
    results = _safe_json(SCAN_RESULTS)
    if results and isinstance(results, dict):
        ts = results.get("completed_at", results.get("started_at", ""))
        stocks = results.get("top_picks", results.get("analyzed_stocks", []))

        for stock in stocks[:10]:
            ticker = _ticker_clean(stock.get("ticker", ""))
            score = stock.get("score", 0)
            ml_conf = stock.get("ml_confidence", 0)
            rec = stock.get("recommendation", "")
            signals = stock.get("signals", [])
            patterns = stock.get("chart_patterns", [])
            indicators = stock.get("indicators", {})
            rr = stock.get("risk_reward_ratio", 0)
            price = stock.get("current_price", 0)
            target = stock.get("target_20pct", 0)

            signal_text = ", ".join(signals[:4]) if signals else "multiple technical signals"
            pattern_text = ""
            if patterns:
                pnames = [p.get("pattern", "") for p in patterns[:2] if p.get("signal") == "BULLISH"]
                if pnames:
                    pattern_text = f" Chart patterns detected: {', '.join(pnames)}."

            entries.append({
                "timestamp": ts, "ago": _ago(ts), "category": "scan",
                "icon": "🎯",
                "title": f"Scan Pick — {ticker} ({rec})",
                "description": (
                    f"Argus picked {ticker} at ₹{price:,.0f} targeting ₹{target:,.0f} (+20%). "
                    f"Score: {score}/100, ML confidence: {ml_conf}%, Risk/Reward: {rr}:1. "
                    f"Signals: {signal_text}.{pattern_text}"
                ),
                "params": {"ticker": ticker, "score": score, "ml_confidence": ml_conf,
                           "recommendation": rec, "signals": signals, "indicators": indicators},
            })
    return entries



def _collect_cognition_log() -> List[Dict]:
    """Parse cognition log for strategy/reflection events."""
    entries = []
    try:
        if not COGNITION_LOG_FILE.exists():
            return entries

        with open(COGNITION_LOG_FILE) as f:
            lines = f.readlines()

        # Parse last 200 lines for meaningful events
        for line in lines[-200:]:
            line = line.strip()
            if not line:
                continue

            # Extract timestamp and message
            # Format: 2026-04-09 15:13:40,025 | INFO | cognition.xxx | message
            match = re.match(
                r"(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}),\d+ \| (\w+)\s+\| ([\w.]+) \| (.+)", line
            )
            if not match:
                continue

            ts_str, level, source, message = match.groups()
            ts_iso = ts_str.replace(" ", "T")

            # Only include meaningful events, skip repetitive installs
            if "installed" in message.lower():
                continue
            if "falling back" in message.lower() or "failed" in message.lower():
                entries.append({
                    "timestamp": ts_iso, "ago": _ago(ts_iso), "category": "cognition",
                    "icon": "🧠",
                    "title": f"Cognition — {source.split('.')[-1].title()}",
                    "description": f"Cognitive layer event: {message}",
                    "params": {"source": source, "level": level, "message": message},
                })
    except Exception as e:
        logger.debug("Cognition log error: %s", e)
    return entries


def _collect_cognitive_strategy_stats() -> List[Dict]:
    """Collect cognitive strategy performance stats."""
    entries = []
    try:
        conn = sqlite3.connect(DB_PATH)
        rows = conn.execute(
            "SELECT * FROM cognitive_strategy_stats"
        ).fetchall()
        conn.close()

        for r in rows:
            strategy = r[0] or "unknown"
            total = r[1] or 0
            wins = r[2] or 0
            losses = r[3] or 0
            avg_pnl = r[4] or 0
            last_ts = r[5] or ""

            win_rate = round(wins / total * 100, 1) if total > 0 else 0
            strat_readable = strategy.replace("_", " ").title()

            entries.append({
                "timestamp": last_ts, "ago": _ago(last_ts), "category": "cognition",
                "icon": "🧪",
                "title": f"Strategy Performance — {strat_readable}",
                "description": (
                    f"Cognitive strategy '{strat_readable}' has {total} trades: "
                    f"{wins} wins, {losses} losses ({win_rate}% win rate). "
                    f"Average P&L: {avg_pnl:+.2f}%."
                ),
                "params": {"strategy": strategy, "total": total, "wins": wins,
                           "losses": losses, "win_rate": win_rate, "avg_pnl": avg_pnl},
            })
    except Exception as e:
        logger.debug("Cognitive strategy stats error: %s", e)
    return entries


def _collect_mirofish() -> List[Dict]:
    """Collect MiroFish sentiment data."""
    entries = []
    data = _safe_json(MIROFISH_FILE)
    if not data or not isinstance(data, dict):
        return entries

    ts = data.get("timestamp", "")
    sectors = data.get("sector_sentiment", {})
    posts = data.get("posts_count", 0)

    if not sectors:
        return entries

    # Build sector summary
    bullish = [(s, round(v * 100, 1)) for s, v in sectors.items() if v > 0.02]
    bearish = [(s, round(v * 100, 1)) for s, v in sectors.items() if v < -0.02]
    bullish.sort(key=lambda x: x[1], reverse=True)
    bearish.sort(key=lambda x: x[1])

    bull_text = ", ".join(f"{s} (+{v}%)" for s, v in bullish[:3]) if bullish else "none"
    bear_text = ", ".join(f"{s} ({v}%)" for s, v in bearish[:3]) if bearish else "none"

    entries.append({
        "timestamp": ts, "ago": _ago(ts), "category": "sentiment",
        "icon": "🐟",
        "title": "MiroFish Swarm Intelligence Update",
        "description": (
            f"MiroFish analyzed {posts} social posts using multi-agent swarm intelligence. "
            f"Bullish sectors: {bull_text}. Bearish sectors: {bear_text}. "
            f"These sentiment scores are used to adjust Argus stock rankings."
        ),
        "params": {"sector_sentiment": sectors, "posts_count": posts},
    })
    return entries


def _collect_weight_optimization() -> List[Dict]:
    """Collect ML weight optimization data."""
    entries = []
    weights = _safe_json(WEIGHTS_FILE)
    if not weights or not isinstance(weights, dict):
        return entries

    # Find the dominant signal
    sorted_w = sorted(weights.items(), key=lambda x: x[1], reverse=True)
    top_signal = sorted_w[0] if sorted_w else ("unknown", 0)
    bottom_signal = sorted_w[-1] if sorted_w else ("unknown", 0)

    weight_summary = ", ".join(
        f"{k.replace('_', ' ').title()}: {v:.1f}" for k, v in sorted_w[:4]
    )

    entries.append({
        "timestamp": datetime.now().isoformat(),
        "ago": "current",
        "category": "ml",
        "icon": "⚖️",
        "title": "ML Weight Optimization — Current State",
        "description": (
            f"Argus has learned that '{top_signal[0].replace('_', ' ').title()}' "
            f"(weight: {top_signal[1]:.1f}) is the most reliable signal, while "
            f"'{bottom_signal[0].replace('_', ' ').title()}' (weight: {bottom_signal[1]:.1f}) "
            f"is least weighted. Current weights: {weight_summary}. "
            f"These weights are continuously adjusted based on trade outcomes."
        ),
        "params": {"weights": weights},
    })

    # Accuracy data
    accuracy = _safe_json(ACCURACY_FILE)
    if accuracy and isinstance(accuracy, dict):
        total = accuracy.get("total_predictions", 0)
        wins = accuracy.get("wins", 0)
        losses = accuracy.get("losses", 0)
        win_rate = accuracy.get("win_rate", 0)
        pending = accuracy.get("pending", 0)

        if total > 0:
            entries.append({
                "timestamp": datetime.now().isoformat(),
                "ago": "current",
                "category": "ml",
                "icon": "📊",
                "title": "ML Training Accuracy",
                "description": (
                    f"ML system has tracked {total} predictions: {wins} wins, {losses} losses, "
                    f"{pending} pending. Overall win rate: {win_rate:.1f}%. "
                    f"Argus uses these outcomes to retrain neural networks and optimize signal weights."
                ),
                "params": {"total": total, "wins": wins, "losses": losses,
                           "win_rate": win_rate, "pending": pending},
            })
    return entries


def _collect_trade_log_file() -> List[Dict]:
    """Collect from trade_decisions.jsonl if it exists."""
    entries = []
    if not TRADE_LOG.exists():
        return entries
    try:
        lines = []
        with open(TRADE_LOG) as f:
            for line in f:
                line = line.strip()
                if line:
                    lines.append(json.loads(line))

        for rec in lines[-50:]:
            ts = rec.get("timestamp", "")
            ticker = _ticker_clean(rec.get("ticker", ""))
            action = rec.get("action", "")
            confidence = rec.get("confidence", 0)
            reason = rec.get("reason", "")
            sizing = rec.get("sizing", {})
            features = rec.get("features_summary", {})

            size_text = ""
            if sizing:
                qty = sizing.get("qty", 0)
                alloc = sizing.get("allocation_pct", 0)
                if qty:
                    size_text = f" Position size: {qty} shares ({alloc:.1f}% of portfolio)."

            entries.append({
                "timestamp": ts, "ago": _ago(ts), "category": "trade",
                "icon": "📝",
                "title": f"Trade Decision — {action} {ticker}",
                "description": (
                    f"Argus decided to {action} {ticker} with {confidence:.0%} confidence. "
                    f"Reason: {reason}.{size_text}"
                ),
                "params": {"ticker": ticker, "action": action,
                           "confidence": confidence, "reason": reason},
            })
    except Exception as e:
        logger.debug("Trade log file error: %s", e)
    return entries



def _collect_geopolitical() -> List[Dict]:
    """Collect geopolitical events from the geopolitical feed."""
    entries = []
    try:
        from pathlib import Path as P2
        geo_file = P2("data/geopolitical/events.json")
        if not geo_file.exists():
            return entries

        with open(geo_file) as f:
            events = json.load(f)

        for evt in events[-30:]:
            ts = evt.get("fetched_at", "")
            title = evt.get("title", "")
            source = evt.get("source", "")
            summary = evt.get("summary", "")
            cls = evt.get("classification", {})
            severity = cls.get("severity", 0)
            direction = cls.get("direction", "MIXED")
            sectors = cls.get("affected_sectors", [])
            keywords = cls.get("keywords_matched", [])

            dir_emoji = "📈" if direction == "BULLISH" else "📉" if direction == "BEARISH" else "↔️"

            desc = (
                f"{dir_emoji} {direction} signal (severity {severity}/5) from {source}. "
                f"\"{title[:100]}\" — "
                f"Affects: {', '.join(sectors)}. "
                f"Keywords: {', '.join(keywords[:4])}."
            )

            entries.append({
                "timestamp": ts, "ago": _ago(ts), "category": "geopolitical",
                "icon": "🌍",
                "title": f"Geopolitical — {direction} ({', '.join(sectors[:3])})",
                "description": desc,
                "params": {
                    "source": source, "severity": severity, "direction": direction,
                    "sectors": sectors, "keywords": keywords,
                },
            })
    except Exception as e:
        logger.debug("Geopolitical collection error: %s", e)
    return entries


# ── Main Aggregator ──────────────────────────────────────────────────

def get_decision_log(
    category: str = "all",
    limit: int = 100,
    offset: int = 0,
) -> Dict:
    """
    Aggregate all decision sources into a single chronological feed.

    Args:
        category: Filter — "all", "trade", "ml", "scan", "cognition", "sentiment"
        limit: Max entries to return
        offset: Pagination offset

    Returns:
        Dict with entries list, counts, and metadata.
    """
    all_entries = []

    # Collect from all sources
    all_entries.extend(_collect_trade_decisions())
    all_entries.extend(_collect_trade_log_file())
    all_entries.extend(_collect_llm_reasoning())
    all_entries.extend(_collect_ml_predictions())
    all_entries.extend(_collect_scan_decisions())
    all_entries.extend(_collect_cognition_log())
    all_entries.extend(_collect_cognitive_strategy_stats())
    all_entries.extend(_collect_mirofish())
    all_entries.extend(_collect_weight_optimization())
    all_entries.extend(_collect_geopolitical())

    # Watchdog alerts
    try:
        from src.monitoring.watchdog import get_watchdog_status
        ws = get_watchdog_status()
        if ws.get("last_alert"):
            details = ws.get("last_alert_detail", [])
            all_entries.append({
                "timestamp": ws["last_alert"], "ago": _ago(ws["last_alert"]),
                "category": "watchdog", "icon": "🚨",
                "title": "Watchdog Alert",
                "description": " | ".join(details[:3]) if details else "System issue detected",
                "params": ws.get("last_result", {}),
            })
    except Exception:
        pass

    # Filter by category
    if category != "all":
        all_entries = [e for e in all_entries if e.get("category") == category]

    # Sort by timestamp descending (most recent first)
    def sort_key(e):
        try:
            return datetime.fromisoformat(e.get("timestamp", "2000-01-01").replace("Z", "+00:00"))
        except Exception:
            return datetime(2000, 1, 1)

    all_entries.sort(key=sort_key, reverse=True)

    # Count by category (before pagination)
    counts = {}
    for e in all_entries:
        cat = e.get("category", "other")
        counts[cat] = counts.get(cat, 0) + 1

    total = len(all_entries)

    # Paginate
    paginated = all_entries[offset:offset + limit]

    return {
        "entries": paginated,
        "total": total,
        "offset": offset,
        "limit": limit,
        "counts": counts,
        "categories": ["all", "trade", "ml", "scan", "cognition", "sentiment", "geopolitical"],
        "timestamp": datetime.now().isoformat(),
    }
