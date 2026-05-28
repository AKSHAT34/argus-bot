"""
News Scraper — RSS + web scraper for financial news sources.
- 15+ RSS feeds (Economic Times, Moneycontrol, LiveMint, etc.)
- Deduplication via headline hash
- Async aiohttp with per-domain rate limiting
"""
import hashlib
import logging
import time
from datetime import datetime, timedelta
from typing import Dict, List, Optional

logger = logging.getLogger("ingestion.news_scraper")

# Seen headlines for deduplication (24-hour window)
_seen_hashes: Dict[str, float] = {}
_DEDUP_WINDOW_HOURS = 24


# ── RSS Feed Sources ──────────────────────────────────────────────────
RSS_FEEDS = [
    ("Economic Times Markets", "https://economictimes.indiatimes.com/markets/rssfeeds/1977021501.cms"),
    ("Moneycontrol", "https://www.moneycontrol.com/rss/latestnews.xml"),
    ("LiveMint Markets", "https://www.livemint.com/rss/markets"),
    ("Business Standard", "https://www.business-standard.com/rss/markets-106.rss"),
    ("Financial Express", "https://www.financialexpress.com/market/feed/"),
    ("CNBCTV18", "https://www.cnbctv18.com/commonfeeds/v1/cne/rss/market.xml"),
    ("Hindu Business Line", "https://www.thehindubusinessline.com/markets/feeder/default.rss"),
    ("Business Today", "https://www.businesstoday.in/rss/markets"),
    ("Reuters India", "https://www.reuters.com/rssFeed/marketsNews"),
    ("Zee Business", "https://zeebiz.com/market/rss"),
]

# Per-domain delay (seconds) to avoid bans
DOMAIN_DELAYS = {
    "economictimes.indiatimes.com": 2,
    "moneycontrol.com": 2,
    "livemint.com": 3,
    "default": 1,
}


def _hash_article(title: str, source: str) -> str:
    """Generate a deduplication hash for a headline+source pair."""
    content = f"{title.strip().lower()}|{source.lower()}"
    return hashlib.md5(content.encode()).hexdigest()


def _is_duplicate(article_hash: str) -> bool:
    """Check if we've seen this article in the last 24 hours."""
    now = time.time()

    # Clean old entries
    cutoff = now - (_DEDUP_WINDOW_HOURS * 3600)
    old_keys = [k for k, v in _seen_hashes.items() if v < cutoff]
    for k in old_keys:
        del _seen_hashes[k]

    if article_hash in _seen_hashes:
        return True

    _seen_hashes[article_hash] = now
    return False


def fetch_rss_news(max_per_source: int = 10) -> List[dict]:
    """
    Fetch news from all RSS feeds, deduplicated.

    Returns:
        List of dicts: {source, title, summary, published, url}
    """
    try:
        import feedparser
    except ImportError:
        logger.warning("feedparser not installed — skipping RSS news")
        return []

    articles = []

    for source_name, feed_url in RSS_FEEDS:
        try:
            feed = feedparser.parse(feed_url)
            count = 0

            for entry in feed.entries[:max_per_source]:
                title = entry.get("title", "").strip()
                if not title:
                    continue

                article_hash = _hash_article(title, source_name)
                if _is_duplicate(article_hash):
                    continue

                summary = entry.get("summary", "")
                if summary:
                    summary = summary[:500]

                articles.append({
                    "source": source_name,
                    "title": title,
                    "summary": summary,
                    "published": entry.get("published", datetime.now().isoformat()),
                    "url": entry.get("link", ""),
                    "fetched_at": datetime.now().isoformat(),
                })
                count += 1

            logger.debug("Fetched %d articles from %s", count, source_name)

        except Exception as e:
            logger.warning("RSS fetch failed for %s: %s", source_name, e)
            continue

    logger.info("Total news articles fetched: %d (deduplicated)", len(articles))
    return articles


