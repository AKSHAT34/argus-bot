"""
LLM Trade Evaluator — The brain of Argus.
Uses DeepSeek (fast, cheap) for every trade decision.
Falls back to local llama3.2:3b if DeepSeek is down.

This replaces hard-coded thresholds with actual reasoning.
Every trade entry and exit goes through the LLM for a GO/NO-GO decision.
"""
import json
import logging
import os
import time
import requests
from datetime import datetime
from typing import Dict, Optional, Tuple

logger = logging.getLogger("decision.llm_evaluator")

DEEPSEEK_API_KEY = os.getenv("DEEPSEEK_API_KEY", "")
DEEPSEEK_URL = "https://api.deepseek.com/v1/chat/completions"
OLLAMA_URL = os.getenv("OLLAMA_API_URL", "http://localhost:11434/api/generate")
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "llama3.2:3b")


def _call_deepseek(prompt: str, max_tokens: int = 300) -> Optional[str]:
    """Call DeepSeek API. Returns raw text response."""
    from dotenv import load_dotenv
    load_dotenv()
    api_key = os.getenv("DEEPSEEK_API_KEY", "")
    if not api_key:
        return None
    try:
        resp = requests.post(
            DEEPSEEK_URL,
            headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
            json={
                "model": "deepseek-chat",
                "messages": [{"role": "user", "content": prompt}],
                "temperature": 0.1,
                "max_tokens": max_tokens,
                "response_format": {"type": "json_object"},
            },
            timeout=12,
        )
        if resp.status_code == 200:
            return resp.json()["choices"][0]["message"]["content"]
    except Exception as e:
        logger.debug("DeepSeek error: %s", e)
    return None


def _call_ollama(prompt: str) -> Optional[str]:
    """Call local Ollama. Returns raw text response."""
    try:
        resp = requests.post(
            OLLAMA_URL,
            json={"model": OLLAMA_MODEL, "prompt": prompt, "stream": False,
                  "format": "json", "options": {"temperature": 0.1}},
            timeout=30,
        )
        if resp.status_code == 200:
            return resp.json().get("response", "")
    except Exception as e:
        logger.debug("Ollama error: %s", e)
    return None


def _call_llm(prompt: str) -> Dict:
    """Call LLM with fallback chain: DeepSeek -> Ollama -> rule-based."""
    raw = _call_deepseek(prompt)
    source = "deepseek"
    if raw is None:
        raw = _call_ollama(prompt)
        source = "ollama"
    if raw is None:
        return {"error": "no_llm", "source": "none"}
    try:
        result = json.loads(raw)
        result["source"] = source
        return result
    except json.JSONDecodeError:
        return {"error": "parse_failed", "raw": raw[:200], "source": source}



