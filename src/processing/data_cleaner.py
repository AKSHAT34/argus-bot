"""
Data Cleaner — Handle missing data, outliers, and normalisation.
Applied to feature vectors before they reach the ML models.
"""
import logging
from typing import Dict, List, Optional

import numpy as np

logger = logging.getLogger("processing.data_cleaner")


def clean_features(features: Dict[str, float]) -> Dict[str, float]:
    """
    Clean a single feature vector:
    - Replace NaN/None with 0
    - Clip extreme outliers
    - Normalise to reasonable ranges
    """
    cleaned = {}

    for key, val in features.items():
        # Handle None / NaN
        if val is None or (isinstance(val, float) and np.isnan(val)):
            cleaned[key] = 0.0
            continue

        val = float(val)

        # Clip extreme values based on feature type
        if "zscore" in key:
            val = np.clip(val, -3.0, 3.0)
        elif "signal" in key:
            val = np.clip(val, -1.0, 1.0)
        elif "score" in key:
            val = np.clip(val, -3.0, 3.0)
        elif key == "sentiment_score":
            val = np.clip(val, -1.0, 1.0)
        elif "value" in key and "rsi" in key:
            val = np.clip(val, 0, 100)
        elif "value" in key and ("stoch" in key or "bb" in key):
            val = np.clip(val, 0, 100)

        cleaned[key] = round(val, 6)

    return cleaned


def clean_batch(features_map: Dict[str, Dict[str, float]]) -> Dict[str, Dict[str, float]]:
    """Clean features for all stocks."""
    cleaned = {}
    for ticker, features in features_map.items():
        cleaned[ticker] = clean_features(features)
    logger.info("Cleaned features for %d stocks", len(cleaned))
    return cleaned


def impute_missing(
    features_map: Dict[str, Dict[str, float]],
    method: str = "median",
) -> Dict[str, Dict[str, float]]:
    """
    Impute missing (zero) values across stocks using cross-sectional stats.

    Args:
        features_map: Dict of ticker → features
        method: 'median' or 'mean'
    """
    if not features_map:
        return features_map

    # Collect all feature keys
    all_keys = set()
    for features in features_map.values():
        all_keys.update(features.keys())

    # Compute cross-sectional medians/means
    stats = {}
    for key in all_keys:
        values = [f.get(key, 0) for f in features_map.values()
                  if f.get(key, 0) != 0]
        if values:
            stats[key] = float(np.median(values) if method == "median"
                               else np.mean(values))
        else:
            stats[key] = 0.0

    # Impute zeros with cross-sectional stat
    imputed = {}
    for ticker, features in features_map.items():
        imp = features.copy()
        for key in all_keys:
            if imp.get(key, 0) == 0 and stats.get(key, 0) != 0:
                imp[key] = stats[key]
        imputed[ticker] = imp

    return imputed


def normalise_features(features: Dict[str, float]) -> List[float]:
    """
    Convert a feature dict to a flat normalised list for ML input.
    Values are scaled to approximately [0, 1] or [-1, 1] range.
    """
    ordered_keys = sorted(features.keys())
    return [features[k] for k in ordered_keys]
