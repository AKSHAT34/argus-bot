"""
Stock Correlation Graph
Builds a correlation matrix from 90-day returns, identifies clusters,
and provides diversification scoring for portfolio construction.

Refreshed weekly via scheduler.
"""
import logging
from typing import Dict, List, Optional, Tuple
import numpy as np
import pandas as pd

logger = logging.getLogger("processing.correlation_graph")

# Cached correlation data (rebuilt weekly)
_corr_matrix: Optional[pd.DataFrame] = None
_clusters: Dict[str, int] = {}
_last_build: Optional[str] = None


def build_correlation_matrix(
    tickers: List[str], lookback: int = 90
) -> Optional[pd.DataFrame]:
    """
    Build correlation matrix from daily returns.
    Uses yfinance batch download for efficiency.
    """
    global _corr_matrix, _last_build
    from datetime import date

    try:
        import yfinance as yf
        logger.info("Building correlation matrix for %d tickers (%d-day lookback)", len(tickers), lookback)

        data = yf.download(tickers, period=f"{lookback}d", interval="1d", progress=False, group_by="ticker")
        if data.empty:
            logger.warning("Correlation: no data from yfinance")
            return None

        # Extract close prices
        closes = pd.DataFrame()
        for ticker in tickers:
            try:
                if len(tickers) > 1:
                    col = data[ticker]["Close"] if ticker in data.columns.get_level_values(0) else None
                else:
                    col = data["Close"]
                if col is not None and not col.dropna().empty:
                    closes[ticker] = col
            except Exception:
                continue

        if closes.shape[1] < 10:
            logger.warning("Correlation: only %d tickers with data", closes.shape[1])
            return None

        # Compute returns and correlation
        returns = closes.pct_change().dropna()
        corr = returns.corr()

        _corr_matrix = corr
        _last_build = date.today().isoformat()
        logger.info("Correlation matrix built: %d×%d", corr.shape[0], corr.shape[1])
        return corr

    except Exception as e:
        logger.error("Correlation matrix build failed: %s", e)
        return None


def find_clusters(threshold: float = 0.7) -> Dict[str, int]:
    """
    Identify stock clusters using simple threshold-based grouping.
    Stocks with correlation > threshold are in the same cluster.
    """
    global _clusters

    if _corr_matrix is None:
        return {}

    try:
        tickers = list(_corr_matrix.columns)
        visited = set()
        cluster_id = 0
        clusters = {}

        for ticker in tickers:
            if ticker in visited:
                continue
            # Find all tickers correlated > threshold with this one
            correlated = _corr_matrix[ticker]
            group = [t for t in tickers if t not in visited and correlated.get(t, 0) > threshold]

            if group:
                for t in group:
                    clusters[t] = cluster_id
                    visited.add(t)
                cluster_id += 1
            else:
                clusters[ticker] = cluster_id
                visited.add(ticker)
                cluster_id += 1

        _clusters = clusters
        n_clusters = len(set(clusters.values()))
        logger.info("Found %d clusters from %d tickers (threshold=%.2f)", n_clusters, len(tickers), threshold)
        return clusters

    except Exception as e:
        logger.error("Cluster detection failed: %s", e)
        return {}


def get_cluster_for_ticker(ticker: str) -> int:
    """Get cluster ID for a ticker. Returns -1 if unknown."""
    return _clusters.get(ticker, -1)


def get_diversification_score(open_tickers: List[str]) -> float:
    """
    Score how diversified the current portfolio is.
    1.0 = all positions in different clusters (well diversified)
    0.0 = all positions in same cluster (concentrated)
    """
    if not open_tickers or not _clusters:
        return 1.0

    cluster_ids = [_clusters.get(t, -1) for t in open_tickers]
    # Filter out unknowns
    known = [c for c in cluster_ids if c >= 0]
    if not known:
        return 1.0

    unique = len(set(known))
    total = len(known)
    return round(unique / total, 4) if total > 0 else 1.0


def get_avg_intra_cluster_correlation(ticker: str) -> float:
    """Get average correlation of a ticker with its cluster members."""
    if _corr_matrix is None or ticker not in _clusters:
        return 0.0

    cluster_id = _clusters[ticker]
    cluster_members = [t for t, c in _clusters.items() if c == cluster_id and t != ticker]

    if not cluster_members or ticker not in _corr_matrix.columns:
        return 0.0

    corrs = []
    for member in cluster_members:
        if member in _corr_matrix.columns:
            corrs.append(abs(_corr_matrix.loc[ticker, member]))

    return round(np.mean(corrs), 4) if corrs else 0.0


def get_correlation_features(ticker: str, open_tickers: List[str] = None) -> Dict[str, float]:
    """
    Get correlation-based features for a ticker.
    Returns 3 features: corr_cluster_id, corr_avg_intra, corr_diversification
    """
    return {
        "corr_cluster_id": float(get_cluster_for_ticker(ticker)),
        "corr_avg_intra": get_avg_intra_cluster_correlation(ticker),
        "corr_diversification": get_diversification_score(open_tickers or []),
    }


def is_cluster_exposed(ticker: str, open_tickers: List[str], max_per_cluster: int = 2) -> bool:
    """Check if opening this ticker would over-concentrate a cluster."""
    if not _clusters:
        return False

    target_cluster = _clusters.get(ticker, -1)
    if target_cluster < 0:
        return False

    count = sum(1 for t in open_tickers if _clusters.get(t, -1) == target_cluster)
    return count >= max_per_cluster


def refresh_correlation_data(tickers: List[str] = None):
    """Full refresh: rebuild matrix + clusters. Called weekly by scheduler."""
    if tickers is None:
        from config.stocks import NIFTY_100
        tickers = NIFTY_100

    build_correlation_matrix(tickers)
    find_clusters(threshold=0.7)