def evaluate_trade(
    ticker: str,
    features: Dict,
    confidence: float,
    portfolio_value: float,
    cash_available: float,
    open_positions: int,
    recent_win_rate: float,
    geo_impact: float = 0.0,
    sentiment: float = 0.0,
    entry_price: float = 0.0,
) -> Dict:
    """
    Ask the LLM: should Argus take this trade?
    Feeds DeepSeek the FULL picture — technicals, fundamentals, sentiment,
    geopolitics, MiroFish, market regime, past trades, fees.
    """
    from config.settings import BROKERAGE_PER_ORDER, ROUND_TRIP_CHARGES_PCT, SLIPPAGE_PCT

    # ── Gather ALL available data ──────────────────────────────────

    # Technical indicators
    rsi = features.get("t_rsi", 50)
    macd_sig = features.get("t_macd_signal", 0)
    macd_val = features.get("t_macd", 0)
    bb = features.get("t_bb_position", 50)
    vol_ratio = features.get("d_volume_ratio", 1)
    ema_sig = features.get("t_ema_signal", 0)
    adx = features.get("t_adx", 20)
    supertrend = features.get("t_supertrend_signal", 0)
    stoch = features.get("t_stoch_k", 50)
    atr = features.get("t_atr", 0)
    ema_cross = features.get("t_ema_cross", 0)
    vol_signal = features.get("t_volume_signal", 0)
    prox_52w = features.get("d_52w_proximity", 0)

    # Fundamentals
    quality = features.get("f_quality_score", 0)
    growth = features.get("f_growth_score", 0)
    value = features.get("f_value_score", 0)
    momentum = features.get("f_momentum_score", 0)
    roe = features.get("f_roe_zscore", 0)
    pe = features.get("f_pe_zscore", 0)
    debt = features.get("f_debt_zscore", 0)
    fii = features.get("f_fii_holding", 0)

    # Multi-timeframe
    mtf = features.get("mtf_alignment", 0)
    w_rsi = features.get("w_rsi", 0)
    w_trend = features.get("w_trend", 0)

    # Macro
    vix = features.get("m_vix_level", 0)
    fii_flow = features.get("m_fii_flow", 0)

    # MiroFish sector sentiment
    mirofish_adj = features.get("mirofish_adjustment", 0)

    # Fee calculation — fetch price if not provided
    if entry_price <= 0:
        try:
            import yfinance as yf_fee
            d = yf_fee.download(ticker, period="1d", progress=False)
            if not d.empty:
                import pandas as pd_fee
                if isinstance(d.columns, pd_fee.MultiIndex):
                    d.columns = d.columns.get_level_values(0)
                entry_price = float(d["Close"].iloc[-1])
        except Exception:
            entry_price = 2000  # conservative fallback

    fee_pct = round((BROKERAGE_PER_ORDER * 2 / max(entry_price, 100) * 100) +
                    (ROUND_TRIP_CHARGES_PCT * 100) + (SLIPPAGE_PCT * 2 * 100), 2)

    # Geopolitical details
    geo_details = ""
    try:
        from src.ingestion.geopolitical_feed import get_recent_events
        events = get_recent_events(5)
        if events:
            geo_lines = []
            for e in events[:3]:
                cls = e.get("classification", {})
                geo_lines.append(f"  [{cls.get('severity',0)}/5 {cls.get('direction','')}] {e.get('title','')[:70]}")
            geo_details = "\n".join(geo_lines)
    except Exception:
        pass

    # Past trades for this stock
    past_trades_text = ""
    try:
        import sqlite3
        from config.settings import DB_PATH
        conn = sqlite3.connect(DB_PATH)
        past = conn.execute(
            "SELECT outcome_pct, strategy_tag FROM pattern_memory "
            "WHERE ticker = ? AND exit_ts IS NOT NULL ORDER BY exit_ts DESC LIMIT 5",
            (ticker,)
        ).fetchall()
        conn.close()
        if past:
            past_trades_text = "Past trades: " + ", ".join(
                f"{p[0]:+.1f}% ({p[1]})" for p in past
            )
    except Exception:
        pass

    # Cognitive strategy stats
    strategy_text = ""
    try:
        from src.cognition.strategy import strategy_tracker, derive_strategy_tag
        tag = derive_strategy_tag(features)
        score = strategy_tracker.get_strategy_score(tag)
        strategy_text = f"Strategy pattern: {tag} (score: {score:.2f}/1.0)"
    except Exception:
        pass

    # ── Build the prompt ───────────────────────────────────────────

    prompt = f"""You are Argus, an AI trading bot managing Rs {portfolio_value:,.0f} in Indian stocks (NSE).
Your ONLY goal: maximize net profit after fees. Be ruthlessly selective.

═══ STOCK: {ticker.replace('.NS','')} at Rs {entry_price:,.0f} ═══

TECHNICAL ANALYSIS:
  RSI: {rsi:.1f} | MACD: {macd_sig} (val {macd_val:.2f}) | Bollinger: {bb:.0f}%
  Volume: {vol_ratio:.1f}x avg | ADX: {adx:.0f} | Stochastic: {stoch:.0f}
  EMA trend: {'BULL' if ema_sig > 0 else 'BEAR' if ema_sig < 0 else 'FLAT'} | Supertrend: {'BUY' if supertrend > 0 else 'SELL' if supertrend < 0 else 'NEUTRAL'}
  52-week position: {prox_52w:+.2f} (-1=low, +1=high) | ATR: {atr:.1f}
  Multi-timeframe alignment: {mtf:.2f} | Weekly RSI: {w_rsi:.0f} | Weekly trend: {w_trend}

FUNDAMENTALS (z-scores vs sector peers):
  Quality: {quality:+.2f} (ROE: {roe:+.2f}, Debt: {debt:+.2f})
  Growth: {growth:+.2f} | Value: {value:+.2f} (PE: {pe:+.2f})
  Momentum: {momentum:+.2f} | FII holding: {fii:.1%}

SENTIMENT & INTELLIGENCE:
  FinBERT sentiment: {sentiment:+.2f} | Geopolitical impact: {geo_impact:+.2f}
  MiroFish sector adjustment: {mirofish_adj:+.3f}
  ML ensemble confidence: {confidence:.2f}

MARKET CONTEXT:
  VIX level: {vix:.2f} (0=calm, 1=panic) | FII flow: {fii_flow:+.2f}
  NOTE: Check if the market is actually rallying — high RSI/Stochastic in a strong uptrend is NORMAL, not overbought. In a rally, momentum stocks keep running.
{f"  Top geopolitical events:" if geo_details else "  No major geopolitical events"}
{geo_details}

LEARNING CONTEXT:
  {past_trades_text if past_trades_text else "No past trades for this stock"}
  {strategy_text if strategy_text else "No strategy pattern data"}
  Recent overall win rate: {recent_win_rate:.0f}%

PORTFOLIO STATE:
  Cash: Rs {cash_available:,.0f} | Open positions: {open_positions}
  Fee cost for this trade: {fee_pct:.1f}% round-trip

RULES:
- Stock must move MORE than {fee_pct:.1f}% just to break even on fees.
- In a STRONG UPTREND, high RSI (60-70) and high Stochastic (80+) are signs of MOMENTUM, not overbought. Buy momentum.
- Only treat RSI > 80 as truly overbought.
- If fundamentals are strong (quality > 0.5) and trend is bullish, BUY even if RSI is elevated.
- If sentiment AND geopolitics are both negative, be cautious.
- If past trades on this stock were mostly losses, lower conviction.
- Set your own target and stop based on the setup.
- Risk/reward must be at least 2:1.

Respond with ONLY this JSON:
{{"action": "BUY" or "SKIP", "conviction": 0.0-1.0, "position_pct": 5-20, "reasoning": "2-3 sentences explaining your full analysis", "target_pct": float, "stop_pct": float, "hold_days": 1-7}}"""

    start = time.time()
    result = _call_llm(prompt)
    elapsed = time.time() - start

    if "error" in result:
        logger.warning("LLM evaluation failed for %s: %s — using ML confidence", ticker, result.get("error"))
        return {
            "action": "BUY" if confidence >= 0.55 else "SKIP",
            "conviction": confidence,
            "position_pct": 10 if confidence >= 0.60 else 8,
            "reasoning": f"LLM unavailable. ML confidence {confidence:.2f}.",
            "target_pct": 8.0, "stop_pct": 3.0, "hold_days": 3,
            "source": "fallback",
        }

    action = result.get("action", "SKIP").upper()
    if action not in ("BUY", "SKIP"):
        action = "SKIP"

    conviction = max(0.0, min(1.0, float(result.get("conviction", 0.5))))
    position_pct = max(5, min(20, int(result.get("position_pct", 10))))
    target_pct = max(2.0, min(25.0, float(result.get("target_pct", 8.0))))
    stop_pct = max(1.0, min(8.0, float(result.get("stop_pct", 3.0))))
    hold_days = max(1, min(7, int(result.get("hold_days", 3))))
    reasoning = result.get("reasoning", "No reasoning provided")

    logger.info("LLM EVAL %s: %s (conv=%.2f, pos=%d%%, +%.1f%%/-%.1f%%) [%s, %.0fms] — %s",
                ticker.replace('.NS',''), action, conviction, position_pct,
                target_pct, stop_pct, result.get("source", "?"), elapsed * 1000, reasoning[:100])

    return {
        "action": action, "conviction": conviction, "position_pct": position_pct,
        "reasoning": reasoning, "target_pct": target_pct, "stop_pct": stop_pct,
        "hold_days": hold_days, "source": result.get("source", "unknown"),
    }



