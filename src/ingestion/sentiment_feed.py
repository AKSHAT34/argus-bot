"""
Sentiment Feed — Aggregates social sentiment from Reddit and other sources.
Outputs: {source, ticker_mentioned, raw_text, timestamp} for NLP processing.
"""
import logging
import re
from datetime import datetime
from typing import List, Optional, Set

from config.stocks import NIFTY_100

logger = logging.getLogger("ingestion.sentiment_feed")

# Build ticker keyword set for matching (without .NS suffix)
_TICKER_KEYWORDS: Set[str] = set()
for t in NIFTY_100:
    clean = t.replace(".NS", "").replace(".BO", "")
    _TICKER_KEYWORDS.add(clean)
    _TICKER_KEYWORDS.add(f"${clean}")

# Company name → ticker mapping for natural language matching
_COMPANY_NAMES = {
    "reliance": "RELIANCE.NS", "reliance industries": "RELIANCE.NS",
    "tata consultancy": "TCS.NS", "tcs": "TCS.NS",
    "hdfc bank": "HDFCBANK.NS", "infosys": "INFY.NS",
    "icici bank": "ICICIBANK.NS", "hindustan unilever": "HINDUNILVR.NS",
    "state bank": "SBIN.NS", "sbi": "SBIN.NS",
    "bharti airtel": "BHARTIARTL.NS", "airtel": "BHARTIARTL.NS",
    "larsen": "LT.NS", "l&t": "LT.NS",
    "axis bank": "AXISBANK.NS", "asian paints": "ASIANPAINT.NS",
    "maruti": "MARUTI.NS", "maruti suzuki": "MARUTI.NS",
    "titan": "TITAN.NS", "sun pharma": "SUNPHARMA.NS",
    "bajaj finance": "BAJFINANCE.NS", "hcl tech": "HCLTECH.NS",
    "power grid": "POWERGRID.NS", "tata motors": "TATAMOTORS.NS",
    "tata steel": "TATASTEEL.NS", "jsw steel": "JSWSTEEL.NS",
    "adani": "ADANIENT.NS", "adani enterprises": "ADANIENT.NS",
    "adani ports": "ADANIPORTS.NS", "wipro": "WIPRO.NS",
    "ultratech": "ULTRACEMCO.NS", "nestle": "NESTLEIND.NS",
    "coal india": "COALINDIA.NS", "bajaj finserv": "BAJAJFINSV.NS",
    "dr reddy": "DRREDDY.NS", "tech mahindra": "TECHM.NS",
    "hindalco": "HINDALCO.NS", "cipla": "CIPLA.NS",
    "britannia": "BRITANNIA.NS", "apollo hospital": "APOLLOHOSP.NS",
    "eicher": "EICHERMOT.NS", "hero moto": "HEROMOTOCO.NS",
    "bharat petroleum": "BPCL.NS", "bpcl": "BPCL.NS",
    "tata consumer": "TATACONSUM.NS", "bajaj auto": "BAJAJ-AUTO.NS",
    "hdfc life": "HDFCLIFE.NS", "mahindra": "M&M.NS", "m&m": "M&M.NS",
    "vedanta": "VEDL.NS", "pidilite": "PIDILITIND.NS",
    "godrej": "GODREJCP.NS", "dabur": "DABUR.NS",
    "siemens": "SIEMENS.NS", "havells": "HAVELLS.NS",
    "indigo": "INDIGO.NS", "dmart": "DMART.NS", "avenue supermarts": "DMART.NS",
    "indian oil": "IOC.NS", "ioc": "IOC.NS",
    "gail": "GAIL.NS", "berger paints": "BERGEPAINT.NS",
    "dlf": "DLF.NS", "bosch": "BOSCHLTD.NS", "colgate": "COLPAL.NS",
    "bank of baroda": "BANKBARODA.NS", "canara bank": "CANBK.NS",
    "punjab national": "PNB.NS", "pnb": "PNB.NS",
    "federal bank": "FEDERALBNK.NS", "au bank": "AUBANK.NS",
    "marico": "MARICO.NS", "tata power": "TATAPOWER.NS",
    "jindal steel": "JINDALSTEL.NS", "nmdc": "NMDC.NS",
    "sail": "SAIL.NS", "hindustan zinc": "HINDZINC.NS",
    "naukri": "NAUKRI.NS", "info edge": "NAUKRI.NS",
    "mphasis": "MPHASIS.NS", "persistent": "PERSISTENT.NS",
    "coforge": "COFORGE.NS", "zomato": "ZOMATO.NS",
    "irctc": "IRCTC.NS", "hal": "HAL.NS",
    "hindustan aeronautics": "HAL.NS", "bharat electronics": "BEL.NS",
    "bhel": "BHEL.NS", "polycab": "POLYCAB.NS",
    "dixon": "DIXON.NS", "abb": "ABB.NS",
    "ongc": "ONGC.NS", "oil and natural gas": "ONGC.NS",
    "ntpc": "NTPC.NS", "kotak": "KOTAKBANK.NS", "kotak mahindra": "KOTAKBANK.NS",
    "itc": "ITC.NS",
    "hcl technologies": "HCLTECH.NS", "hcl tech": "HCLTECH.NS",
    "bharti airtel": "BHARTIARTL.NS", "airtel": "BHARTIARTL.NS",
    "shree cement": "SHREECEM.NS", "tata motors": "TMPV.NS", "tmpv": "TMPV.NS",
    "united spirits": "UNITDSPR.NS", "diageo": "UNITDSPR.NS",
    "ltimindtree": "LTIM.NS", "lti mindtree": "LTIM.NS",
}


