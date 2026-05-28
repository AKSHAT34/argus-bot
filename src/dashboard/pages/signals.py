"""
Signals Page — Live ranked stock signals with confidence and top contributing factors.
"""
import streamlit as st
import pandas as pd


def render():
    st.title("📡 Live Signals")

    st.markdown("Ranked stocks by ML confidence score. Updated every 5 minutes during market hours.")

    # ── Recent Decisions ───────────────────────────────────────
    try:
        from src.execution.trade_logger import get_recent_decisions
        decisions = get_recent_decisions(30)

        if decisions:
            df = pd.DataFrame(decisions)
            display_cols = ["timestamp", "ticker", "action", "confidence", "reason"]
            available_cols = [c for c in display_cols if c in df.columns]
            df = df[available_cols]

            # Colour by action
            st.dataframe(df, use_container_width=True, height=350)
        else:
            st.info("No signal data yet. Start the bot to generate signals.")

    except Exception as e:
        st.info(f"Signal display will populate when the bot runs. ({e})")

    st.markdown("---")

    # ── Signal Strength Filters ────────────────────────────────
    st.subheader("Signal Configuration")

    col1, col2 = st.columns(2)
    with col1:
        min_confidence = st.slider(
            "Min Confidence Threshold",
            min_value=0.0, max_value=1.0, value=0.60, step=0.05,
        )
    with col2:
        signal_type = st.selectbox(
            "Signal Type",
            ["All", "SWING_LONG", "INTRADAY_LONG"],
        )

    st.caption(
        f"Showing signals with confidence ≥ {min_confidence:.0%}"
        + (f" and type = {signal_type}" if signal_type != "All" else "")
    )