def evaluate_portfolio(
    portfolio_value: float,
    cash: float,
    open_positions: list,
    closed_trades_summary: Dict,
    market_regime: str = "unknown",
) -> Dict:
    """
    Weekly portfolio review — LLM evaluates overall strategy and suggests adjustments.
    Called by the weekly retrain cycle.
    """
    wins = closed_trades_summary.get("wins", 0)
    losses = closed_trades_summary.get("losses", 0)
    total = wins + losses
    wr = wins / total * 100 if total > 0 else 0
    net_pnl = closed_trades_summary.get("net_pnl", 0)
    avg_win = closed_trades_summary.get("avg_win", 0)
    avg_loss = closed_trades_summary.get("avg_loss", 0)

    positions_text = ""
    for p in open_positions[:5]:
        positions_text += f"  {p.get('ticker','?')}: entry Rs {p.get('entry_price',0):,.0f}, current PnL {p.get('pnl_pct',0):+.1f}%, held {p.get('days_held',0)}d\n"

    prompt = f"""You are Argus, an AI trading bot. Review your performance and suggest strategy changes.

PERFORMANCE (last {total} trades):
Win rate: {wr:.1f}% ({wins}W / {losses}L)
Net P&L: Rs {net_pnl:+,.0f} (after fees)
Avg win: {avg_win:+.1f}% | Avg loss: {avg_loss:+.1f}%
Portfolio: Rs {portfolio_value:,.0f} (started Rs 50,000)
Cash available: Rs {cash:,.0f}
Market regime: {market_regime}

OPEN POSITIONS:
{positions_text if positions_text else '  None'}

ANALYZE:
1. What's working and what's not?
2. Should you be more aggressive or more conservative?
3. What sectors or stock types should you focus on?
4. Should you change your target/stop strategy?
5. Any specific actions for next week?

Respond with JSON:
{{"assessment": "1-2 sentence overall assessment", "strategy_change": "specific change to make", "aggression": "increase" or "decrease" or "maintain", "focus_sectors": ["sector1", "sector2"], "target_adjustment": "raise" or "lower" or "keep", "stop_adjustment": "tighten" or "loosen" or "keep"}}"""

    result = _call_llm(prompt)

    if "error" in result:
        return {"assessment": "LLM unavailable for review", "strategy_change": "none"}

    logger.info("PORTFOLIO REVIEW: %s | Strategy: %s | Aggression: %s",
                result.get("assessment", "?")[:60],
                result.get("strategy_change", "?")[:60],
                result.get("aggression", "?"))

    return result


