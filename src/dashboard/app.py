"""
Argus — Streamlit Dashboard
Entry point: streamlit run src/dashboard/app.py
"""
import streamlit as st

st.set_page_config(
    page_title="Argus",
    page_icon="📈",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ── Sidebar ────────────────────────────────────────────────────────────
st.sidebar.title("📈 Argus Trading Bot")
st.sidebar.markdown("---")

page = st.sidebar.radio(
    "Navigation",
    ["Overview", "Positions", "Signals", "Strategy Lab"],
    index=0,
)

st.sidebar.markdown("---")
st.sidebar.caption("v1.0 — Paper Trading Mode")

# ── Router ─────────────────────────────────────────────────────────────
if page == "Overview":
    from src.dashboard.pages.overview import render
    render()
elif page == "Positions":
    from src.dashboard.pages.positions import render
    render()
elif page == "Signals":
    from src.dashboard.pages.signals import render
    render()
elif page == "Strategy Lab":
    from src.dashboard.pages.strategy_lab import render
    render()
