"""
Cognitive Integrator — Main entry point for the cognitive layer.
Wraps the ensemble scorer to adjust confidence scores based on memory and reasoning.
"""
import logging
import functools
import time
from datetime import datetime
from typing import Dict, Optional

from config.settings import ENABLE_COGNITIVE_LAYER, COGNITIVE_TIMEOUT_MS

from .memory_retriever import memory_retriever
from .context_builder import context_builder
from .reasoner import reasoner
from .working_memory import working_memory
from .evaluator import evaluator, install_evaluator
from .reflection import reflection_engine, install_reflection
from .strategy import strategy_tracker, derive_strategy_tag, install_strategy_tracker

logger = logging.getLogger("cognition.integrator")


class CognitiveIntegrator:
    """Orchestrates cognitive layer and patches ensemble scorer."""

    # Max milliseconds per stock before skipping cognitive processing (from config)
    COGNITIVE_TIMEOUT_MS = COGNITIVE_TIMEOUT_MS

    def __init__(self):
        self.installed = False
        self.original_score_batch = None

    def install(self):
        """Install cognitive layer by wrapping ensemble_scorer.score_batch."""
        if not ENABLE_COGNITIVE_LAYER:
            logger.info("Cognitive layer disabled — skipping installation")
            return

        if self.installed:
            return

        try:
            from src.ml.models.ensemble import ensemble_scorer
        except ImportError as e:
            logger.error("Cannot import ensemble_scorer: %s — cognitive layer disabled", e)
            return

        # Store original method
        self.original_score_batch = ensemble_scorer.score_batch

        # Create wrapper
        @functools.wraps(self.original_score_batch)
        def cognitive_score_batch(features_map: Dict[str, Dict[str, float]]) -> Dict[str, float]:
            """
            Wrapped score_batch that applies cognitive adjustments.
            """
            # 1. Get raw scores from original ensemble
            raw_scores = self.original_score_batch(features_map)

            try:
                # 2. Apply cognitive adjustment per ticker
                adjusted_scores = {}
                adjustments = []

                for ticker, features in features_map.items():
                    score_detail = raw_scores.get(ticker, {})
                    # score_batch returns dicts with confidence_score, xgboost_score, etc.
                    if isinstance(score_detail, dict):
                        raw_score = score_detail.get("confidence_score", 0.0)
                    else:
                        raw_score = float(score_detail)
                        score_detail = {"confidence_score": raw_score}

                    adjusted = self._apply_cognitive_adjustment(ticker, features, raw_score)

                    # Preserve the full score dict but update confidence_score
                    final_detail = dict(score_detail)
                    final_detail["confidence_score"] = adjusted["adjusted_score"]
                    adjusted_scores[ticker] = final_detail
                    adjustments.append({
                        "ticker": ticker,
                        "raw_score": raw_score,
                        "adjusted_score": adjusted["adjusted_score"],
                        "adjustment_factor": adjusted["adjustment_factor"],
                        "confidence_delta": adjusted["confidence_delta"],
                        "reason_code": adjusted["reason_code"],
                        "similar_trades_count": adjusted["similar_trades_count"],
                        "reasoning_mode": adjusted.get("reasoning_mode", "RULE_BASED"),
                        "fallback_triggered": adjusted.get("fallback_triggered", False),
                    })

                # Summary logging
                llm_count = sum(1 for a in adjustments if a.get("reasoning_mode") == "LLM")
                fallback_count = sum(1 for a in adjustments if a.get("fallback_triggered") == True)
                logger.info("Cognitive batch: %d tickers, LLM=%d, fallback=%d",
                            len(adjustments), llm_count, fallback_count)

                # 3. Record cycle in working memory
                # We need top trades (ranked by adjusted score) – will be added later by scheduler
                # For now, just store adjustments
                working_memory.record_cycle(
                    timestamp=datetime.now(),
                    top_trades=[],  # Will be filled by scheduler after ranking
                    adjustments=adjustments,
                )

                logger.debug("Cognitive scoring complete: %d tickers, avg adjustment %.3f",
                             len(adjusted_scores),
                             sum(a["adjustment_factor"] for a in adjustments) / len(adjustments) if adjustments else 1.0)
                return adjusted_scores
            except Exception as e:
                logger.error("Cognitive scoring batch failed: %s — falling back to raw scores", e)
                # Return raw scores (original ensemble output)
                return raw_scores

        # Replace method
        ensemble_scorer.score_batch = cognitive_score_batch
        self.installed = True
        logger.info("Cognitive layer installed — ensemble_scorer.score_batch wrapped")

    def uninstall(self):
        """Restore original ensemble scorer."""
        if not self.installed:
            return

        from src.ml.models.ensemble import ensemble_scorer
        ensemble_scorer.score_batch = self.original_score_batch
        self.installed = False
        logger.info("Cognitive layer uninstalled")

    def _apply_cognitive_adjustment(
        self,
        ticker: str,
        features: Dict[str, float],
        raw_score: float,
    ) -> Dict:
        """
        Run full cognitive pipeline for a single ticker.
        Returns dict with adjusted_score and metadata.
        """
        try:
            start = time.perf_counter()
            timeout_sec = self.COGNITIVE_TIMEOUT_MS / 1000.0

            # 1. Memory retrieval
            feature_tuple = memory_retriever.prepare_feature_tuple(features)
            similar_trades = memory_retriever.get_similar_trades(ticker, feature_tuple)
            if time.perf_counter() - start > timeout_sec:
                logger.warning("%s: cognitive processing timeout after retrieval", ticker)
                raise TimeoutError("Cognitive pipeline timeout")

            # 2. Context building
            context = context_builder.build(ticker, features, similar_trades)
            if time.perf_counter() - start > timeout_sec:
                logger.warning("%s: cognitive processing timeout after context building", ticker)
                raise TimeoutError("Cognitive pipeline timeout")

            # 3. Reasoning
            adjustment = reasoner.reason(context)
            if time.perf_counter() - start > timeout_sec:
                logger.warning("%s: cognitive processing timeout after reasoning", ticker)
                raise TimeoutError("Cognitive pipeline timeout")

            # 4. Apply cognitive adjustment
            adjusted = raw_score * adjustment["adjustment_factor"] + adjustment["confidence_delta"]
            adjusted = max(0.0, min(1.0, adjusted))  # clamp to [0,1]

            # 5. Apply reflection layer adjustments
            avg_similarity = None
            if similar_trades:
                avg_similarity = sum(t["similarity"] for t in similar_trades) / len(similar_trades)
            adjusted = reflection_engine.apply_reflection_adjustment(
                adjusted_confidence=adjusted,
                similarity_score=avg_similarity
            )
            # Final clamp (safety)
            adjusted = max(0.0, min(1.0, adjusted))

            # 6. Apply strategy weighting
            strategy_tag = derive_strategy_tag(features, regime=None)
            adjusted_before_strategy = adjusted
            adjusted = strategy_tracker.apply_strategy_weighting(adjusted, strategy_tag)
            adjusted = max(0.0, min(1.0, adjusted))
            strategy_multiplier = adjusted / adjusted_before_strategy if adjusted_before_strategy > 0 else 1.0

            elapsed_ms = (time.perf_counter() - start) * 1000
            logger.debug("%s: raw %.3f → adjusted %.3f (factor %.3f, delta %.3f) in %.1f ms | "
                         "strategy %s (mult %.3f)",
                         ticker, raw_score, adjusted,
                         adjustment["adjustment_factor"], adjustment["confidence_delta"], elapsed_ms,
                         strategy_tag, strategy_multiplier)

            # 6. Record adjustment for evaluation
            evaluator.record_adjustment(
                ticker=ticker,
                original_confidence=raw_score,
                adjusted_confidence=adjusted,
                adjustment_factor=adjustment["adjustment_factor"],
                reason_code=adjustment["reason_code"],
                avg_similarity=avg_similarity,
            )

            return {
                "adjusted_score": adjusted,
                "adjustment_factor": adjustment["adjustment_factor"],
                "confidence_delta": adjustment["confidence_delta"],
                "reason_code": adjustment["reason_code"],
                "similar_trades_count": len(similar_trades),
                "reasoning_mode": adjustment.get("mode", "RULE_BASED"),
                "fallback_triggered": adjustment.get("fallback_triggered", False),
            }

        except Exception as e:
            logger.warning("Cognitive adjustment failed for %s: %s — using raw score", ticker, e)
            # Record baseline (no adjustment) for evaluation
            evaluator.record_adjustment(
                ticker=ticker,
                original_confidence=raw_score,
                adjusted_confidence=raw_score,
                adjustment_factor=1.0,
                reason_code="ERROR",
                avg_similarity=None,
            )
            return {
                "adjusted_score": raw_score,
                "adjustment_factor": 1.0,
                "confidence_delta": 0.0,
                "reason_code": "ERROR",
                "similar_trades_count": 0,
                "reasoning_mode": "ERROR",
                "fallback_triggered": True,
            }


# Global instance
integrator = CognitiveIntegrator()


# Helper to install from scheduler
def install_cognitive_layer():
    """Public entry point to install cognitive layer."""
    install_evaluator()   # Ensure cognitive evaluator is active
    install_reflection()  # Ensure reflection engine is active
    install_strategy_tracker()  # Ensure strategy tracker is active
    integrator.install()
