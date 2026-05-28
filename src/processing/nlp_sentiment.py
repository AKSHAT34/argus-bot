"""
NLP Sentiment Engine — FinBERT scoring per news/social item per stock.
Model: yiyanghkust/finbert-tone (HuggingFace, ~400MB, CPU-friendly)
Output: sentiment_score float from -1.0 (very bearish) to +1.0 (very bullish) per stock.
"""
import logging
from collections import defaultdict
from datetime import datetime, timedelta
from typing import Dict, List, Optional

logger = logging.getLogger("processing.nlp_sentiment")

import json
import requests
from config.settings import OLLAMA_API_URL, OLLAMA_MODEL

# Ollama is opt-in — disabled by default since it's not running on the VPS
# and the 10-second timeout per text item slows down the pipeline.
try:
    from config.settings import ENABLE_OLLAMA_SENTIMENT
except ImportError:
    ENABLE_OLLAMA_SENTIMENT = False


def score_text(text: str) -> Dict[str, float]:
    """
    Score a single text for financial sentiment.

    Priority: FinBERT (accurate) → keyword fallback (fast).
    Optional: Ollama LLM scoring when ENABLE_OLLAMA_SENTIMENT is True.

    Returns:
        {positive: 0-1, negative: 0-1, neutral: 0-1}
    """
    # Try FinBERT first (most accurate)
    try:
        from src.ml.finbert_sentiment import get_finbert
        fb = get_finbert()
        if fb.is_available:
            result = fb.score_headline(text)
            label = result["label"]
            conf = result["score"]
            scores = {"positive": 0.0, "negative": 0.0, "neutral": 0.0}
            scores[label] = conf
            scores["neutral"] = max(0, 1.0 - conf) if label != "neutral" else conf
            return scores
    except Exception:
        pass

    # Keyword fallback
    if not ENABLE_OLLAMA_SENTIMENT:
        return _keyword_score(text)

    return _ollama_score(text)


def _ollama_score(text: str) -> Dict[str, float]:
    """Score text using a local Ollama LLM. Falls back to keywords on failure."""
    prompt = f"""You are an expert financial sentiment analyzer. Read the following news headline and score its sentiment regarding the mentioned company.
Output exactly ONE JSON object with a single key "score". The value must be a float between -1.0 (extremely bearish) and 1.0 (extremely bullish). 
Example output: {{"score": 0.8}}

Headline to analyze:
"{text[:512]}"
"""
    try:
        response = requests.post(
            OLLAMA_API_URL,
            json={
                "model": OLLAMA_MODEL,
                "prompt": prompt,
                "format": "json",
                "stream": False,
                "options": {
                    "temperature": 0.0
                }
            },
            timeout=10
        )
        response.raise_for_status()

        result = response.json()
        doc = json.loads(result.get("response", "{}"))
        raw_score = float(doc.get("score", 0.0))

        # Clamp between -1 and 1
        raw_score = max(-1.0, min(1.0, raw_score))

        # Map back to old shape for pipeline compatibility
        scores = {"positive": 0.0, "negative": 0.0, "neutral": 0.0}
        if raw_score > 0:
            scores["positive"] = raw_score
            scores["neutral"] = 1.0 - raw_score
        elif raw_score < 0:
            scores["negative"] = abs(raw_score)
            scores["neutral"] = 1.0 - abs(raw_score)
        else:
            scores["neutral"] = 1.0

        return scores

    except Exception as e:
        logger.debug("Ollama scoring failed: %s — falling back to keywords", e)
        return _keyword_score(text)



def _keyword_score(text: str) -> Dict[str, float]:
    """Fallback keyword-based sentiment scoring."""
    bullish = ["rally", "surge", "gain", "high", "up", "buy", "bull",
               "growth", "rise", "positive", "strong", "record", "boom",
               "outperform", "upgrade", "profit", "beat"]
    bearish = ["fall", "drop", "crash", "down", "sell", "bear",
               "decline", "weak", "loss", "negative", "concern", "fear",
               "downgrade", "miss", "default", "crisis"]

    text_lower = text.lower()
    bull_count = sum(1 for w in bullish if w in text_lower)
    bear_count = sum(1 for w in bearish if w in text_lower)
    total = bull_count + bear_count

    if total == 0:
        return {"positive": 0.0, "negative": 0.0, "neutral": 1.0}

    pos = bull_count / total
    neg = bear_count / total
    return {"positive": pos, "negative": neg, "neutral": max(0, 1 - pos - neg)}


def aggregate_sentiment(
    items: List[dict],
    recency_window_minutes: int = 30,
    lookback_hours: int = 2,
) -> Dict[str, float]:
    """
    Aggregate sentiment items per stock into a single score.

    Args:
        items: List of {source, ticker_mentioned, raw_text, timestamp}
        recency_window_minutes: Items within this window get 2× weight
        lookback_hours: Only consider items from the last N hours

    Returns:
        Dict of ticker → sentiment_score (-1.0 to +1.0)
    """
    now = datetime.now()
    cutoff = now - timedelta(hours=lookback_hours)
    recency_cutoff = now - timedelta(minutes=recency_window_minutes)

    # Group items by ticker
    ticker_items: Dict[str, List[dict]] = defaultdict(list)
    for item in items:
        ticker = item.get("ticker_mentioned", "MARKET")
        ticker_items[ticker].append(item)

    scores = {}

    for ticker, ticker_data in ticker_items.items():
        weighted_sum = 0.0
        total_weight = 0.0

        for item in ticker_data:
            text = item.get("raw_text", "")
            if not text:
                continue

            # Score the text
            text_scores = score_text(text)
            # Convert to -1 to +1 range
            item_score = text_scores["positive"] - text_scores["negative"]

            # Recency weight: recent items get 2× weight
            try:
                ts = datetime.fromisoformat(item.get("timestamp", now.isoformat()))
                weight = 2.0 if ts >= recency_cutoff else 1.0
            except (ValueError, TypeError):
                weight = 1.0

            weighted_sum += item_score * weight
            total_weight += weight

        if total_weight > 0:
            # Volume-weighted: more items = stronger signal
            base_score = weighted_sum / total_weight
            # Volume multiplier: caps at 2× when >= 10 items
            volume_factor = min(2.0, 1.0 + len(ticker_data) / 10.0)
            final_score = max(-1.0, min(1.0, base_score * volume_factor))
            scores[ticker] = round(final_score, 4)
        else:
            scores[ticker] = 0.0

    logger.info("Sentiment scores computed for %d tickers", len(scores))
    return scores


def get_sentiment_for_stock(ticker: str, items: List[dict]) -> float:
    """Get the sentiment score for a single stock."""
    relevant = [i for i in items if i.get("ticker_mentioned") == ticker]
    if not relevant:
        return 0.0

    scores = aggregate_sentiment(relevant)
    return scores.get(ticker, 0.0)
