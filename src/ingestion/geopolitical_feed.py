"""
Geopolitical Intelligence Feed — Scrapes global macro/geopolitical news
that impacts Indian markets. Covers: wars, sanctions, oil, trade deals,
central bank decisions, elections, and diplomatic events.

Sources: Reuters, Al Jazeera, BBC World, AP News, CNBC World, Bloomberg (RSS)
Storage: data/geopolitical/ (JSON files, rolling 30-day window)
Output: Structured events with market impact scores for ML consumption.
"""
import hashlib
import json
import logging
import re
import time
from datetime import datetime, timedelta
from pathlib import Path
from typing import Dict, List, Optional

logger = logging.getLogger("ingestion.geopolitical")

DATA_DIR = Path("data/geopolitical")
DATA_DIR.mkdir(parents=True, exist_ok=True)

EVENTS_FILE = DATA_DIR / "events.json"
IMPACT_FILE = DATA_DIR / "impact_scores.json"

# Deduplication
_seen: Dict[str, float] = {}

# ── Geopolitical RSS Sources ──────────────────────────────────────────
GEO_RSS_FEEDS = [
    # Global wire services
    ("Reuters World", "https://feeds.reuters.com/Reuters/worldNews"),
    ("Reuters Business", "https://feeds.reuters.com/reuters/businessNews"),
    ("AP News World", "https://rsshub.app/apnews/topics/world-news"),
    # BBC
    ("BBC World", "https://feeds.bbci.co.uk/news/world/rss.xml"),
    ("BBC Business", "https://feeds.bbci.co.uk/news/business/rss.xml"),
    ("BBC Asia", "https://feeds.bbci.co.uk/news/world/asia/rss.xml"),
    # Al Jazeera
    ("Al Jazeera", "https://www.aljazeera.com/xml/rss/all.xml"),
    # CNBC
    ("CNBC World", "https://search.cnbc.com/rs/search/combinedcms/view.xml?partnerId=wrss01&id=100727362"),
    ("CNBC Economy", "https://search.cnbc.com/rs/search/combinedcms/view.xml?partnerId=wrss01&id=20910258"),
    # Oil & Energy
    ("OilPrice.com", "https://oilprice.com/rss/main"),
    # India specific geopolitics
    ("The Hindu World", "https://www.thehindu.com/news/international/feeder/default.rss"),
    ("NDTV World", "https://feeds.feedburner.com/ndtvnews-world-news"),
    # Google News geopolitical
    ("GN:India geopolitics", "https://news.google.com/rss/search?q=India+geopolitics&hl=en-IN&gl=IN&ceid=IN:en"),
    ("GN:Oil crude price", "https://news.google.com/rss/search?q=crude+oil+price+India&hl=en-IN&gl=IN&ceid=IN:en"),
    ("GN:US Fed rate", "https://news.google.com/rss/search?q=US+Federal+Reserve+rate+decision&hl=en&gl=US&ceid=US:en"),
    ("GN:China trade war", "https://news.google.com/rss/search?q=China+trade+war+tariff&hl=en&gl=US&ceid=US:en"),
    ("GN:Middle East conflict", "https://news.google.com/rss/search?q=Middle+East+conflict+ceasefire&hl=en&gl=US&ceid=US:en"),
    ("GN:OPEC oil", "https://news.google.com/rss/search?q=OPEC+oil+production+cut&hl=en&gl=US&ceid=US:en"),
    ("GN:India Pakistan", "https://news.google.com/rss/search?q=India+Pakistan+border+tension&hl=en-IN&gl=IN&ceid=IN:en"),
    ("GN:Sanctions", "https://news.google.com/rss/search?q=sanctions+Russia+Iran+India&hl=en&gl=US&ceid=US:en"),
]


# ── Keywords & Impact Mapping ─────────────────────────────────────────
# Each keyword group maps to affected sectors and expected direction

