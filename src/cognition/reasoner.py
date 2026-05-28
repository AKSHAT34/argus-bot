"""
Reasoning Engine — Produce decision adjustment signal based on structured context.
Uses DeepSeek v3.2 thinking model when API key available; otherwise rule‑based fallback.
"""
import json
import logging
import os
import time
from typing import Dict, Optional

from config.settings import COGNITIVE_MAX_TOKENS, COGNITIVE_TEMPERATURE, ENABLE_LLM_REASONING

logger = logging.getLogger("cognition.reasoner")


class Reasoner:
    """Generate adjustment factor from context."""

    def __init__(self):
        self.max_tokens = COGNITIVE_MAX_TOKENS
        self.temperature = COGNITIVE_TEMPERATURE
        self.api_key = os.getenv("DEEPSEEK_API_KEY", "")
        self.base_url = "https://api.deepseek.com/v1/chat/completions"
        # Use LLM only if API key present AND config explicitly enables it
        self.use_llm = bool(self.api_key) and ENABLE_LLM_REASONING
        self.timeout = 1.0  # seconds

    def reason(self, context: Dict) -> Dict:
        """
        Produce adjustment signal.

        Args:
            context: Output from context_builder.build()

        Returns:
            {
                "adjustment_factor": float,   # 0.5–1.5
                "confidence_delta": float,    # -0.2–+0.2
                "reason_code": str
            }
        """
        if self.use_llm:
            logger.debug("Reasoning mode: LLM")
            try:
                result = self._call_deepseek(context)
                result["mode"] = "LLM"
                result["fallback_triggered"] = False
                return result
            except Exception as e:
                logger.warning("DeepSeek API call failed: %s — falling back to rule‑based", e)
                result = self._rule_based_adjustment(context)
                result["mode"] = "RULE_BASED"
                result["fallback_triggered"] = True
                return result
        else:
            logger.debug("Reasoning mode: RULE_BASED")
            result = self._rule_based_adjustment(context)
            result["mode"] = "RULE_BASED"
            result["fallback_triggered"] = False
            return result

    def _call_deepseek(self, context: Dict) -> Dict:
        """Call DeepSeek v3.2 API."""
        import requests

        prompt = self._build_prompt(context)

        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }

        payload = {
            "model": "deepseek-chat",  # Use deepseek-chat for compatibility; could be deepseek-reasoner
            "messages": [
                {"role": "system", "content": "You are a trading assistant. Output ONLY valid JSON with keys adjustment_factor, confidence_delta, reason_code."},
                {"role": "user", "content": prompt},
            ],
            "max_tokens": self.max_tokens,
            "temperature": self.temperature,
            "response_format": {"type": "json_object"},
        }

        response = requests.post(self.base_url, headers=headers, json=payload, timeout=self.timeout)
        response.raise_for_status()
        result = response.json()

        content = result["choices"][0]["message"]["content"]
        parsed = json.loads(content)

        # Validate bounds
        parsed["adjustment_factor"] = self._clamp(parsed.get("adjustment_factor", 1.0), 0.5, 1.5)
        parsed["confidence_delta"] = self._clamp(parsed.get("confidence_delta", 0.0), -0.2, 0.2)
        parsed["reason_code"] = parsed.get("reason_code", "API_RESPONSE")

        logger.debug("DeepSeek reasoning: adjustment_factor=%.3f, confidence_delta=%.3f",
                     parsed["adjustment_factor"], parsed["confidence_delta"])
        return parsed

    def _rule_based_adjustment(self, context: Dict) -> Dict:
        """Deterministic rule‑based adjustment (no API calls)."""
        summary = context["similar_trades_summary"]

        factor = 1.0
        delta = 0.0
        reason_codes = []

        # Rule 1: Average outcome negative → reduce confidence
        if summary["avg_outcome"] < 0.0:
            factor *= 0.9
            delta -= 0.05
            reason_codes.append("AVG_OUTCOME_NEG")

        # Rule 2: High win rate (>60%) → increase confidence
        if summary["win_rate"] > 0.6:
            factor *= 1.1
            delta += 0.05
            reason_codes.append("HIGH_WIN_RATE")

        # Rule 3: Worst case < -3% → reduce confidence
        if summary["worst_case"] < -3.0:
            factor *= 0.85
            delta -= 0.08
            reason_codes.append("WORST_CASE_SEVERE")

        # Rule 4: Best case > +5% → increase confidence
        if summary["best_case"] > 5.0:
            factor *= 1.15
            delta += 0.08
            reason_codes.append("BEST_CASE_STRONG")

        # Clamp to allowed ranges
        factor = self._clamp(factor, 0.5, 1.5)
        delta = self._clamp(delta, -0.2, 0.2)

        reason = "_".join(reason_codes) if reason_codes else "NEUTRAL"

        logger.debug("Rule‑based adjustment: factor=%.3f, delta=%.3f, reason=%s",
                     factor, delta, reason)

        return {
            "adjustment_factor": round(factor, 3),
            "confidence_delta": round(delta, 3),
            "reason_code": reason,
        }

    def _build_prompt(self, context: Dict) -> str:
        """Build a concise prompt for DeepSeek."""
        summary = context["similar_trades_summary"]
        market = context["market_context"]

        prompt = f"""You are a quantitative trading assistant. Based on the following context, output a JSON object with three keys:
- "adjustment_factor" (float between 0.5 and 1.5): multiplier for position size. 1.0 means no change.
- "confidence_delta" (float between -0.2 and +0.2): additive adjustment to model confidence score.
- "reason_code" (string): short reason code.

Context:
- Similar past trades: {summary['count']} trades, win rate {summary['win_rate']*100:.1f}%, average outcome {summary['avg_outcome']:.2f}%, best {summary['best_case']:.2f}%, worst {summary['worst_case']:.2f}%.
- Market regime: {market['regime']}, VIX level: {market['vix_level']}, volatility score: {market['volatility']}.

Consider:
- High win rate & positive outcomes → increase confidence and position size.
- Low win rate & negative outcomes → reduce.
- High volatility → be cautious.
- Low volatility with positive edge → slightly increase.

Output ONLY valid JSON, no other text.
"""
        return prompt

    @staticmethod
    def _clamp(value: float, low: float, high: float) -> float:
        return max(low, min(high, value))


def get_reasoner() -> Reasoner:
    """Singleton instance."""
    if not hasattr(get_reasoner, "_instance"):
        get_reasoner._instance = Reasoner()
    return get_reasoner._instance


# Global instance
reasoner = get_reasoner()
