"""
Nifty 100 ticker list with sector mappings and index tickers.
"""

# ── Nifty 100 Tickers (NSE symbols) ───────────────────────────────────
NIFTY_100 = [
    "RELIANCE.NS", "TCS.NS", "HDFCBANK.NS", "INFY.NS", "ICICIBANK.NS",
    "HINDUNILVR.NS", "SBIN.NS", "BHARTIARTL.NS", "ITC.NS", "KOTAKBANK.NS",
    "LT.NS", "AXISBANK.NS", "ASIANPAINT.NS", "MARUTI.NS", "TITAN.NS",
    "SUNPHARMA.NS", "BAJFINANCE.NS", "HCLTECH.NS", "NTPC.NS", "POWERGRID.NS",
    "ONGC.NS", "TMPV.NS", "TATASTEEL.NS", "JSWSTEEL.NS", "ADANIENT.NS",
    "ADANIPORTS.NS", "WIPRO.NS", "ULTRACEMCO.NS", "NESTLEIND.NS", "COALINDIA.NS",
    "BAJAJFINSV.NS", "DIVISLAB.NS", "DRREDDY.NS", "TECHM.NS", "HINDALCO.NS",
    "GRASIM.NS", "CIPLA.NS", "BRITANNIA.NS", "APOLLOHOSP.NS", "EICHERMOT.NS",
    "INDUSINDBK.NS", "HEROMOTOCO.NS", "BPCL.NS", "SHREECEM.NS", "SBILIFE.NS",
    "TATACONSUM.NS", "BAJAJ-AUTO.NS", "HDFCLIFE.NS", "M&M.NS", "VEDL.NS",
    "ADANIGREEN.NS", "PIDILITIND.NS", "GODREJCP.NS", "DABUR.NS", "SIEMENS.NS",
    "HAVELLS.NS", "AMBUJACEM.NS", "ACC.NS", "INDIGO.NS", "DMART.NS",
    "ICICIPRULI.NS", "ICICIGI.NS", "IOC.NS", "GAIL.NS", "BERGEPAINT.NS",
    "DLF.NS", "BAJAJHLDNG.NS", "BOSCHLTD.NS", "COLPAL.NS", "BANDHANBNK.NS",
    "BANKBARODA.NS", "CANBK.NS", "PNB.NS", "IDFCFIRSTB.NS", "FEDERALBNK.NS",
    "AUBANK.NS", "MARICO.NS", "UNITDSPR.NS", "TATAPOWER.NS", "JINDALSTEL.NS",
    "NMDC.NS", "SAIL.NS", "HINDZINC.NS", "NAUKRI.NS", "MPHASIS.NS",
    "LTIM.NS", "PERSISTENT.NS", "COFORGE.NS", "ZOMATO.NS", "IRCTC.NS",
    "HAL.NS", "BEL.NS", "BHEL.NS", "RECLTD.NS", "PFC.NS",
    "TRENT.NS", "CHOLAFIN.NS", "POLYCAB.NS", "ABB.NS", "DIXON.NS",
]