GEOPOLITICAL_KEYWORDS = {
    # War / Conflict
    "war": {"sectors": ["DEFENCE", "ENERGY", "METALS"], "direction": "mixed", "severity": 5},
    "ceasefire": {"sectors": ["ENERGY", "DEFENCE", "BANKING"], "direction": "bullish", "severity": 4},
    "conflict": {"sectors": ["DEFENCE", "ENERGY"], "direction": "bearish", "severity": 3},
    "missile": {"sectors": ["DEFENCE"], "direction": "bullish_defence", "severity": 4},
    "attack": {"sectors": ["DEFENCE", "ENERGY"], "direction": "bearish", "severity": 4},
    "peace": {"sectors": ["ENERGY", "BANKING", "AUTO"], "direction": "bullish", "severity": 3},
    "invasion": {"sectors": ["ENERGY", "METALS", "DEFENCE"], "direction": "bearish", "severity": 5},
    "troops": {"sectors": ["DEFENCE"], "direction": "mixed", "severity": 3},
    "nuclear": {"sectors": ["ENERGY", "DEFENCE"], "direction": "bearish", "severity": 5},
    "border tension": {"sectors": ["DEFENCE", "BANKING"], "direction": "bearish", "severity": 4},
    # Oil & Energy
    "crude oil": {"sectors": ["ENERGY", "AUTO", "FMCG"], "direction": "mixed", "severity": 4},
    "oil price": {"sectors": ["ENERGY", "AUTO"], "direction": "mixed", "severity": 4},
    "opec": {"sectors": ["ENERGY"], "direction": "mixed", "severity": 3},
    "oil production cut": {"sectors": ["ENERGY"], "direction": "bullish_oil", "severity": 4},
    "oil surplus": {"sectors": ["ENERGY", "AUTO"], "direction": "bearish_oil", "severity": 3},
    "natural gas": {"sectors": ["ENERGY"], "direction": "mixed", "severity": 2},
    "pipeline": {"sectors": ["ENERGY"], "direction": "mixed", "severity": 2},
    # Trade & Sanctions
    "sanction": {"sectors": ["IT", "PHARMA", "ENERGY"], "direction": "mixed", "severity": 4},
    "tariff": {"sectors": ["IT", "METALS", "AUTO"], "direction": "bearish", "severity": 4},
    "trade war": {"sectors": ["IT", "METALS", "AUTO"], "direction": "bearish", "severity": 5},
    "trade deal": {"sectors": ["IT", "AUTO", "PHARMA"], "direction": "bullish", "severity": 4},
    "export ban": {"sectors": ["PHARMA", "IT", "METALS"], "direction": "mixed", "severity": 3},
    "import duty": {"sectors": ["AUTO", "METALS", "FMCG"], "direction": "mixed", "severity": 3},
    # Central Banks & Monetary
    "fed rate": {"sectors": ["BANKING", "IT", "FINANCIALS"], "direction": "mixed", "severity": 5},
    "rate hike": {"sectors": ["BANKING", "IT"], "direction": "bearish", "severity": 4},
    "rate cut": {"sectors": ["BANKING", "FINANCIALS", "AUTO"], "direction": "bullish", "severity": 4},
    "rbi": {"sectors": ["BANKING", "FINANCIALS"], "direction": "mixed", "severity": 4},
    "inflation": {"sectors": ["BANKING", "FMCG", "FINANCIALS"], "direction": "mixed", "severity": 3},
    "quantitative easing": {"sectors": ["BANKING", "IT"], "direction": "bullish", "severity": 4},
    "taper": {"sectors": ["BANKING", "IT"], "direction": "bearish", "severity": 3},
    # Elections & Politics
    "election": {"sectors": ["BANKING", "INFRA"], "direction": "mixed", "severity": 3},
    "government": {"sectors": ["INFRA", "BANKING"], "direction": "mixed", "severity": 2},
    "policy": {"sectors": ["BANKING", "INFRA", "PHARMA"], "direction": "mixed", "severity": 2},
    "budget": {"sectors": ["BANKING", "INFRA", "FMCG"], "direction": "mixed", "severity": 4},
    # Country-specific
    "china": {"sectors": ["IT", "METALS", "PHARMA"], "direction": "mixed", "severity": 3},
    "russia": {"sectors": ["ENERGY", "DEFENCE", "METALS"], "direction": "mixed", "severity": 3},
    "iran": {"sectors": ["ENERGY", "DEFENCE"], "direction": "mixed", "severity": 4},
    "pakistan": {"sectors": ["DEFENCE", "BANKING"], "direction": "bearish", "severity": 4},
    "us india": {"sectors": ["IT", "PHARMA", "DEFENCE"], "direction": "bullish", "severity": 3},
    # Pandemic / Health
    "pandemic": {"sectors": ["PHARMA", "IT", "FMCG"], "direction": "mixed", "severity": 5},
    "covid": {"sectors": ["PHARMA", "IT"], "direction": "mixed", "severity": 3},
    "lockdown": {"sectors": ["IT", "FMCG", "PHARMA"], "direction": "mixed", "severity": 4},
    # Currency
    "dollar": {"sectors": ["IT", "PHARMA"], "direction": "mixed", "severity": 3},
    "rupee": {"sectors": ["IT", "ENERGY", "PHARMA"], "direction": "mixed", "severity": 3},
    "forex": {"sectors": ["BANKING", "IT"], "direction": "mixed", "severity": 2},
}