def _extract_tickers(text: str) -> List[str]:
    """Extract mentioned Nifty 100 tickers from text using symbols AND company names."""
    found = []
    text_upper = text.upper()
    text_lower = text.lower()

    # Match ticker symbols
    for kw in _TICKER_KEYWORDS:
        if kw.upper() in text_upper:
            ticker = kw.replace("$", "") + ".NS"
            if ticker not in found:
                found.append(ticker)

    # Match company names (more natural language)
    for name, ticker in _COMPANY_NAMES.items():
        if name in text_lower and ticker not in found:
            found.append(ticker)

    return found


def fetch_reddit_sentiment(
    subreddits: list = None,
    limit_per_sub: int = 25,
) -> List[dict]:
    """
    Fetch posts from Indian market subreddits via PRAW.
    Falls back gracefully if praw is not installed or credentials are missing.
    """
    if subreddits is None:
        subreddits = ["IndianStreetBets", "IndiaInvestments"]

    items = []

    try:
        import praw
        from config.settings import REDDIT_CLIENT_ID, REDDIT_CLIENT_SECRET

        if not REDDIT_CLIENT_ID or not REDDIT_CLIENT_SECRET:
            logger.info("Reddit credentials not configured — skipping")
            return items

        reddit = praw.Reddit(
            client_id=REDDIT_CLIENT_ID,
            client_secret=REDDIT_CLIENT_SECRET,
            user_agent="NiftyBot/1.0",
        )

        for sub_name in subreddits:
            try:
                subreddit = reddit.subreddit(sub_name)
                for post in subreddit.new(limit=limit_per_sub):
                    text = f"{post.title} {post.selftext or ''}"
                    tickers = _extract_tickers(text)

                    if tickers:
                        for ticker in tickers:
                            items.append({
                                "source": f"reddit:r/{sub_name}",
                                "ticker_mentioned": ticker,
                                "raw_text": text[:1000],
                                "timestamp": datetime.fromtimestamp(
                                    post.created_utc
                                ).isoformat(),
                                "score": post.score,
                                "url": f"https://reddit.com{post.permalink}",
                            })

                logger.debug("Reddit r/%s: %d items", sub_name,
                             sum(1 for i in items if sub_name in i["source"]))
            except Exception as e:
                logger.warning("Reddit r/%s failed: %s", sub_name, e)

    except ImportError:
        logger.info("praw not installed — skipping Reddit sentiment")
    except Exception as e:
        logger.warning("Reddit init failed: %s", e)

    logger.info("Reddit sentiment: %d items", len(items))
    return items


def fetch_news_sentiment(news_articles: list = None) -> List[dict]:
    """
    Convert news articles (from news_scraper) into sentiment items.
    Each article is tagged with mentioned tickers.
    Uses _ticker_hint from stock-specific searches for guaranteed matching.
    """
    if news_articles is None:
        from src.ingestion.news_scraper import run_news_scraper
        news_articles = run_news_scraper()

    items = []

    for article in news_articles:
        text = f"{article.get('title', '')} {article.get('summary', '')}"

        # Use pre-tagged ticker hint from stock-specific search
        hint = article.get("_ticker_hint")
        if hint:
            tickers = [hint]
        else:
            tickers = _extract_tickers(text)

        # If no specific ticker found, tag as market-wide
        if not tickers:
            tickers = ["MARKET"]

        for ticker in tickers:
            items.append({
                "source": f"news:{article.get('source', 'unknown')}",
                "ticker_mentioned": ticker,
                "raw_text": text[:1000],
                "timestamp": article.get("published", datetime.now().isoformat()),
            })

    logger.info("News sentiment items: %d", len(items))
    return items


def run_sentiment_feed(news_articles: list = None) -> List[dict]:
    """Full sentiment cycle: Reddit + news articles."""
    items = []
    items.extend(fetch_reddit_sentiment())
    items.extend(fetch_news_sentiment(news_articles))
    logger.info("Sentiment feed complete: %d total items", len(items))
    return items
