"""
MiroFish Strategy Optimizer — Two-Way Integration
Connects Argus with MiroFish (https://github.com/666ghj/MiroFish) for
swarm-intelligence-based market prediction and strategy optimization.

TWO-WAY FLOW:
  Argus → MiroFish: News articles + trade results as seed material
  MiroFish → Argus: Simulation insights + sentiment adjustments

MiroFish API (localhost:5001):
  /api/graph/project/create  — Create project with seed text
  /api/simulation/create     — Run 55-agent simulation
  /api/simulation/<id>/run-status — Check simulation progress
  /api/report/generate       — Generate analysis report
  /api/report/<id>           — Get report content
  /api/simulation/<id>/posts — Get simulated social media posts
"""
import logging
import json
import time
import requests
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Tuple
from pathlib import Path
import os
import sqlite3

logger = logging.getLogger("mirofish.strategy_optimizer")

MIROFISH_API_URL = os.getenv("MIROFISH_API_URL", "http://localhost:5001")


# Persistent project — reuse the same graph, keep adding data
_mirofish_cache = {
    "last_run": None,
    "project_id": "proj_006df906fbfe",  # Existing project with built graph
    "simulation_id": None,
    "insights": None,
    "sector_sentiment": {},
    "cache_ttl_minutes": 240,  # 4 hours — MiroFish runs 3x/day on schedule
}

# Load cached results from disk on startup
def _load_cached_results():
    """Load last MiroFish results from disk (survives restarts)."""
    import json
    cache_file = os.path.join(os.path.dirname(__file__), "../../data/mirofish_latest.json")
    try:
        with open(cache_file) as f:
            data = json.load(f)
        if data.get("sector_sentiment"):
            _mirofish_cache["sector_sentiment"] = data["sector_sentiment"]
            _mirofish_cache["simulation_id"] = data.get("simulation_id")
            _mirofish_cache["insights"] = data
            logger.info("Loaded cached MiroFish results: %s", data.get("sector_sentiment"))
    except Exception:
        pass

_load_cached_results()


