"""
Positions Page — Open trades table with entry, current price, P&L, stops, targets.
"""
import streamlit as st
import pandas as pd


def render():
    st.title("💼 Open Positions")

    try:
        from src.execution.paper_broker import PaperBroker
        broker = PaperBroker()
        positions = broker.get_open_positions()
    except Exception:
        positions = []

    if not positions:
        st.info("No open positions. The bot will display positions here once trades are taken.")
        return

    # Build table
    df = pd.DataFrame(positions)
    df = df[[
        "ticker", "qty", "avg_price", "current_price",
        "pnl", "pnl_pct", "stop_price", "entry_date",
    ]]

    # Colour PnL
    def colour_pnl(val):
        colour = "#00C853" if val > 0 else "#FF1744" if val < 0 else "#FFF"
        return f"color: {colour}"

    styled = df.style.applymap(colour_pnl, subset=["pnl", "pnl_pct"])
    st.dataframe(styled, use_container_width=True, height=400)

    # Summary row
    total_pnl = sum(p["pnl"] for p in positions)
    total_value = sum(p["qty"] * p["current_price"] for p in positions)

    col1, col2, col3 = st.columns(3)
    with col1:
        st.metric("Total Positions", len(positions))
    with col2:
        st.metric("Invested Value", f"₹{total_value:,.0f}")
    with col3:
        pnl_delta = f"₹{total_pnl:+,.0f}"
        st.metric("Unrealised P&L", pnl_delta)