# Sector to ticker mapping for impact propagation
SECTOR_TICKERS = {
    "ENERGY": ["RELIANCE.NS", "ONGC.NS", "BPCL.NS", "IOC.NS", "GAIL.NS", "NTPC.NS",
               "POWERGRID.NS", "TATAPOWER.NS", "COALINDIA.NS"],
    "DEFENCE": ["HAL.NS", "BEL.NS", "BHEL.NS"],
    "BANKING": ["HDFCBANK.NS", "ICICIBANK.NS", "SBIN.NS", "KOTAKBANK.NS", "AXISBANK.NS",
                "INDUSINDBK.NS", "BANKBARODA.NS", "PNB.NS"],
    "IT": ["TCS.NS", "INFY.NS", "HCLTECH.NS", "WIPRO.NS", "TECHM.NS", "LTIM.NS"],
    "PHARMA": ["SUNPHARMA.NS", "DRREDDY.NS", "CIPLA.NS", "DIVISLAB.NS", "APOLLOHOSP.NS"],
    "METALS": ["TATASTEEL.NS", "JSWSTEEL.NS", "HINDALCO.NS", "VEDL.NS", "NMDC.NS", "SAIL.NS"],
    "AUTO": ["TATAMOTORS.NS", "MARUTI.NS", "M&M.NS", "BAJAJ-AUTO.NS", "EICHERMOT.NS"],
    "FMCG": ["HINDUNILVR.NS", "ITC.NS", "NESTLEIND.NS", "BRITANNIA.NS", "DABUR.NS"],
    "FINANCIALS": ["BAJFINANCE.NS", "BAJAJFINSV.NS", "SBILIFE.NS", "HDFCLIFE.NS", "CHOLAFIN.NS"],
    "INFRA": ["LT.NS", "ADANIENT.NS", "ADANIPORTS.NS", "DLF.NS", "ULTRACEMCO.NS"],
}



# ── Core Functions ────────────────────────────────────────────────────

def _hash(title: str, source: str) -> str:
    return hashlib.md5(f"{title.strip().lower()}|{source}".encode()).hexdigest()


def _is_dup(h: str) -> bool:
    now = time.time()
    cutoff = now - 86400  # 24h
    for k in [k for k, v in _seen.items() if v < cutoff]:
        del _seen[k]
    if h in _seen:
        return True
    _seen[h] = now
    return False