class MirofishClient:
    """Two-way client for MiroFish swarm intelligence engine."""

    def __init__(self):
        self.api_url = MIROFISH_API_URL
        self.session = requests.Session()

    def is_available(self) -> bool:
        """Check if MiroFish backend is running."""
        try:
            r = self.session.get(f"{self.api_url}/health", timeout=3)
            return r.status_code == 200
        except Exception:
            return False

    # ═══════════════════════════════════════════════════════════
    # ARGUS → MIROFISH: Send data
    # ═══════════════════════════════════════════════════════════

    def feed_news_articles(self, articles: List[dict]) -> Optional[str]:
        """
        Send news articles to MiroFish as seed material for a new project.
        Uses multipart/form-data with a temporary .txt file (MiroFish API requirement).

        Flow: ontology/generate → build graph → return project_id

        Args:
            articles: List of {title, summary, source} dicts from news_scraper

        Returns:
            project_id string, or None on failure
        """
        if not self.is_available() or not articles:
            return None

        import tempfile

        # Build seed text from articles
        seed_lines = ["Indian Stock Market News — Latest Headlines\n"]
        for i, art in enumerate(articles[:30]):
            title = art.get("title", "")
            summary = art.get("summary", "")
            source = art.get("source", "")
            seed_lines.append(f"{i+1}. [{source}] {title}")
            if summary:
                seed_lines.append(f"   {summary[:200]}")
            seed_lines.append("")

        seed_text = "\n".join(seed_lines)

        try:
            # Step 1: Create project via ontology/generate (multipart/form-data)
            tmp = tempfile.NamedTemporaryFile(mode='w', suffix='.txt', delete=False,
                                              prefix='argus_news_')
            tmp.write(seed_text)
            tmp.close()

            with open(tmp.name, 'rb') as f:
                r = self.session.post(
                    f"{self.api_url}/api/graph/ontology/generate",
                    data={
                        "simulation_requirement": (
                            "Based on these Indian stock market news headlines, "
                            "simulate how investors and traders would react. "
                            "Predict: 1) Which sectors (IT, Banking, Pharma, Auto, "
                            "FMCG, Energy, Metals) will move up or down? "
                            "2) What is the overall market sentiment? "
                            "3) Which Nifty 100 stocks have the strongest signals?"
                        ),
                        "project_name": f"Argus {datetime.now().strftime('%Y-%m-%d %H:%M')}",
                        "additional_context": "Indian NSE stock market, Nifty 100 universe, paper trading bot",
                    },
                    files={"files": ("market_news.txt", f, "text/plain")},
                    timeout=300,
                )

            os.unlink(tmp.name)

            if r.status_code == 200:
                data = r.json()
                if data.get("success"):
                    project_id = data.get("data", {}).get("project_id")
                    logger.info("MiroFish project created: %s (%d articles fed)",
                                project_id, len(articles[:30]))

                    # Step 2: Build knowledge graph
                    self._build_graph(project_id)

                    return project_id

            logger.warning("MiroFish ontology/generate failed: %d %s",
                           r.status_code, r.text[:200])
            return None

        except Exception as e:
            logger.error("Failed to feed news to MiroFish: %s", e)
            return None

    def _build_graph(self, project_id: str) -> bool:
        """Build knowledge graph from ontology (step 2 of project creation)."""
        try:
            r = self.session.post(
                f"{self.api_url}/api/graph/build",
                json={"project_id": project_id},
                timeout=120,
            )
            if r.status_code == 200:
                data = r.json()
                if data.get("success"):
                    logger.info("MiroFish graph build started for project %s", project_id)
                    return True
            logger.warning("MiroFish graph build failed: %d", r.status_code)
        except Exception as e:
            logger.debug("MiroFish graph build error: %s", e)
        return False

    def run_simulation(self, project_id: str, rounds: int = 5) -> Optional[str]:
        """
        Start a MiroFish simulation on a project.
        Full flow: create → prepare → start.

        Uses fewer rounds (5 instead of 10) to reduce memory pressure.
        Prepare generates 82 agent profiles via DeepSeek (~10 min).
        Start spawns BERT-based simulation which can OOM on 8GB VPS.

        Args:
            project_id: From feed_news_articles()
            rounds: Number of simulation rounds (default 5 to avoid OOM)

        Returns:
            simulation_id string, or None on failure
        """
        if not self.is_available():
            return None

        try:
            # Step 1: Create simulation
            r = self.session.post(
                f"{self.api_url}/api/simulation/create",
                json={"project_id": project_id, "rounds": rounds},
                timeout=30,
            )
            if r.status_code != 200 or not r.json().get("success"):
                logger.warning("MiroFish simulation create failed: %d %s", r.status_code, r.text[:100])
                return None

            sim_id = r.json().get("data", {}).get("simulation_id")
            if not sim_id:
                return None
            logger.info("MiroFish simulation created: %s", sim_id)

            # Step 2: Prepare simulation (generates agent profiles + config)
            r = self.session.post(
                f"{self.api_url}/api/simulation/prepare",
                json={"simulation_id": sim_id},
                timeout=60,
            )
            logger.info("MiroFish prepare: %d", r.status_code)

            # Step 3: Start simulation — retry until prepare finishes
            # Prepare takes ~10 min with DeepSeek (82 agent profiles).
            # We retry /start every 15s for up to 15 min.
            started = False
            for attempt in range(60):  # max 15 min (60 × 15s)
                time.sleep(15)
                try:
                    r = self.session.post(
                        f"{self.api_url}/api/simulation/start",
                        json={
                            "simulation_id": sim_id,
                            "platform": "parallel",
                            "max_rounds": rounds,
                            "enable_graph_memory_update": True,
                        },
                        timeout=30,
                    )
                    if r.status_code == 200 and r.json().get("success"):
                        logger.info("MiroFish simulation started: %s (attempt %d)", sim_id, attempt + 1)
                        started = True
                        break
                    elif r.status_code == 400:
                        body = r.text.lower()
                        if "preparing" in body or "\u51c6\u5907" in body:
                            if attempt % 4 == 0:  # Log every 60s
                                logger.info("MiroFish still preparing... (attempt %d)", attempt + 1)
                            continue
                        else:
                            logger.warning("MiroFish start rejected: %d %s", r.status_code, r.text[:200])
                            break
                    else:
                        logger.warning("MiroFish start unexpected: %d %s", r.status_code, r.text[:200])
                        break
                except Exception as e:
                    logger.debug("MiroFish start attempt %d error: %s", attempt + 1, e)

            if not started:
                logger.warning("MiroFish simulation start timed out after 15 min")
            return sim_id

        except Exception as e:
            logger.error("Failed to run MiroFish simulation: %s", e)
            return None

    def submit_trade_result(self, trade: Dict) -> bool:
        """Submit a completed trade to MiroFish for learning."""
        if not self.is_available():
            return False

        try:
            r = self.session.post(
                f"{self.api_url}/api/trades/submit",
                json={
                    "ticker": trade.get("ticker"),
                    "entry_price": trade.get("entry_price"),
                    "exit_price": trade.get("exit_price"),
                    "pnl_pct": trade.get("outcome_pct"),
                    "strategy": trade.get("strategy_tag"),
                    "regime": trade.get("regime"),
                },
                timeout=5,
            )
            if r.status_code == 200:
                logger.info("Trade submitted to MiroFish: %s", trade.get("ticker"))
                return True
        except Exception as e:
            logger.debug("MiroFish trade submission failed: %s", e)
        return False




    # ═══════════════════════════════════════════════════════════
    # MIROFISH → ARGUS: Pull insights
    # ═══════════════════════════════════════════════════════════

    def get_simulation_status(self, simulation_id: str) -> Optional[dict]:
        """Check if a simulation is still running or completed."""
        if not self.is_available():
            return None

        try:
            r = self.session.get(
                f"{self.api_url}/api/simulation/{simulation_id}/run-status",
                timeout=5,
            )
            if r.status_code == 200:
                return r.json().get("data", {})
        except Exception:
            pass
        return None

    def stop_simulation(self, simulation_id: str) -> bool:
        """Stop a completed simulation to free its process resources."""
        if not self.is_available():
            return False
        try:
            # Try the stop endpoint first
            r = self.session.post(
                f"{self.api_url}/api/simulation/stop",
                json={"simulation_id": simulation_id},
                timeout=10,
            )
            if r.status_code == 200 and r.json().get("success"):
                logger.info("MiroFish simulation %s stopped via API", simulation_id)
                return True

            # If stop fails (already completed/failed), that's fine —
            # the hourly cron cleanup will handle zombie processes.
            logger.debug("MiroFish stop for %s: %s (cron cleanup will handle)", 
                        simulation_id, r.text[:100] if r.status_code != 200 else "already stopped")
            return True
        except Exception as e:
            logger.debug("MiroFish stop failed: %s", e)
        return False



    def get_simulation_posts(self, simulation_id: str, platform: str = "reddit") -> List[dict]:
        """
        Get simulated social media posts from a completed simulation.
        These represent how 55 AI agents reacted to the news.

        Returns:
            List of post dicts with content, sentiment, agent info
        """
        if not self.is_available():
            return []

        try:
            r = self.session.get(
                f"{self.api_url}/api/simulation/{simulation_id}/posts",
                params={"platform": platform, "limit": 100},
                timeout=10,
            )
            if r.status_code == 200:
                data = r.json()
                if data.get("success"):
                    posts = data.get("data", {}).get("posts", [])
                    logger.info("Got %d simulated posts from MiroFish", len(posts))
                    return posts
        except Exception as e:
            logger.debug("Failed to get MiroFish posts: %s", e)
        return []

    def generate_report(self, simulation_id: str) -> Optional[str]:
        """
        Request MiroFish to generate an analysis report.
        Returns task_id for polling.
        """
        if not self.is_available():
            return None

        try:
            r = self.session.post(
                f"{self.api_url}/api/report/generate",
                json={"simulation_id": simulation_id},
                timeout=30,
            )
            if r.status_code == 200:
                data = r.json()
                if data.get("success"):
                    return data.get("data", {}).get("task_id") or data.get("data", {}).get("report_id")
        except Exception as e:
            logger.debug("Failed to generate MiroFish report: %s", e)
        return None

    def get_report(self, report_id: str) -> Optional[dict]:
        """Get a completed report from MiroFish."""
        if not self.is_available():
            return None

        try:
            r = self.session.get(
                f"{self.api_url}/api/report/{report_id}",
                timeout=10,
            )
            if r.status_code == 200:
                data = r.json()
                if data.get("success"):
                    return data.get("data", {})
        except Exception:
            pass
        return None

    def extract_sector_sentiment(self, posts: List[dict]) -> Dict[str, float]:
        """
        Analyze simulated posts to extract sector-level sentiment.
        Uses FinBERT for accurate sentiment scoring, falls back to keywords.

        Returns:
            Dict of sector → sentiment adjustment (-0.15 to +0.15)
        """
        if not posts:
            return {}

        # Extract text content from posts
        texts = []
        for post in posts:
            content = str(post.get("content", "") or post.get("body", ""))
            if content.strip():
                texts.append(content)

        if not texts:
            logger.info("MiroFish: no text content in %d posts", len(posts))
            return {}

        # Try FinBERT first (handles Chinese + English, contextual understanding)
        try:
            from src.ml.finbert_sentiment import get_finbert
            fb = get_finbert()
            if fb.is_available:
                adjustments = fb.aggregate_sector_sentiment(texts)
                if adjustments:
                    logger.info("MiroFish FinBERT sector sentiment: %s", adjustments)
                    return adjustments
                logger.info("MiroFish FinBERT: no sector signals from %d posts", len(texts))
        except Exception as e:
            logger.debug("MiroFish FinBERT failed, using keyword fallback: %s", e)

        # Keyword fallback (same as before)
        return self._keyword_sector_sentiment(posts)

    def _keyword_sector_sentiment(self, posts: List[dict]) -> Dict[str, float]:
        """Keyword-based sector sentiment extraction (fallback)."""
        from config.stocks import SECTOR_MAP

        sectors = set(SECTOR_MAP.values())
        sector_scores = {s: [] for s in sectors}

        sector_keywords = {
            "IT": ["tech", "software", "it ", "digital", "tcs", "infy", "wipro", "hcl",
                   "persistent", "tejas", "科技", "软件", "信息技术"],
            "BANKING": ["bank", "npa", "credit", "loan", "rbi", "hdfc", "icici", "sbi",
                        "axis", "kotak", "银行", "信贷", "金融"],
            "PHARMA": ["pharma", "drug", "health", "hospital", "medicine", "cipla",
                       "医疗", "医药", "健康", "制药"],
            "AUTO": ["auto", "car", "vehicle", "ev ", "electric", "maruti", "eicher",
                     "汽车", "电动"],
            "FMCG": ["fmcg", "consumer", "food", "retail", "itc", "hindustan",
                     "消费", "零售"],
            "ENERGY": ["oil", "gas", "energy", "power", "reliance", "ongc", "ntpc",
                       "石油", "能源", "电力", "crude"],
            "METALS": ["metal", "steel", "mining", "iron", "tata steel", "jsw",
                       "金属", "钢铁"],
            "REALTY": ["real estate", "property", "housing", "dlf", "房地产"],
            "TELECOM": ["telecom", "5g", "airtel", "jio", "bharti", "电信"],
        }

        bullish_words = {
            "buy", "bullish", "up", "gain", "rally", "surge", "growth", "positive",
            "strong", "outperform", "upgrade", "recommend",
            "买入", "看涨", "上涨", "增长", "强劲", "积极", "乐观", "推荐",
            "坚韧", "韧性", "机会", "利好", "反弹", "稳定",
        }
        bearish_words = {
            "sell", "bearish", "down", "fall", "crash", "decline", "weak", "negative",
            "fear", "risk", "underperform", "downgrade", "reduce",
            "卖出", "看跌", "下跌", "下降", "疲软", "消极", "悲观", "风险",
            "恐慌", "抛售", "减持", "利空", "波动", "不确定",
        }

        for post in posts:
            content = str(post.get("content", "") or post.get("body", "")).lower()
            if not content:
                continue
            bull = sum(1 for w in bullish_words if w in content)
            bear = sum(1 for w in bearish_words if w in content)
            total = bull + bear
            if total == 0:
                continue
            post_sentiment = (bull - bear) / total

            for sector, keywords in sector_keywords.items():
                if any(kw in content for kw in keywords):
                    if sector in sector_scores:
                        sector_scores[sector].append(post_sentiment)

        adjustments = {}
        for sector, scores in sector_scores.items():
            if scores:
                avg = sum(scores) / len(scores)
                adjustments[sector] = round(max(-0.15, min(0.15, avg * 0.15)), 4)

        if adjustments:
            logger.info("MiroFish keyword sector sentiment: %s", adjustments)
        else:
            logger.info("MiroFish: no sector signals from %d posts", len(posts))

        return adjustments


