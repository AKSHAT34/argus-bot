"""
Fundamental Parser — Normalises financial ratios into feature vectors.
Z-score normalisation within sector groups.
Output: 12 features per stock (growth, quality, value, momentum composites).
"""
import logging
import sqlite3
from typing import Dict, List, Optional

import numpy as np
import pandas as pd

from config.settings import DB_PATH
from config.stocks import NIFTY_100, SECTOR_MAP, get_sector

logger = logging.getLogger("processing.fundamental_parser")


def load_fundamentals() -> pd.DataFrame:
    """Load latest fundamentals from SQLite."""
    conn = sqlite3.connect(DB_PATH)
    try:
        df = pd.read_sql_query(
            """SELECT * FROM fundamentals
               WHERE report_date = (SELECT MAX(report_date) FROM fundamentals)""",
            conn,
        )
    finally:
        conn.close()

    if df.empty:
        logger.warning("No fundamental data in DB")
    return df


def _zscore_within_sector(df: pd.DataFrame, column: str) -> pd.Series:
    """Compute z-scores of a column within each sector group."""
    df = df.copy()
    df["sector"] = df["ticker"].map(lambda t: get_sector(t))

    def sector_zscore(group):
        vals = group[column].astype(float)
        mean = vals.mean()
        std = vals.std()
        if std == 0 or pd.isna(std):
            return pd.Series(0.0, index=group.index)
        return (vals - mean) / std

    return df.groupby("sector").apply(sector_zscore).reset_index(level=0, drop=True)


def _fill_missing_with_sector_averages(df: pd.DataFrame) -> pd.DataFrame:
    """
    For tickers whose numeric fundamental columns are all zero/NULL,
    fill them with the sector average from tickers that DO have data.
    This way, even if yfinance fails for 96 of 100 stocks, the 4 that
    succeed provide sector averages for the rest.
    """
    numeric_cols = [
        "pe", "pb", "roe", "roce", "debt_eq",
        "rev_growth_qoq", "rev_growth_yoy", "pat_margin",
        "ebitda_margin", "ev_ebitda", "current_ratio",
        "fii_holding", "earnings_surprise",
    ]
    present_cols = [c for c in numeric_cols if c in df.columns]
    if not present_cols:
        return df

    df = df.copy()
    df["sector"] = df["ticker"].map(lambda t: get_sector(t))

    # Identify rows where ALL numeric cols are zero or NaN
    def _is_empty_row(row):
        for c in present_cols:
            val = row.get(c, 0)
            try:
                if float(val) != 0.0:
                    return False
            except (TypeError, ValueError):
                continue
        return True

    empty_mask = df.apply(_is_empty_row, axis=1)
    if not empty_mask.any():
        df.drop(columns=["sector"], inplace=True)
        return df

    # Compute sector averages from tickers that have data
    good_df = df[~empty_mask]
    if good_df.empty:
        # No tickers have data — nothing to fill from
        df.drop(columns=["sector"], inplace=True)
        return df

    sector_avgs = good_df.groupby("sector")[present_cols].mean()

    # Also compute a global average as fallback for sectors with no data
    global_avg = good_df[present_cols].mean()

    for idx in df.index[empty_mask]:
        sector = df.at[idx, "sector"]
        if sector in sector_avgs.index:
            for c in present_cols:
                df.at[idx, c] = sector_avgs.at[sector, c]
        else:
            for c in present_cols:
                df.at[idx, c] = global_avg[c]

    filled_count = empty_mask.sum()
    logger.info(
        "Filled %d tickers with sector-average fundamentals (%d had real data)",
        filled_count, len(good_df),
    )
    df.drop(columns=["sector"], inplace=True)
    return df


