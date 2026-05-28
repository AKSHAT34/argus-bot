"""
Strategy Lab — Archetype rankings, promotion/demotion, ML model stats.
"""
import streamlit as st
import pandas as pd


def render():
    st.title("🧪 Strategy Lab")

    # ── Strategy Rankings ──────────────────────────────────────
    st.subheader("Strategy Archetypes")

    try:
        from src.ml.strategy_ranker import strategy_ranker
        rankings = strategy_ranker.rankings

        archetypes = rankings.get("archetypes", [])
        if archetypes:
            df = pd.DataFrame(archetypes)
            display_cols = ["cluster_id", "trade_count", "win_rate", "mean_return", "sharpe"]
            available = [c for c in display_cols if c in df.columns]
            st.dataframe(df[available], use_container_width=True)

            promoted = rankings.get("promoted", [])
            demoted = rankings.get("demoted", [])

            col1, col2 = st.columns(2)
            with col1:
                st.success(f"🟢 Promoted: {promoted}")
            with col2:
                st.error(f"🔴 Demoted: {demoted}")
        else:
            st.info("Not enough trades for strategy clustering. Need 10+ completed trades.")

    except Exception as e:
        st.info(f"Strategy rankings will appear after trades accumulate. ({e})")

    st.markdown("---")

    # ── ML Model Stats ─────────────────────────────────────────
    st.subheader("ML Model Performance")

    col1, col2 = st.columns(2)

    with col1:
        st.markdown("**XGBoost**")
        try:
            from src.ml.models.xgboost_model import XGBoostScorer
            xgb = XGBoostScorer()
            importance = xgb.get_feature_importance()
            if importance:
                top_features = sorted(importance.items(), key=lambda x: x[1], reverse=True)[:10]
                df_imp = pd.DataFrame(top_features, columns=["Feature", "Importance"])
                st.bar_chart(df_imp.set_index("Feature"))
            else:
                st.info("Model not trained yet")
        except Exception:
            st.info("XGBoost model not available")

    with col2:
        st.markdown("**Ensemble Weights**")
        try:
            from src.ml.models.ensemble import ensemble_scorer
            weights = ensemble_scorer.weights
            df_w = pd.DataFrame(
                list(weights.items()),
                columns=["Component", "Weight"]
            )
            st.bar_chart(df_w.set_index("Component"))
        except Exception:
            st.info("Ensemble not initialised")

    st.markdown("---")

    # ── Backtest Button ────────────────────────────────────────
    st.subheader("Backtesting")
    if st.button("Run Quick Backtest (Top 10 Stocks, 3 Months)"):
        with st.spinner("Running backtest..."):
            try:
                from src.ml.backtester import Backtester
                from config.stocks import NIFTY_100
                bt = Backtester()
                results = bt.run_backtest(tickers=NIFTY_100[:10], period="3mo")

                col1, col2, col3, col4 = st.columns(4)
                with col1:
                    st.metric("Return", f"{results['total_return_pct']}%")
                with col2:
                    st.metric("Win Rate", f"{results['win_rate']}%")
                with col3:
                    st.metric("Sharpe", f"{results['sharpe_ratio']}")
                with col4:
                    st.metric("Max DD", f"{results['max_drawdown_pct']}%")

                if results.get("trades"):
                    st.dataframe(pd.DataFrame(results["trades"]), use_container_width=True)
            except Exception as e:
                st.error(f"Backtest failed: {e}")