# ── Sector Mapping ─────────────────────────────────────────────────────
SECTOR_MAP = {
    # IT
    "TCS.NS": "IT", "INFY.NS": "IT", "HCLTECH.NS": "IT", "WIPRO.NS": "IT",
    "TECHM.NS": "IT", "LTIM.NS": "IT", "PERSISTENT.NS": "IT", "COFORGE.NS": "IT",
    "MPHASIS.NS": "IT", "NAUKRI.NS": "IT",
    # Banking
    "HDFCBANK.NS": "BANKING", "ICICIBANK.NS": "BANKING", "SBIN.NS": "BANKING",
    "KOTAKBANK.NS": "BANKING", "AXISBANK.NS": "BANKING", "INDUSINDBK.NS": "BANKING",
    "BANDHANBNK.NS": "BANKING", "BANKBARODA.NS": "BANKING", "CANBK.NS": "BANKING",
    "PNB.NS": "BANKING", "IDFCFIRSTB.NS": "BANKING", "FEDERALBNK.NS": "BANKING",
    "AUBANK.NS": "BANKING",
    # NBFC / Financial Services
    "BAJFINANCE.NS": "FINANCIALS", "BAJAJFINSV.NS": "FINANCIALS",
    "SBILIFE.NS": "FINANCIALS", "HDFCLIFE.NS": "FINANCIALS",
    "ICICIPRULI.NS": "FINANCIALS", "ICICIGI.NS": "FINANCIALS",
    "CHOLAFIN.NS": "FINANCIALS", "BAJAJHLDNG.NS": "FINANCIALS",
    "PFC.NS": "FINANCIALS", "RECLTD.NS": "FINANCIALS",
    # Energy / Oil & Gas
    "RELIANCE.NS": "ENERGY", "ONGC.NS": "ENERGY", "BPCL.NS": "ENERGY",
    "IOC.NS": "ENERGY", "GAIL.NS": "ENERGY", "NTPC.NS": "ENERGY",
    "POWERGRID.NS": "ENERGY", "TATAPOWER.NS": "ENERGY", "COALINDIA.NS": "ENERGY",
    "ADANIGREEN.NS": "ENERGY",
    # Auto
    "TMPV.NS": "AUTO", "MARUTI.NS": "AUTO", "M&M.NS": "AUTO",
    "BAJAJ-AUTO.NS": "AUTO", "EICHERMOT.NS": "AUTO", "HEROMOTOCO.NS": "AUTO",
    # FMCG
    "HINDUNILVR.NS": "FMCG", "ITC.NS": "FMCG", "NESTLEIND.NS": "FMCG",
    "BRITANNIA.NS": "FMCG", "GODREJCP.NS": "FMCG", "DABUR.NS": "FMCG",
    "TATACONSUM.NS": "FMCG", "COLPAL.NS": "FMCG", "MARICO.NS": "FMCG",
    "UNITDSPR.NS": "FMCG",
    # Pharma / Healthcare
    "SUNPHARMA.NS": "PHARMA", "DIVISLAB.NS": "PHARMA", "DRREDDY.NS": "PHARMA",
    "CIPLA.NS": "PHARMA", "APOLLOHOSP.NS": "PHARMA",
    # Metals & Mining
    "TATASTEEL.NS": "METALS", "JSWSTEEL.NS": "METALS", "HINDALCO.NS": "METALS",
    "VEDL.NS": "METALS", "JINDALSTEL.NS": "METALS", "NMDC.NS": "METALS",
    "SAIL.NS": "METALS", "HINDZINC.NS": "METALS",
    # Cement & Building Materials
    "ULTRACEMCO.NS": "CEMENT", "SHREECEM.NS": "CEMENT", "AMBUJACEM.NS": "CEMENT",
    "ACC.NS": "CEMENT", "GRASIM.NS": "CEMENT",
    # Telecom
    "BHARTIARTL.NS": "TELECOM",
    # Consumer Durables / Retail
    "TITAN.NS": "CONSUMER", "ASIANPAINT.NS": "CONSUMER", "PIDILITIND.NS": "CONSUMER",
    "HAVELLS.NS": "CONSUMER", "BERGEPAINT.NS": "CONSUMER", "DMART.NS": "CONSUMER",
    "TRENT.NS": "CONSUMER", "POLYCAB.NS": "CONSUMER", "DIXON.NS": "CONSUMER",
    # Infrastructure / Capital Goods
    "LT.NS": "INFRA", "ADANIENT.NS": "INFRA", "ADANIPORTS.NS": "INFRA",
    "SIEMENS.NS": "INFRA", "BOSCHLTD.NS": "INFRA", "ABB.NS": "INFRA",
    "BHEL.NS": "INFRA",
    # Transport / Aviation
    "INDIGO.NS": "TRANSPORT", "IRCTC.NS": "TRANSPORT",
    # Defence
    "HAL.NS": "DEFENCE", "BEL.NS": "DEFENCE",
    # Internet / Platform
    "ZOMATO.NS": "PLATFORM",
}

# ── Index Tickers ──────────────────────────────────────────────────────
INDEX_TICKERS = {
    "nifty_50": "^NSEI",
    "bank_nifty": "^NSEBANK",
    "india_vix": "^INDIAVIX",
}

# ── Sector Index Tickers (for sector performance tracking) ─────────────
SECTOR_INDEX_TICKERS = {
    "IT": "^CNXIT",
    "BANKING": "^NSEBANK",
    "PHARMA": "^CNXPHARMA",
    "AUTO": "^CNXAUTO",
    "FMCG": "^CNXFMCG",
    "METALS": "^CNXMETAL",
    "ENERGY": "^CNXENERGY",
    "INFRA": "^CNXINFRA",
    "CONSUMER": "^CNXREALTY",
}

def get_sector(ticker: str) -> str:
    """Get sector for a ticker, defaulting to OTHERS."""
    return SECTOR_MAP.get(ticker, "OTHERS")

def get_tickers_by_sector(sector: str) -> list:
    """Get all tickers in a given sector."""
    return [t for t, s in SECTOR_MAP.items() if s == sector]