# Global client instance
mirofish_client = MirofishClient()


# ═══════════════════════════════════════════════════════════════
# HIGH-LEVEL FUNCTIONS (called from scheduler)
# ═══════════════════════════════════════════════════════════════

def run_mirofish_analysis(news_articles: List[dict]) -> Dict[str, float]:
    """
    Full MiroFish analysis cycle (runs in background thread).
    Returns cached sector sentiment immediately if available.
    The actual simulation runs asynchronously and updates the cache.

    Args:
        news_articles: From news_scraper.run_news_scraper()

    Returns:
        Dict of sector → confidence adjustment (-0.15 to +0.15)
        Returns cached data while new simulation runs in background.
    """
    global _mirofish_cache
    import threading

    if not mirofish_client.is_available():
        return _mirofish_cache.get("sector_sentiment", {})

    # Check cache
    if _mirofish_cache["last_run"]:
        elapsed = (datetime.now() - _mirofish_cache["last_run"]).total_seconds() / 60
        if elapsed < _mirofish_cache["cache_ttl_minutes"]:
            return _mirofish_cache.get("sector_sentiment", {})

    # Run analysis in background thread (don't block trading cycle)
    def _background_analysis():
        global _mirofish_cache
        logger.info("═══ MIROFISH BACKGROUND ANALYSIS ═══")
        try:
            # Reuse existing project — no need to create new ontology/graph each time
            project_id = _mirofish_cache.get("project_id")

            if not project_id:
                # First time — create a new project
                project_id = mirofish_client.feed_news_articles(news_articles)
                if not project_id:
                    logger.warning("MiroFish: project creation failed")
                    return

            # Feed today's trade results to MiroFish (so agents know our P&L)
            try:
                sync_trades_to_mirofish()
            except Exception as e:
                logger.debug("Trade sync to MiroFish skipped: %s", e)

            # Run simulation with graph_memory_update enabled.
            # This means all agent activity (posts, comments, likes) gets
            # written back to the Zep knowledge graph, expanding it each run.
            # Over time the graph accumulates:
            #   - Original news articles (from project creation)
            #   - Agent reactions and predictions from every simulation
            #   - Trade results submitted via submit_trade_result()
            # This makes each subsequent simulation more informed.
            sim_id = mirofish_client.run_simulation(project_id, rounds=10)
            if not sim_id:
                logger.warning("MiroFish: simulation start failed")
                return

            # Wait for simulation (poll every 15 sec, max 15 min)
            # Simulation may OOM-fail on 8GB VPS — we still extract posts from partial runs
            final_status = "unknown"
            for _ in range(60):
                time.sleep(15)
                status = mirofish_client.get_simulation_status(sim_id)
                if status:
                    runner_status = status.get("runner_status", "")
                    actions = status.get("total_actions_count", 0)
                    if runner_status in ("completed", "idle"):
                        final_status = "completed"
                        break
                    elif runner_status == "failed":
                        # OOM or other crash — still try to extract posts
                        logger.warning("MiroFish simulation failed (likely OOM) with %d actions", actions)
                        final_status = "partial"
                        break
                    elif status.get("progress_percent", 0) >= 100:
                        final_status = "completed"
                        break

            # Extract posts (works even from partial/failed simulations)
            posts = mirofish_client.get_simulation_posts(sim_id, "reddit")
            posts += mirofish_client.get_simulation_posts(sim_id, "twitter")
            
            if not posts:
                logger.warning("MiroFish: 0 posts from simulation %s (status=%s)", sim_id, final_status)
                return

            sector_sentiment = mirofish_client.extract_sector_sentiment(posts)

            # Stop the simulation process to free RAM (prevents zombie processes)
            mirofish_client.stop_simulation(sim_id)

            _mirofish_cache.update({
                "last_run": datetime.now(),
                "project_id": project_id,
                "simulation_id": sim_id,
                "sector_sentiment": sector_sentiment,
                "insights": {
                    "posts_analyzed": len(posts),
                    "sectors_with_signal": len(sector_sentiment),
                    "timestamp": datetime.now().isoformat(),
                },
            })

            # Save to disk so results survive restarts
            try:
                import json as _json
                cache_file = os.path.join(os.path.dirname(__file__), "../../data/mirofish_latest.json")
                with open(cache_file, "w") as f:
                    _json.dump({
                        "project_id": project_id,
                        "simulation_id": sim_id,
                        "sector_sentiment": sector_sentiment,
                        "posts_count": len(posts),
                        "timestamp": datetime.now().isoformat(),
                    }, f, indent=2)
            except Exception:
                pass

            logger.info("MiroFish analysis complete: %d posts → %d sector signals",
                         len(posts), len(sector_sentiment))

        except Exception as e:
            logger.error("MiroFish background analysis failed: %s", e)

    # Start background thread
    thread = threading.Thread(target=_background_analysis, daemon=True)
    thread.start()
    logger.info("MiroFish analysis started in background thread")

    # Return cached data immediately (may be empty on first run)
    return _mirofish_cache.get("sector_sentiment", {})