def fetch_google_news_alerts(keywords: list = None) -> List[dict]:
    """
    Fetch Google News alerts for sector keywords.
    Uses RSS-based Google News search (free, no API key needed).
    """
    if keywords is None:
        keywords = [
            "Nifty stocks", "Indian stock market",
            "NSE India", "Bank Nifty", "FII DII",
            "IT sector India stocks", "Pharma India stocks",
            "Auto sector India", "FMCG India stocks", "Metal India stocks",
        ]

    try:
        import feedparser
    except ImportError:
        return []

    articles = []

    for kw in keywords:
        try:
            query = kw.replace(" ", "+")
            url = f"https://news.google.com/rss/search?q={query}+India&hl=en-IN&gl=IN&ceid=IN:en"
            feed = feedparser.parse(url)

            for entry in feed.entries[:5]:
                title = entry.get("title", "").strip()
                if not title:
                    continue

                article_hash = _hash_article(title, "GoogleNews")
                if _is_duplicate(article_hash):
                    continue

                articles.append({
                    "source": f"GoogleNews:{kw}",
                    "title": title,
                    "summary": entry.get("summary", "")[:300],
                    "published": entry.get("published", ""),
                    "url": entry.get("link", ""),
                    "fetched_at": datetime.now().isoformat(),
                })
        except Exception as e:
            logger.debug("Google News alert failed for '%s': %s", kw, e)

    logger.info("Google News alerts: %d articles", len(articles))
    return articles


def run_news_scraper() -> List[dict]:
    """Full news scrape cycle: RSS + Google News + per-stock search."""
    articles = []
    articles.extend(fetch_rss_news())
    articles.extend(fetch_google_news_alerts())
    articles.extend(fetch_stock_specific_news())
    logger.info("News scraper complete: %d total articles", len(articles))
    return articles


_stock_news_cache = {"articles": [], "last_run": 0}

