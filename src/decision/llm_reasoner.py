"""
LLM Trade Reasoner — DeepSeek-powered pre-trade analysis.
Before each trade, sends features + context to DeepSeek for reasoning.
Can adjust confidence or veto trades based on risk assessment.

Cost: ~$0.001 per trade call (~$0.01/day at 10 trades).
"""
import logging
import json
import os
import sqlite3
import time
from datetime import datetime
from typing import Dict, Optional, Tuple

import requests

logger = logging.getLogger("decision.llm_reasoner")

DEEPSEEK_API_KEY = os.getenv("DEEPSEEK_API_KEY", "")
DEEPSEEK_API_URL = "https://api.deepseek.com/v1/chat/completions"
DEEPSEEK_MODEL = "deepseek-chat"
TIMEOUT_SECONDS = 10


def _init_db():
    """Create llm_reasoning table if not exists."""
    from config.settings import DB_PATH
    conn = sqlite3.connect(DB_PATH)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS llm_reasoning (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            ticker TEXT NOT NULL,
            timestamp TEXT NOT NULL,
            prompt_summary TEXT,
            reasoning TEXT,
            confidence_adj REAL DEFAULT 0.0,
            risk_flag INTEGER DEFAULT 0,
            cost_tokens INTEGER DEFAULT 0
        )
    """)
    conn.commit()
    conn.close()


_init_db()


def reason_trade(
    ticker: str,
    features: Dict[str, float],
    news_headlines: list = None,
    sentiment: float = 0.0,
    regime: str = "unknown",
    mirofish_sector: float = 0.0,
) -> Dict:
    """
    Ask DeepSeek to reason about a potential trade.

    Returns:
        {
            "reasoning": "text explanation",
            "confidence_adjustment": -0.2 to +0.2,
            "risk_flag": True/False,
            "cost_tokens": int,
        }
    """
    if not DEEPSEEK_API_KEY:
        return _default_result()

    # Build compact prompt with key data points
    key_features = {
        "RSI": features.get("t_rsi", 50),
        "MACD_signal": features.get("t_macd_signal", 0),
        "EMA_cross": features.get("t_ema_signal", 0),
        "Supertrend": features.get("t_supertrend_signal", 0),
        "BB_position": features.get("t_bb_position", 50),
        "Volume_ratio": features.get("t_volume_ratio", 1),
        "ADX": features.get("t_adx", 20),
        "Sentiment": round(sentiment, 3),
        "MiroFish_sector": round(mirofish_sector, 3),
    }

    # Add multi-timeframe if available
    if "w_rsi" in features:
        key_features["Weekly_RSI"] = features.get("w_rsi", 50)
        key_features["Weekly_trend"] = features.get("w_trend", 0)
        key_features["MTF_alignment"] = features.get("mtf_alignment", 0)

    news_text = ""
    if news_headlines:
        news_text = "\nRecent news: " + "; ".join(news_headlines[:5])

    prompt = f"""You are a quantitative trading analyst. Evaluate this BUY signal for {ticker.replace('.NS', '')} (Indian NSE stock).

Market regime: {regime}
Key indicators: {json.dumps(key_features)}
{news_text}

Respond in JSON only:
{{"reasoning": "1-2 sentence analysis", "confidence_adjustment": float between -0.2 and +0.2, "risk_flag": true if trade is too risky else false}}"""

    try:
        start = time.time()
        resp = requests.post(
            DEEPSEEK_API_URL,
            headers={
                "Authorization": f"Bearer {DEEPSEEK_API_KEY}",
                "Content-Type": "application/json",
            },
            json={
                "model": DEEPSEEK_MODEL,
                "messages": [{"role": "user", "content": prompt}],
                "temperature": 0.1,
                "max_tokens": 150,
                "response_format": {"type": "json_object"},
            },
            timeout=TIMEOUT_SECONDS,
        )
        elapsed = time.time() - start

        if resp.status_code != 200:
            logger.warning("DeepSeek API error %d: %s", resp.status_code, resp.text[:100])
            return _default_result()

        data = resp.json()
        content = data["choices"][0]["message"]["content"]
        tokens = data.get("usage", {}).get("total_tokens", 0)

        parsed = json.loads(content)
        reasoning = parsed.get("reasoning", "No reasoning provided")
        conf_adj = max(-0.2, min(0.2, float(parsed.get("confidence_adjustment", 0))))
        risk_flag = bool(parsed.get("risk_flag", False))

        result = {
            "reasoning": reasoning,
            "confidence_adjustment": round(conf_adj, 4),
            "risk_flag": risk_flag,
            "cost_tokens": tokens,
        }

        # Log to database
        _log_reasoning(ticker, prompt[:200], reasoning, conf_adj, risk_flag, tokens)

        logger.info("LLM reasoning for %s: adj=%+.2f risk=%s (%dms, %d tokens)",
                     ticker, conf_adj, risk_flag, elapsed * 1000, tokens)
        return result

    except requests.Timeout:
        logger.warning("DeepSeek timeout for %s (>%ds)", ticker, TIMEOUT_SECONDS)
        return _default_result()
    except Exception as e:
        logger.debug("LLM reasoning error for %s: %s", ticker, e)
        return _default_result()


def _default_result() -> Dict:
    """Default result when LLM is unavailable."""
    return {
        "reasoning": "LLM unavailable — using base confidence",
        "confidence_adjustment": 0.0,
        "risk_flag": False,
        "cost_tokens": 0,
    }


def _log_reasoning(ticker, prompt_summary, reasoning, conf_adj, risk_flag, tokens):
    """Store reasoning in SQLite for audit trail."""
    try:
        from config.settings import DB_PATH
        conn = sqlite3.connect(DB_PATH)
        conn.execute(
            "INSERT INTO llm_reasoning (ticker, timestamp, prompt_summary, reasoning, confidence_adj, risk_flag, cost_tokens) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (ticker, datetime.now().isoformat(), prompt_summary, reasoning, conf_adj, int(risk_flag), tokens),
        )
        conn.commit()
        conn.close()
    except Exception as e:
        logger.debug("Failed to log reasoning: %s", e)


def get_recent_reasoning(limit: int = 10) -> list:
    """Get recent LLM reasoning entries for dashboard."""
    try:
        from config.settings import DB_PATH
        conn = sqlite3.connect(DB_PATH)
        rows = conn.execute(
            "SELECT ticker, timestamp, reasoning, confidence_adj, risk_flag FROM llm_reasoning ORDER BY id DESC LIMIT ?",
            (limit,),
        ).fetchall()
        conn.close()
        return [
            {"ticker": r[0], "timestamp": r[1], "reasoning": r[2],
             "confidence_adj": r[3], "risk_flag": bool(r[4])}
            for r in rows
        ]
    except Exception:
        return []
