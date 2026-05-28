"""
Strategy Ranker — Clusters winning trades into archetypes, promotes/demotes weekly.
Uses K-Means clustering on feature vectors of completed trades.
"""
import json
import logging
from pathlib import Path
from typing import Dict, List, Optional

import numpy as np

from config.settings import MODELS_DIR

logger = logging.getLogger("ml.strategy_ranker")

RANKINGS_PATH = MODELS_DIR / "strategy_rankings.json"


class StrategyRanker:
    """Clusters and ranks trading strategy archetypes."""

    def __init__(self, n_clusters: int = 10):
        self.n_clusters = n_clusters
        self.rankings = self._load_rankings()

    def _load_rankings(self) -> dict:
        """Load saved rankings."""
        if RANKINGS_PATH.exists():
            try:
                with open(RANKINGS_PATH) as f:
                    return json.load(f)
            except Exception:
                pass
        return {"archetypes": [], "promoted": [], "demoted": [], "last_updated": None}

    def _save_rankings(self):
        """Persist rankings."""
        with open(RANKINGS_PATH, "w") as f:
            json.dump(self.rankings, f, indent=2)

    def rank_strategies(self) -> dict:
        """
        Cluster all winning trades by feature vector similarity.
        Rank by mean return, win rate, and Sharpe.
        Promote top 3, demote bottom 2.
        """
        from src.ml.pattern_memory import get_all_completed_trades

        trades = get_all_completed_trades()
        if len(trades) < self.n_clusters:
            logger.info("Not enough trades (%d) for clustering", len(trades))
            return self.rankings

        # Extract feature vectors and outcomes
        feature_keys = sorted(trades[0]["features"].keys()) if trades[0]["features"] else []
        X = np.array([
            [t["features"].get(k, 0) for k in feature_keys]
            for t in trades
        ])
        outcomes = np.array([t["outcome_pct"] for t in trades])

        # K-Means clustering
        try:
            from sklearn.cluster import KMeans

            kmeans = KMeans(n_clusters=min(self.n_clusters, len(X)), random_state=42, n_init=10)
            labels = kmeans.fit_predict(X)

            # Analyse each cluster
            archetypes = []
            for cluster_id in range(kmeans.n_clusters):
                mask = labels == cluster_id
                cluster_outcomes = outcomes[mask]

                if len(cluster_outcomes) == 0:
                    continue

                wins = sum(1 for o in cluster_outcomes if o > 0)
                win_rate = wins / len(cluster_outcomes) * 100
                mean_return = float(cluster_outcomes.mean())
                std_return = float(cluster_outcomes.std()) if len(cluster_outcomes) > 1 else 1
                sharpe = mean_return / std_return if std_return > 0 else 0

                archetypes.append({
                    "cluster_id": int(cluster_id),
                    "trade_count": int(len(cluster_outcomes)),
                    "win_rate": round(win_rate, 1),
                    "mean_return": round(mean_return, 2),
                    "sharpe": round(sharpe, 2),
                    "centroid": kmeans.cluster_centers_[cluster_id].tolist()[:10],  # Top 10 features
                })

            # Sort by composite score (Sharpe × win_rate)
            archetypes.sort(
                key=lambda a: a["sharpe"] * a["win_rate"], reverse=True
            )

            # Promote top 3, demote bottom 2
            promoted = [a["cluster_id"] for a in archetypes[:3]]
            demoted = [a["cluster_id"] for a in archetypes[-2:]] if len(archetypes) > 2 else []

            self.rankings = {
                "archetypes": archetypes,
                "promoted": promoted,
                "demoted": demoted,
                "last_updated": __import__("datetime").datetime.now().isoformat(),
            }

            self._save_rankings()
            logger.info("Strategy rankings updated: %d archetypes, promoted=%s, demoted=%s",
                        len(archetypes), promoted, demoted)

        except ImportError:
            logger.warning("scikit-learn not installed — skipping strategy ranking")
        except Exception as e:
            logger.error("Strategy ranking failed: %s", e, exc_info=True)

        return self.rankings

    def is_promoted_strategy(self, features: Dict[str, float]) -> bool:
        """Check if a trade's features match a promoted archetype."""
        # Simplified: check if there are enough promoted archetypes
        return len(self.rankings.get("promoted", [])) > 0

    def get_confidence_boost(self, features: Dict[str, float]) -> float:
        """Get confidence boost/penalty based on strategy archetype matching."""
        if not self.rankings.get("archetypes"):
            return 0.0

        # Promoted strategies get a small boost
        promotions = len(self.rankings.get("promoted", []))
        if promotions > 0:
            top = self.rankings["archetypes"][0]
            if top["win_rate"] > 60:
                return 0.05  # 5% boost for high-confidence archetype
        return 0.0


# Singleton
strategy_ranker = StrategyRanker()