def apply_mirofish_adjustments(
    ranked_stocks: List[dict],
    sector_sentiment: Dict[str, float],
) -> List[dict]:
    """
    Apply MiroFish sector sentiment adjustments to ranked stock scores.

    Args:
        ranked_stocks: Output from stock_ranker.rank_stocks()
        sector_sentiment: From run_mirofish_analysis()

    Returns:
        Same list with adjusted confidence_score values
    """
    if not sector_sentiment:
        return ranked_stocks

    from config.stocks import get_sector

    adjusted_count = 0
    for stock in ranked_stocks:
        ticker = stock["ticker"]
        sector = get_sector(ticker)
        adjustment = sector_sentiment.get(sector, 0.0)

        if adjustment != 0.0:
            original = stock["confidence_score"]
            adjusted = max(0.0, min(1.0, original + adjustment))
            stock["confidence_score"] = round(adjusted, 4)
            stock["mirofish_adjustment"] = round(adjustment, 4)
            adjusted_count += 1

    if adjusted_count > 0:
        logger.info("MiroFish adjusted %d stocks across %d sectors",
                     adjusted_count, len(sector_sentiment))
        # Re-sort by adjusted confidence
        ranked_stocks.sort(key=lambda x: x["confidence_score"], reverse=True)

    return ranked_stocks


def get_mirofish_insights() -> Optional[dict]:
    """Get the latest cached MiroFish insights for dashboard/API."""
    return _mirofish_cache.get("insights")


def sync_trades_to_mirofish():
    """Sync completed trades from Argus to MiroFish."""
    if not mirofish_client.is_available():
        logger.info("MiroFish not available — skipping sync")
        return

    from config.settings import DB_PATH

    conn = sqlite3.connect(DB_PATH)
    rows = conn.execute("""
        SELECT trade_id, ticker, entry_ts, exit_ts, outcome_pct, strategy_tag, regime, features_json
        FROM pattern_memory WHERE exit_ts IS NOT NULL
        ORDER BY exit_ts DESC LIMIT 100
    """).fetchall()
    conn.close()

    synced = 0
    for row in rows:
        trade = {
            "trade_id": row[0], "ticker": row[1], "entry_ts": row[2],
            "exit_ts": row[3], "outcome_pct": row[4], "strategy_tag": row[5],
            "regime": row[6], "features_json": row[7],
        }
        if mirofish_client.submit_trade_result(trade):
            synced += 1

    if synced:
        logger.info("Synced %d trades to MiroFish", synced)