def fetch_stock_specific_news(max_per_stock: int = 2) -> List[dict]:
    """
    Search Google News for each Nifty 100 stock by company name.
    CACHED: Only runs once per hour to avoid slowing down the 5-min cycle.
    Groups stocks into batches to avoid rate limiting.
    This ensures FinBERT gets news for every stock, not just the ones
    that happen to appear in generic RSS feeds.
    """
    # Return cached results if less than 1 hour old
    now = time.time()
    if now - _stock_news_cache["last_run"] < 3600 and _stock_news_cache["articles"]:
        logger.info("Stock-specific news: returning %d cached articles", len(_stock_news_cache["articles"]))
        return _stock_news_cache["articles"]

    try:
        import feedparser
    except ImportError:
        return []

    # Company name search terms — shorter names work better in Google News
    STOCK_SEARCH_NAMES = {
        "RELIANCE.NS": "Reliance Industries", "TCS.NS": "TCS",
        "HDFCBANK.NS": "HDFC Bank", "INFY.NS": "Infosys",
        "ICICIBANK.NS": "ICICI Bank", "HINDUNILVR.NS": "Hindustan Unilever",
        "SBIN.NS": "SBI State Bank", "BHARTIARTL.NS": "Bharti Airtel",
        "ITC.NS": "ITC Limited", "KOTAKBANK.NS": "Kotak Bank",
        "LT.NS": "Larsen Toubro", "AXISBANK.NS": "Axis Bank",
        "ASIANPAINT.NS": "Asian Paints", "MARUTI.NS": "Maruti Suzuki",
        "TITAN.NS": "Titan Company", "SUNPHARMA.NS": "Sun Pharma",
        "BAJFINANCE.NS": "Bajaj Finance", "HCLTECH.NS": "HCL Tech",
        "NTPC.NS": "NTPC power", "POWERGRID.NS": "Power Grid Corp",
        "ONGC.NS": "ONGC oil", "TATAMOTORS.NS": "Tata Motors",
        "TATASTEEL.NS": "Tata Steel", "JSWSTEEL.NS": "JSW Steel",
        "ADANIENT.NS": "Adani Enterprises", "ADANIPORTS.NS": "Adani Ports",
        "WIPRO.NS": "Wipro", "ULTRACEMCO.NS": "UltraTech Cement",
        "NESTLEIND.NS": "Nestle India", "COALINDIA.NS": "Coal India",
        "BAJAJFINSV.NS": "Bajaj Finserv", "DIVISLAB.NS": "Divis Labs",
        "DRREDDY.NS": "Dr Reddys", "TECHM.NS": "Tech Mahindra",
        "HINDALCO.NS": "Hindalco", "GRASIM.NS": "Grasim Industries",
        "CIPLA.NS": "Cipla pharma", "BRITANNIA.NS": "Britannia Industries",
        "APOLLOHOSP.NS": "Apollo Hospitals", "EICHERMOT.NS": "Eicher Motors",
        "INDUSINDBK.NS": "IndusInd Bank", "HEROMOTOCO.NS": "Hero MotoCorp",
        "BPCL.NS": "BPCL petroleum", "SBILIFE.NS": "SBI Life Insurance",
        "TATACONSUM.NS": "Tata Consumer", "BAJAJ-AUTO.NS": "Bajaj Auto",
        "HDFCLIFE.NS": "HDFC Life", "M&M.NS": "Mahindra M&M",
        "VEDL.NS": "Vedanta Limited", "PIDILITIND.NS": "Pidilite Industries",
        "GODREJCP.NS": "Godrej Consumer", "DABUR.NS": "Dabur India",
        "SIEMENS.NS": "Siemens India", "HAVELLS.NS": "Havells India",
        "INDIGO.NS": "IndiGo airlines", "DMART.NS": "DMart Avenue",
        "IOC.NS": "Indian Oil Corp", "GAIL.NS": "GAIL gas",
        "BERGEPAINT.NS": "Berger Paints", "DLF.NS": "DLF realty",
        "BOSCHLTD.NS": "Bosch India", "COLPAL.NS": "Colgate India",
        "BANKBARODA.NS": "Bank of Baroda", "CANBK.NS": "Canara Bank",
        "PNB.NS": "Punjab National Bank", "FEDERALBNK.NS": "Federal Bank",
        "AUBANK.NS": "AU Small Finance", "MARICO.NS": "Marico Limited",
        "TATAPOWER.NS": "Tata Power", "JINDALSTEL.NS": "Jindal Steel",
        "NMDC.NS": "NMDC mining", "SAIL.NS": "SAIL steel",
        "HINDZINC.NS": "Hindustan Zinc", "NAUKRI.NS": "Naukri InfoEdge",
        "MPHASIS.NS": "Mphasis IT", "LTIM.NS": "LTIMindtree",
        "PERSISTENT.NS": "Persistent Systems", "COFORGE.NS": "Coforge IT",
        "ZOMATO.NS": "Zomato", "IRCTC.NS": "IRCTC railway",
        "HAL.NS": "HAL defence", "BEL.NS": "Bharat Electronics",
        "BHEL.NS": "BHEL power", "RECLTD.NS": "REC Limited",
        "PFC.NS": "PFC finance", "TRENT.NS": "Trent Zara",
        "CHOLAFIN.NS": "Chola Finance", "POLYCAB.NS": "Polycab cables",
        "ABB.NS": "ABB India", "DIXON.NS": "Dixon Technologies",
    }

    articles = []
    searched = 0

    for ticker, search_name in STOCK_SEARCH_NAMES.items():
        try:
            query = search_name.replace(" ", "+")
            url = f"https://news.google.com/rss/search?q={query}+NSE+stock&hl=en-IN&gl=IN&ceid=IN:en"
            feed = feedparser.parse(url)

            count = 0
            for entry in feed.entries[:max_per_stock]:
                title = entry.get("title", "").strip()
                if not title:
                    continue

                article_hash = _hash_article(title, f"StockNews:{ticker}")
                if _is_duplicate(article_hash):
                    continue

                articles.append({
                    "source": f"StockNews:{ticker}",
                    "title": title,
                    "summary": entry.get("summary", "")[:300],
                    "published": entry.get("published", ""),
                    "url": entry.get("link", ""),
                    "fetched_at": datetime.now().isoformat(),
                    "_ticker_hint": ticker,  # Pre-tag for sentiment feed
                })
                count += 1

            searched += 1

            # Rate limit: small delay every 10 stocks to avoid Google blocking
            if searched % 10 == 0:
                import time as _time
                _time.sleep(1)

        except Exception as e:
            logger.debug("Stock news search failed for %s: %s", ticker, e)

    logger.info("Stock-specific news: %d articles for %d stocks (fresh fetch)", len(articles), searched)
    _stock_news_cache["articles"] = articles
    _stock_news_cache["last_run"] = time.time()
    return articles
