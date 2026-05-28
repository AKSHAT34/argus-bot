"""
Overview Page — P&L curve, win rate, Sharpe, drawdown, portfolio heat, regime badge.
"""
import streamlit as st
import plotly.graph_objects as go


def render():
    st.title("📊 Portfolio Overview")

    # ── Top Metrics Row ────────────────────────────────────────
    try:
        from src.execution.paper_broker import PaperBroker
        # Try to load broker state (will be fresh if bot isn't running)
        broker = PaperBroker()
        summary = broker.get_summary()
    except Exception:
        summary = {
            "total_value": 50000, "initial_capital": 50000,
            "total_return_pct": 0, "cash": 50000, "positions_value": 0,
            "open_positions": 0, "total_trades": 0, "wins": 0,
            "losses": 0, "win_rate": 0,
        }

    col1, col2, col3, col4 = st.columns(4)

    with col1:
        st.metric(
            "Portfolio Value",
            f"₹{summary['total_value']:,.0f}",
            f"{summary['total_return_pct']:+.1f}%",
        )

    with col2:
        st.metric("Cash Available", f"₹{summary['cash']:,.0f}")

    with col3:
        st.metric("Open Positions", summary["open_positions"])

    with col4:
        st.metric(
            "Win Rate",
            f"{summary['win_rate']:.0f}%",
            f"{summary['wins']}W / {summary['losses']}L",
        )

    st.markdown("---")

    # ── Regime Badge ───────────────────────────────────────────
    try:
        from src.decision.regime_detector import regime_detector
        regime = regime_detector.current_regime
        colours = {
            "BULL_TREND": "🟢", "BEAR_TREND": "🔴",
            "SIDEWAYS_VOLATILE": "🟡", "SIDEWAYS_CALM": "🔵",
        }
        st.info(f"{colours.get(regime, '⚪')} Market Regime: **{regime}**")
    except Exception:
        st.info("⚪ Market Regime: **NOT DETECTED** (start the bot to detect)")

    # ── P&L Chart ──────────────────────────────────────────────
    st.subheader("Equity Curve")

    try:
        from src.ml.pattern_memory import get_all_completed_trades
        trades = get_all_completed_trades()

        if trades:
            import pandas as pd
            pnl_series = []
            cumulative = summary["initial_capital"]
            for trade in trades:
                cumulative += cumulative * (trade["outcome_pct"] / 100)
                pnl_series.append({
                    "date": trade.get("exit_ts", ""),
                    "equity": cumulative,
                })

            df = pd.DataFrame(pnl_series)
            fig = go.Figure()
            fig.add_trace(go.Scatter(
                x=df["date"], y=df["equity"],
                mode="lines+markers", name="Equity",
                line=dict(color="#00C853", width=2),
            ))
            fig.update_layout(
                xaxis_title="Date", yaxis_title="Equity (₹)",
                template="plotly_dark", height=400,
            )
            st.plotly_chart(fig, use_container_width=True)
        else:
            st.info("No completed trades yet. Start the bot to see the equity curve.")
    except Exception as e:
        st.warning(f"Could not load equity data: {e}")

    # ── Trade Stats ────────────────────────────────────────────
    st.subheader("Trade Statistics")
    try:
        from src.ml.pattern_memory import get_trade_stats
        stats = get_trade_stats()
        col1, col2, col3, col4 = st.columns(4)
        with col1:
            st.metric("Total Trades", stats.get("total_trades", 0))
        with col2:
            st.metric("Completed", stats.get("completed", 0))
        with col3:
            st.metric("Avg Win", f"{stats.get('avg_win_pct', 0):.1f}%")
        with col4:
            st.metric("Avg Loss", f"{stats.get('avg_loss_pct', 0):.1f}%")
    except Exception:
        st.info("Trade statistics will appear after first trades complete.")