def evaluate_exit(
    ticker: str,
    entry_price: float,
    current_price: float,
    days_held: int,
    pnl_pct: float,
    features: Dict,
    sentiment: float = 0.0,
) -> Dict:
    """
    Ask LLM: should Argus exit this position now, or hold?
    Called during the risk check loop for positions that haven't hit hard stops.
    """
    prompt = f"""You are Argus. You hold {ticker.replace('.NS','')} bought at Rs {entry_price:,.0f}, now at Rs {current_price:,.0f} ({pnl_pct:+.1f}%), held {days_held} days.

Current sentiment: {sentiment:+.2f}
RSI: {features.get('t_rsi', 50):.0f} | Trend: {'UP' if features.get('t_ema_signal', 0) > 0 else 'DOWN'}

Should you:
A) HOLD — momentum is building, let it run
B) EXIT — take profit/cut loss now
C) TIGHTEN — move stop loss closer to lock gains

Respond JSON: {{"action": "HOLD" or "EXIT" or "TIGHTEN", "reasoning": "1 sentence"}}"""

    result = _call_llm(prompt)
    if "error" in result:
        return {"action": "HOLD", "reasoning": "LLM unavailable"}

    action = result.get("action", "HOLD").upper()
    if action not in ("HOLD", "EXIT", "TIGHTEN"):
        action = "HOLD"

    return {"action": action, "reasoning": result.get("reasoning", "")}