def compute_fundamental_features(df: pd.DataFrame = None) -> Dict[str, Dict[str, float]]:
    """
    Normalise fundamentals and compute composite scores per stock.

    Returns:
        Dict of ticker → {12 normalised fundamental features}
    """
    if df is None:
        df = load_fundamentals()

    if df.empty:
        return {}

    # Fill tickers with all-zero data using sector averages
    df = _fill_missing_with_sector_averages(df)

    # Fill NaN with 0 for computation
    numeric_cols = ["pe", "pb", "roe", "roce", "debt_eq",
                    "rev_growth_qoq", "rev_growth_yoy", "pat_margin",
                    "ebitda_margin", "ev_ebitda", "current_ratio",
                    "fii_holding", "earnings_surprise"]

    for col in numeric_cols:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce").fillna(0)

    # Compute z-scores within sector for key ratios
    z_scores = {}
    for col in ["pe", "pb", "roe", "roce", "debt_eq",
                "rev_growth_yoy", "pat_margin", "ebitda_margin",
                "ev_ebitda", "current_ratio"]:
        if col in df.columns:
            z_scores[f"z_{col}"] = _zscore_within_sector(df, col)

    results = {}

    for idx, row in df.iterrows():
        ticker = row["ticker"]

        # Growth Score: revenue growth + PAT trend
        growth_score = 0.0
        if "z_rev_growth_yoy" in z_scores:
            growth_score += z_scores["z_rev_growth_yoy"].get(idx, 0) * 0.5
        if "z_pat_margin" in z_scores:
            growth_score += z_scores["z_pat_margin"].get(idx, 0) * 0.5

        # Quality Score: ROE, ROCE, low debt
        quality_score = 0.0
        if "z_roe" in z_scores:
            quality_score += z_scores["z_roe"].get(idx, 0) * 0.35
        if "z_roce" in z_scores:
            quality_score += z_scores["z_roce"].get(idx, 0) * 0.35
        if "z_debt_eq" in z_scores:
            quality_score -= z_scores["z_debt_eq"].get(idx, 0) * 0.30  # Lower debt = better

        # Value Score: P/E, P/B vs sector median (lower = cheaper)
        value_score = 0.0
        if "z_pe" in z_scores:
            value_score -= z_scores["z_pe"].get(idx, 0) * 0.4  # Lower PE = better value
        if "z_pb" in z_scores:
            value_score -= z_scores["z_pb"].get(idx, 0) * 0.3
        if "z_ev_ebitda" in z_scores:
            value_score -= z_scores["z_ev_ebitda"].get(idx, 0) * 0.3

        # Momentum Score: earnings surprise + estimate direction
        momentum_score = 0.0
        es = row.get("earnings_surprise", 0) or 0
        momentum_score += np.clip(es / 10, -1, 1)  # Normalise to -1..1

        results[ticker] = {
            # Raw z-scores (8 features)
            "f_pe_zscore": round(z_scores.get("z_pe", pd.Series(dtype=float)).get(idx, 0), 4),
            "f_pb_zscore": round(z_scores.get("z_pb", pd.Series(dtype=float)).get(idx, 0), 4),
            "f_roe_zscore": round(z_scores.get("z_roe", pd.Series(dtype=float)).get(idx, 0), 4),
            "f_roce_zscore": round(z_scores.get("z_roce", pd.Series(dtype=float)).get(idx, 0), 4),
            "f_debt_zscore": round(z_scores.get("z_debt_eq", pd.Series(dtype=float)).get(idx, 0), 4),
            "f_rev_growth_zscore": round(z_scores.get("z_rev_growth_yoy", pd.Series(dtype=float)).get(idx, 0), 4),
            "f_margin_zscore": round(z_scores.get("z_pat_margin", pd.Series(dtype=float)).get(idx, 0), 4),
            "f_fii_holding": round(float(row.get("fii_holding", 0) or 0) / 100, 4),
            # Composite scores (4 features)
            "f_growth_score": round(float(np.clip(growth_score, -3, 3)), 4),
            "f_quality_score": round(float(np.clip(quality_score, -3, 3)), 4),
            "f_value_score": round(float(np.clip(value_score, -3, 3)), 4),
            "f_momentum_score": round(float(np.clip(momentum_score, -1, 1)), 4),
        }

    logger.info("Computed fundamental features for %d stocks", len(results))
    return results