def _classify_event(title: str, summary: str = "") -> Dict:
    """
    Classify a news article by geopolitical keywords.
    Returns impact assessment with affected sectors and severity.
    """
    text = (title + " " + summary).lower()
    matches = []

    for keyword, impact in GEOPOLITICAL_KEYWORDS.items():
        if keyword in text:
            matches.append({
                "keyword": keyword,
                "sectors": impact["sectors"],
                "direction": impact["direction"],
                "severity": impact["severity"],
            })

    if not matches:
        return None

    # Aggregate: highest severity wins, merge sectors
    matches.sort(key=lambda x: x["severity"], reverse=True)
    top = matches[0]
    all_sectors = list(set(s for m in matches for s in m["sectors"]))
    all_keywords = [m["keyword"] for m in matches]

    # Determine overall direction
    bullish_count = sum(1 for m in matches if "bullish" in m["direction"])
    bearish_count = sum(1 for m in matches if "bearish" in m["direction"])
    if bullish_count > bearish_count:
        direction = "BULLISH"
    elif bearish_count > bullish_count:
        direction = "BEARISH"
    else:
        direction = "MIXED"

    return {
        "keywords_matched": all_keywords,
        "affected_sectors": all_sectors,
        "direction": direction,
        "severity": top["severity"],  # 1-5 scale
        "affected_tickers": _get_affected_tickers(all_sectors),
    }


def _get_affected_tickers(sectors: List[str]) -> List[str]:
    """Get all tickers affected by the given sectors."""
    tickers = []
    for sector in sectors:
        tickers.extend(SECTOR_TICKERS.get(sector, []))
    return list(set(tickers))


def fetch_geopolitical_news(max_per_source: int = 8) -> List[Dict]:
    """
    Fetch geopolitical news from all RSS sources.
    Only returns articles that match geopolitical keywords.
    """
    try:
        import feedparser
    except ImportError:
        logger.warning("feedparser not installed — skipping geopolitical feed")
        return []

    events = []

    for source_name, feed_url in GEO_RSS_FEEDS:
        try:
            feed = feedparser.parse(feed_url)
            for entry in feed.entries[:max_per_source]:
                title = entry.get("title", "").strip()
                if not title:
                    continue

                h = _hash(title, source_name)
                if _is_dup(h):
                    continue

                summary = entry.get("summary", "")[:500] if entry.get("summary") else ""

                # Classify — only keep geopolitically relevant articles
                classification = _classify_event(title, summary)
                if classification is None:
                    continue

                event = {
                    "source": source_name,
                    "title": title,
                    "summary": summary,
                    "published": entry.get("published", ""),
                    "url": entry.get("link", ""),
                    "fetched_at": datetime.now().isoformat(),
                    "classification": classification,
                }
                events.append(event)

        except Exception as e:
            logger.debug("Geo feed failed for %s: %s", source_name, e)

    logger.info("Geopolitical events found: %d", len(events))
    return events


def compute_sector_impact(events: List[Dict]) -> Dict[str, float]:
    """
    Compute net sector impact scores from geopolitical events.
    Returns: {sector: impact_score} where score is -1.0 to +1.0
    """
    sector_scores = {}

    for event in events:
        cls = event.get("classification", {})
        severity = cls.get("severity", 1)
        direction = cls.get("direction", "MIXED")

        # Convert direction to numeric
        if direction == "BULLISH":
            dir_score = 1.0
        elif direction == "BEARISH":
            dir_score = -1.0
        else:
            dir_score = 0.0

        # Weight by severity (1-5 scale, normalized to 0.2-1.0)
        weight = severity / 5.0

        for sector in cls.get("affected_sectors", []):
            if sector not in sector_scores:
                sector_scores[sector] = {"total": 0.0, "count": 0}
            sector_scores[sector]["total"] += dir_score * weight
            sector_scores[sector]["count"] += 1

    # Normalize to -1.0 to +1.0
    result = {}
    for sector, data in sector_scores.items():
        if data["count"] > 0:
            raw = data["total"] / data["count"]
            result[sector] = round(max(-1.0, min(1.0, raw)), 4)

    return result


def compute_ticker_impact(events: List[Dict]) -> Dict[str, float]:
    """
    Compute per-ticker impact scores from geopolitical events.
    Returns: {ticker: impact_score} where score is -1.0 to +1.0
    """
    ticker_scores = {}

    for event in events:
        cls = event.get("classification", {})
        severity = cls.get("severity", 1)
        direction = cls.get("direction", "MIXED")

        if direction == "BULLISH":
            dir_score = 1.0
        elif direction == "BEARISH":
            dir_score = -1.0
        else:
            dir_score = 0.0

        weight = severity / 5.0

        for ticker in cls.get("affected_tickers", []):
            if ticker not in ticker_scores:
                ticker_scores[ticker] = {"total": 0.0, "count": 0}
            ticker_scores[ticker]["total"] += dir_score * weight
            ticker_scores[ticker]["count"] += 1

    result = {}
    for ticker, data in ticker_scores.items():
        if data["count"] > 0:
            raw = data["total"] / data["count"]
            result[ticker] = round(max(-1.0, min(1.0, raw)), 4)

    return result



