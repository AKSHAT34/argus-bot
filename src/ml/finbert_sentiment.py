"""
FinBERT Sentiment Engine for Argus
Uses ProsusAI/finbert (BERT fine-tuned on financial text) for accurate
sentiment analysis of news headlines and MiroFish agent posts.

Replaces keyword-based sentiment matching with contextual understanding.
Runs on CPU (~440MB RAM, ~80ms per headline).
"""
import logging
from typing import Dict, List, Optional, Tuple

logger = logging.getLogger("ml.finbert_sentiment")

_finbert_instance = None


class FinBERTSentiment:
    """Lazy-loaded singleton for FinBERT sentiment analysis."""

    def __init__(self):
        self._pipeline = None
        self._loaded = False

    def _ensure_loaded(self):
        """Load model on first use, not at import time."""
        if self._loaded:
            return
        try:
            from transformers import pipeline as hf_pipeline
            logger.info("Loading FinBERT model (first use)...")
            self._pipeline = hf_pipeline(
                "sentiment-analysis",
                model="ProsusAI/finbert",
                device=-1,  # CPU
                truncation=True,
                max_length=512,
            )
            self._loaded = True
            logger.info("FinBERT loaded successfully")
        except Exception as e:
            logger.warning("FinBERT failed to load: %s — falling back to keyword sentiment", e)
            self._loaded = False

    @property
    def is_available(self) -> bool:
        """Check if FinBERT is loaded and ready."""
        self._ensure_loaded()
        return self._pipeline is not None

    def score_headline(self, text: str) -> Dict:
        """
        Score a single headline.

        Returns:
            {
                "label": "positive"|"negative"|"neutral",
                "score": 0.0-1.0 (confidence),
                "sentiment_value": -1.0 to +1.0
            }
        """
        self._ensure_loaded()
        if not self._pipeline or not text or not text.strip():
            return {"label": "neutral", "score": 0.5, "sentiment_value": 0.0}

        try:
            result = self._pipeline(text[:512])[0]
            label = result["label"]
            confidence = result["score"]

            # Convert to -1 to +1 scale
            if label == "positive":
                sentiment_value = confidence
            elif label == "negative":
                sentiment_value = -confidence
            else:
                sentiment_value = 0.0

            return {
                "label": label,
                "score": confidence,
                "sentiment_value": round(sentiment_value, 4),
            }
        except Exception as e:
            logger.debug("FinBERT scoring error: %s", e)
            return {"label": "neutral", "score": 0.5, "sentiment_value": 0.0}

    def score_batch(self, texts: List[str]) -> List[Dict]:
        """Score multiple headlines efficiently."""
        self._ensure_loaded()
        if not self._pipeline or not texts:
            return [{"label": "neutral", "score": 0.5, "sentiment_value": 0.0}] * len(texts)

        try:
            clean = [t[:512] for t in texts if t and t.strip()]
            if not clean:
                return [{"label": "neutral", "score": 0.5, "sentiment_value": 0.0}] * len(texts)

            results = self._pipeline(clean, batch_size=16)
            scored = []
            for r in results:
                label = r["label"]
                conf = r["score"]
                if label == "positive":
                    val = conf
                elif label == "negative":
                    val = -conf
                else:
                    val = 0.0
                scored.append({"label": label, "score": conf, "sentiment_value": round(val, 4)})
            return scored
        except Exception as e:
            logger.debug("FinBERT batch error: %s", e)
            return [{"label": "neutral", "score": 0.5, "sentiment_value": 0.0}] * len(texts)

    def aggregate_ticker_sentiment(
        self, headlines: List[Dict]
    ) -> Dict[str, float]:
        """
        Aggregate sentiment per ticker from scored headlines.

        Args:
            headlines: List of {"ticker": "SBIN.NS", "title": "...", "sentiment_value": 0.8}

        Returns:
            {"SBIN.NS": 0.65, "TCS.NS": -0.3, ...}
        """
        from collections import defaultdict

        ticker_scores = defaultdict(list)
        for h in headlines:
            ticker = h.get("ticker")
            val = h.get("sentiment_value", 0.0)
            if ticker and val != 0.0:
                ticker_scores[ticker].append(val)

        return {
            ticker: round(sum(scores) / len(scores), 4)
            for ticker, scores in ticker_scores.items()
            if scores
        }

    def aggregate_sector_sentiment(
        self, texts: List[str]
    ) -> Dict[str, float]:
        """
        Score texts and extract sector-level sentiment.
        Uses FinBERT for English text, keyword fallback for Chinese/non-Latin text.

        Returns:
            {"IT": 0.05, "BANKING": -0.08, ...}
        """
        if not texts:
            return {}

        sector_keywords = {
            "IT": ["tech", "software", "it ", "digital", "tcs", "infy", "wipro", "hcl",
                   "persistent", "tejas", "科技", "软件", "信息技术"],
            "BANKING": ["bank", "npa", "credit", "loan", "rbi", "hdfc", "icici", "sbi",
                        "axis", "kotak", "银行", "信贷", "金融", "保险"],
            "PHARMA": ["pharma", "drug", "health", "hospital", "medicine", "cipla",
                       "医疗", "医药", "健康", "制药"],
            "AUTO": ["auto", "car", "vehicle", "ev ", "electric", "maruti", "eicher",
                     "汽车", "电动"],
            "FMCG": ["fmcg", "consumer", "food", "retail", "itc", "hindustan",
                     "消费", "零售"],
            "ENERGY": ["oil", "gas", "energy", "power", "reliance", "ongc", "ntpc",
                       "石油", "能源", "电力", "crude", "油价"],
            "METALS": ["metal", "steel", "mining", "iron", "tata steel", "jsw",
                       "金属", "钢铁", "矿"],
            "REALTY": ["real estate", "property", "housing", "dlf", "房地产"],
            "TELECOM": ["telecom", "5g", "airtel", "jio", "bharti", "电信"],
        }

        bullish_words = {
            "buy", "bullish", "up", "gain", "rally", "surge", "growth", "positive",
            "strong", "outperform", "upgrade", "recommend",
            "买入", "看涨", "上涨", "增长", "强劲", "积极", "乐观", "推荐",
            "坚韧", "韧性", "机会", "利好", "反弹", "稳定", "受益", "突出",
        }
        bearish_words = {
            "sell", "bearish", "down", "fall", "crash", "decline", "weak", "negative",
            "fear", "risk", "underperform", "downgrade", "reduce",
            "卖出", "看跌", "下跌", "下降", "疲软", "消极", "悲观", "风险",
            "恐慌", "抛售", "减持", "利空", "波动", "不确定", "暴跌", "承压",
        }

        from collections import defaultdict
        sector_scores = defaultdict(list)

        for text in texts:
            if not text or not text.strip():
                continue

            text_lower = text.lower()

            # Detect if text is mostly non-Latin (Chinese/CJK)
            latin_chars = sum(1 for c in text if c.isascii() and c.isalpha())
            total_chars = sum(1 for c in text if c.isalpha() or ord(c) > 127)
            is_chinese = total_chars > 0 and (latin_chars / max(total_chars, 1)) < 0.3

            if is_chinese:
                # Keyword-based scoring for Chinese text
                bull = sum(1 for w in bullish_words if w in text_lower)
                bear = sum(1 for w in bearish_words if w in text_lower)
                total = bull + bear
                if total == 0:
                    continue
                val = (bull - bear) / total
            else:
                # FinBERT for English text
                result = self.score_headline(text)
                val = result["sentiment_value"]
                if val == 0.0:
                    continue

            # Map to sectors
            for sector, keywords in sector_keywords.items():
                if any(kw in text_lower for kw in keywords):
                    sector_scores[sector].append(val)

        adjustments = {}
        for sector, scores in sector_scores.items():
            if scores:
                avg = sum(scores) / len(scores)
                adjustments[sector] = round(max(-0.15, min(0.15, avg * 0.15)), 4)

        if adjustments:
            logger.info("Sector sentiment (FinBERT+keywords): %s", adjustments)

        return adjustments


def get_finbert() -> FinBERTSentiment:
    """Get the global FinBERT singleton (lazy-loaded)."""
    global _finbert_instance
    if _finbert_instance is None:
        _finbert_instance = FinBERTSentiment()
    return _finbert_instance