def evaluate_dip_opportunity(
    ticker: str,
    entry_price: float,
    current_price: float,
    drop_pct: float,
    fundamentals: Dict,
    sentiment: float,
    news_headline: str = "",
    portfolio_value: float = 50000,
    cash_available: float = 0,
    existing_qty: int = 0,
) -> Dict:
    """
    Ask LLM: A stock we hold dropped on bad news but fundamentals are strong.
    Should we buy more (average down) or exit?
    Gets full data: fundamentals, MiroFish, geopolitics, past trades.
    """
    quality = fundamentals.get("f_quality_score", 0)
    growth = fundamentals.get("f_growth_score", 0)
    value = fundamentals.get("f_value_score", 0)
    roe = fundamentals.get("f_roe_zscore", 0)
    debt = fundamentals.get("f_debt_zscore", 0)
    pe = fundamentals.get("f_pe_zscore", 0)
    fii = fundamentals.get("f_fii_holding", 0)
    momentum = fundamentals.get("f_momentum_score", 0)

    # MiroFish sector sentiment
    mirofish_text = ""
    try:
        from pathlib import Path
        import json as _json
        mf = _json.load(open(Path("data/mirofish_latest.json")))
        from config.stocks import get_sector
        sector = get_sector(ticker)
        sector_sent = mf.get("sector_sentiment", {}).get(sector, 0)
        if sector_sent != 0:
            mirofish_text = f"MiroFish {sector} sector sentiment: {sector_sent:+.2%}"
    except Exception:
        pass

    # Geopolitical context
    geo_text = ""
    try:
        from src.ingestion.geopolitical_feed import get_latest_impact, get_recent_events
        geo = get_latest_impact()
        ticker_geo = geo.get("ticker_impact", {}).get(ticker, 0)
        if ticker_geo != 0:
            geo_text = f"Geopolitical impact on this stock: {ticker_geo:+.2f}"
        events = get_recent_events(3)
        if events:
            geo_text += "\nRecent events: " + " | ".join(
                e.get("title", "")[:50] for e in events[:2]
            )
    except Exception:
        pass

    # Past trades
    past_text = ""
    try:
        import sqlite3
        from config.settings import DB_PATH
        conn = sqlite3.connect(DB_PATH)
        past = conn.execute(
            "SELECT outcome_pct FROM pattern_memory WHERE ticker = ? AND exit_ts IS NOT NULL",
            (ticker,)
        ).fetchall()
        conn.close()
        if past:
            wins = sum(1 for p in past if p[0] > 0)
            avg = sum(p[0] for p in past) / len(past)
            past_text = f"Past {len(past)} trades on this stock: {wins} wins, avg {avg:+.1f}%"
    except Exception:
        pass

    prompt = f"""You are Argus, an AI trading bot. A stock you hold has DROPPED sharply on bad news.
Decide: is this a PANIC SELL (exit) or a BUYING OPPORTUNITY (average down and hold)?

═══ {ticker.replace('.NS','')} — DROPPED {drop_pct:+.1f}% ═══

PRICE: Entry Rs {entry_price:,.0f} → Now Rs {current_price:,.0f} ({drop_pct:+.1f}%)
Currently holding: {existing_qty} shares
Bad news headline: "{news_headline[:120]}"
FinBERT sentiment: {sentiment:+.2f} (very negative)

FUNDAMENTALS (z-scores vs sector — positive = better than peers):
  Quality: {quality:+.2f} (ROE: {roe:+.2f}, Debt: {debt:+.2f})
  Growth: {growth:+.2f} | Value: {value:+.2f} (PE: {pe:+.2f})
  Momentum: {momentum:+.2f} | FII holding: {fii:.1%}
{f"  {mirofish_text}" if mirofish_text else ""}
{f"  {geo_text}" if geo_text else ""}
{f"  {past_text}" if past_text else ""}

PORTFOLIO: Cash Rs {cash_available:,.0f} of Rs {portfolio_value:,.0f}

KEY QUESTION: Is the bad news TEMPORARY or STRUCTURAL?
- Temporary (one bad quarter, management change, sector rotation): BUY MORE, hold 2-3 weeks
- Structural (fraud, regulatory ban, business model broken): EXIT immediately
- If quality > 0.5 and growth > 0, the company is fundamentally strong
- If value > 0, the stock is now CHEAP relative to peers — potential bargain

Respond JSON:
{{"action": "BUY_MORE" or "HOLD" or "EXIT", "conviction": 0.0-1.0, "add_pct": 0-15, "hold_weeks": 1-4, "reasoning": "2-3 sentences with full analysis", "target_recovery_pct": 5-25}}"""

    result = _call_llm(prompt)

    if "error" in result:
        if quality > 1.0 and value > 0.5 and drop_pct < -8:
            return {
                "action": "BUY_MORE", "conviction": 0.6, "add_pct": 5,
                "hold_weeks": 2, "target_recovery_pct": 15,
                "reasoning": f"LLM unavailable. Fundamentals strong (quality={quality:.1f}), stock oversold.",
                "source": "fallback",
            }
        return {"action": "HOLD", "conviction": 0.5, "reasoning": "LLM unavailable, staying cautious.", "source": "fallback"}

    action = result.get("action", "HOLD").upper()
    if action not in ("BUY_MORE", "HOLD", "EXIT"):
        action = "HOLD"

    logger.info("DIP EVAL %s: %s (conv=%.2f, add=%s%%, hold=%sw) — %s",
                ticker.replace('.NS',''), action,
                result.get("conviction", 0.5),
                result.get("add_pct", 0),
                result.get("hold_weeks", 0),
                result.get("reasoning", "")[:100])

    return {
        "action": action,
        "conviction": max(0, min(1, float(result.get("conviction", 0.5)))),
        "add_pct": max(0, min(15, int(result.get("add_pct", 0)))),
        "hold_weeks": max(1, min(4, int(result.get("hold_weeks", 2)))),
        "target_recovery_pct": max(5, min(25, float(result.get("target_recovery_pct", 10)))),
        "reasoning": result.get("reasoning", ""),
        "source": result.get("source", "unknown"),
    }