# ── Storage & History ─────────────────────────────────────────────────

def _load_events() -> List[Dict]:
    """Load stored events."""
    if EVENTS_FILE.exists():
        try:
            with open(EVENTS_FILE) as f:
                return json.load(f)
        except Exception:
            pass
    return []


def _save_events(events: List[Dict]):
    """Save events, keeping last 30 days."""
    cutoff = (datetime.now() - timedelta(days=30)).isoformat()
    recent = [e for e in events if e.get("fetched_at", "") > cutoff]
    # Keep max 500 events
    recent = recent[-500:]
    with open(EVENTS_FILE, "w") as f:
        json.dump(recent, f, indent=2)


def _save_impact(sector_impact: Dict, ticker_impact: Dict):
    """Save latest impact scores."""
    data = {
        "timestamp": datetime.now().isoformat(),
        "sector_impact": sector_impact,
        "ticker_impact": ticker_impact,
    }
    with open(IMPACT_FILE, "w") as f:
        json.dump(data, f, indent=2)


def get_latest_impact() -> Dict:
    """Get the latest geopolitical impact scores."""
    if IMPACT_FILE.exists():
        try:
            with open(IMPACT_FILE) as f:
                return json.load(f)
        except Exception:
            pass
    return {"sector_impact": {}, "ticker_impact": {}, "timestamp": None}


def get_recent_events(limit: int = 20) -> List[Dict]:
    """Get recent geopolitical events for the decision log."""
    events = _load_events()
    return events[-limit:]


# ── Main Entry Point ──────────────────────────────────────────────────

def run_geopolitical_feed() -> Dict:
    """
    Full geopolitical intelligence cycle:
    1. Fetch news from 20 global sources
    2. Classify by keywords and impact
    3. Compute sector and ticker impact scores
    4. Store events and scores
    5. Return summary for integration with trading decisions
    """
    logger.info("=== GEOPOLITICAL FEED START ===")

    # Fetch
    new_events = fetch_geopolitical_news()
    logger.info("Fetched %d geopolitical events", len(new_events))

    # Merge with history
    stored = _load_events()
    stored.extend(new_events)
    _save_events(stored)

    # Use last 48 hours for impact calculation
    cutoff = (datetime.now() - timedelta(hours=48)).isoformat()
    recent = [e for e in stored if e.get("fetched_at", "") > cutoff]

    # Compute impact
    sector_impact = compute_sector_impact(recent)
    ticker_impact = compute_ticker_impact(recent)
    _save_impact(sector_impact, ticker_impact)

    # Log summary
    if sector_impact:
        logger.info("Sector impact: %s", 
                     ", ".join(f"{s}:{v:+.2f}" for s, v in 
                               sorted(sector_impact.items(), key=lambda x: abs(x[1]), reverse=True)[:5]))
    if new_events:
        top = max(new_events, key=lambda e: e.get("classification", {}).get("severity", 0))
        logger.info("Top event: [%s] %s (severity %d)",
                     top["source"], top["title"][:60],
                     top.get("classification", {}).get("severity", 0))

    logger.info("=== GEOPOLITICAL FEED COMPLETE ===")

    return {
        "events_fetched": len(new_events),
        "events_total": len(stored),
        "sector_impact": sector_impact,
        "ticker_impact": ticker_impact,
        "top_events": [{"title": e["title"], "source": e["source"],
                        "severity": e.get("classification", {}).get("severity", 0),
                        "direction": e.get("classification", {}).get("direction", ""),
                        "sectors": e.get("classification", {}).get("affected_sectors", [])}
                       for e in sorted(new_events, 
                                       key=lambda x: x.get("classification", {}).get("severity", 0),
                                       reverse=True)[:5]],
    }
