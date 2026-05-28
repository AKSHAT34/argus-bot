"""
Scheduler — APScheduler-based orchestrator for all data feeds.
- Every 5 min during market hours: OHLCV, technical processing, ML scoring, decisions
- Every 30 min after hours: news, fundamentals, macro
- Every 60 seconds: risk check loop on open positions
- Sunday 11 PM: weekly retrain
"""
import logging
from datetime import datetime, timedelta

from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger
from apscheduler.triggers.interval import IntervalTrigger

from config.settings import (
    MARKET_OPEN_HOUR, MARKET_OPEN_MINUTE,
    MARKET_CLOSE_HOUR, MARKET_CLOSE_MINUTE,
    INTRADAY_INTERVAL_MINUTES,
    AFTER_HOURS_INTERVAL_MINUTES,
    RISK_CHECK_INTERVAL_SECONDS,
    WEEKLY_RETRAIN_DAY, WEEKLY_RETRAIN_HOUR,
)

logger = logging.getLogger("ingestion.scheduler")


def is_market_hours() -> bool:
    """Check if current time falls within NSE trading hours (IST), accounting for holidays."""
    from datetime import timezone
    # Always use IST regardless of server timezone
    utc_now = datetime.now(timezone.utc)
    ist_offset = timedelta(hours=5, minutes=30)
    now = utc_now + ist_offset

    if now.weekday() >= 5:  # Saturday/Sunday
        return False

    # NSE holidays 2026 (dates in IST)
    NSE_HOLIDAYS = {
        "2026-01-26", "2026-02-26", "2026-03-14", "2026-03-26", "2026-03-31",
        "2026-04-14", "2026-04-18", "2026-05-01", "2026-06-26", "2026-07-07",
        "2026-08-15", "2026-08-28", "2026-10-02", "2026-10-20", "2026-10-21",
        "2026-10-23", "2026-11-04", "2026-11-05", "2026-12-25",
    }
    today_str = now.strftime("%Y-%m-%d")
    if today_str in NSE_HOLIDAYS:
        return False

    market_open = now.replace(hour=MARKET_OPEN_HOUR, minute=MARKET_OPEN_MINUTE,
                              second=0, microsecond=0)
    market_close = now.replace(hour=MARKET_CLOSE_HOUR, minute=MARKET_CLOSE_MINUTE,
                               second=0, microsecond=0)
    return market_open <= now <= market_close


def _intraday_cycle(broker):
    """
    5-minute cycle during market hours:
    1. Fetch OHLCV + NSE data
    2. Compute technical indicators
    3. Build feature vectors
    4. Check and update open positions (continuous learning)
    5. Train ML on new outcomes
    6. Score all stocks
    7. Make trading decisions
    8. Execute signals
    """
    if not is_market_hours():
        return

    logger.info("─── 5-MIN CYCLE START ───")

    try:
        # 1. Ingest market data — use intraday candles during market hours
        from src.ingestion.market_feed import fetch_ohlcv, store_ohlcv
        from src.ingestion.macro_feed import run_macro_feed

        try:
            from config.stocks import NIFTY_100
            # 15-minute candles for last 5 days — gives intraday resolution
            # while keeping download fast (100 tickers × 5 days × ~26 candles)
            df = fetch_ohlcv(tickers=NIFTY_100, period="5d", interval="15m")
            if not df.empty:
                store_ohlcv(df)
            else:
                # Fallback to daily if intraday fails
                df = fetch_ohlcv(tickers=NIFTY_100, period="5d", interval="1d")
                if not df.empty:
                    store_ohlcv(df)
        except Exception as e:
            logger.warning("OHLCV fetch failed: %s — continuing with cached data", e)

        try:
            run_macro_feed()
        except Exception as e:
            logger.warning("Macro feed failed: %s — continuing", e)

        # 2. Process: compute features
        from src.processing.feature_builder import build_all_features
        features = build_all_features()
        
        if not features:
            logger.error("Feature generation failed - skipping cycle")
            return

        # 3. Continuous Learning: Check positions and train ML
        from src.ml.continuous_learner import continuous_learner
        learning_result = continuous_learner.run_learning_cycle(broker=broker)
        
        logger.info("Learning cycle: %d positions checked, %d closed",
                   learning_result.get("position_check", {}).get("checked", 0),
                   learning_result.get("position_check", {}).get("closed", 0))

        # 4. Cognitive layer integration
        from config.settings import ENABLE_COGNITIVE_LAYER
        if ENABLE_COGNITIVE_LAYER:
            from src.cognition.integrator import install_cognitive_layer
            install_cognitive_layer()
            logger.info("Cognitive layer active")

        # 5. Score and rank stocks
        from src.decision.stock_ranker import rank_stocks
        ranked = rank_stocks(features)
        
        if not ranked:
            logger.warning("No stocks ranked - skipping trading decisions")
            return

        # 5b. MiroFish: Feed news + get sector sentiment adjustments
        try:
            from src.ingestion.news_scraper import run_news_scraper
            from src.mirofish.strategy_optimizer import run_mirofish_analysis, apply_mirofish_adjustments
            news_articles = run_news_scraper()
            sector_sentiment = run_mirofish_analysis(news_articles)
            if sector_sentiment:
                ranked = apply_mirofish_adjustments(ranked, sector_sentiment)
                logger.info("MiroFish adjustments applied to %d stocks", len(ranked))
        except Exception as e:
            logger.debug("MiroFish integration skipped: %s", e)

        # 5c. Geopolitical intelligence: adjust rankings based on global events
        try:
            from src.ingestion.geopolitical_feed import get_latest_impact
            geo = get_latest_impact()
            ticker_impact = geo.get("ticker_impact", {})
            if ticker_impact:
                for stock in ranked:
                    ticker = stock["ticker"]
                    geo_score = ticker_impact.get(ticker, 0)
                    if geo_score != 0:
                        # Adjust confidence by up to ±10% based on geopolitical impact
                        adjustment = geo_score * 0.10
                        old_conf = stock["confidence_score"]
                        stock["confidence_score"] = round(
                            max(0, min(1, old_conf + adjustment)), 4
                        )
                        if abs(geo_score) >= 0.3:
                            logger.info("GEO: %s conf %.3f -> %.3f (geo=%+.2f)",
                                        ticker, old_conf, stock["confidence_score"], geo_score)
                # Re-sort after adjustments
                ranked.sort(key=lambda x: x["confidence_score"], reverse=True)
                logger.info("Geopolitical adjustments applied to %d tickers",
                            sum(1 for t in ticker_impact if ticker_impact[t] != 0))
        except Exception as e:
            logger.debug("Geopolitical integration skipped: %s", e)

        # 5. Make trade decisions
        from src.decision.trade_selector import select_trades
        signals = select_trades(ranked, broker)

        # 6. Execute signals
        from src.execution.order_manager import process_signals
        execution_results = process_signals(signals, broker)

        # 7. Record executed trades in ML prediction tracker
        _record_predictions(execution_results, features)

        # 8. Update strategy stats for any trades closed this cycle
        _update_strategy_stats_for_closed(learning_result)

        logger.info("─── 5-MIN CYCLE COMPLETE ───")

    except Exception as e:
        logger.error("Intraday cycle error: %s", e, exc_info=True)


def _record_predictions(execution_results, features_map):
    """Record executed trades in the ML prediction tracker for outcome validation."""
    if not execution_results:
        return
    try:
        from src.ai.ml_trainer import prediction_tracker

        for result in execution_results:
            ticker = result.get("ticker", "")
            if not ticker:
                continue

            feat = features_map.get(ticker, {})
            entry_price = result.get("entry_price", result.get("price", 0))
            if not entry_price:
                continue

            prediction = {
                "ticker": ticker,
                "current_price": entry_price,
                "target_price": entry_price * 1.10,  # 10% target
                "stop_loss": entry_price * 0.96,      # 4% stop
                "timeframe": "intraday",
                "estimated_days": 5,
                "signals": [],
                "ml_confidence": feat.get("confidence_score", 0) if isinstance(feat, dict) else 0,
                "score": 0,
                "volatility_pct": 0,
            }

            pred_id = prediction_tracker.record_prediction(prediction)
            logger.info("ML prediction recorded: %s → %s", ticker, pred_id)

    except Exception as e:
        logger.debug("Prediction recording skipped: %s", e)


def _update_strategy_stats_for_closed(learning_result):
    """Update cognitive strategy stats for trades closed this cycle."""
    closed_count = learning_result.get("position_check", {}).get("closed", 0)
    if closed_count == 0:
        return
    try:
        import sqlite3
        from config.settings import DB_PATH
        from src.cognition.strategy import strategy_tracker

        conn = sqlite3.connect(DB_PATH)
        # Get recently closed trades (last 10 minutes to catch this cycle)
        from datetime import datetime, timedelta
        cutoff = (datetime.now() - timedelta(minutes=10)).isoformat()
        rows = conn.execute(
            "SELECT trade_id, outcome_pct FROM pattern_memory "
            "WHERE exit_ts IS NOT NULL AND exit_ts > ? AND outcome_pct IS NOT NULL",
            (cutoff,)
        ).fetchall()
        conn.close()

        for trade_id, outcome_pct in rows:
            strategy_tracker.update_stats_from_trade(trade_id, outcome_pct)

        if rows:
            logger.info("Strategy stats updated for %d closed trades", len(rows))

    except Exception as e:
        logger.debug("Strategy stats update skipped: %s", e)


def _after_hours_cycle():
    """30-minute cycle for news, sentiment, macro, fundamentals, geopolitical."""
    logger.info("─── AFTER-HOURS CYCLE ───")

    try:
        from src.ingestion.news_scraper import run_news_scraper
        articles = run_news_scraper()

        from src.ingestion.sentiment_feed import run_sentiment_feed
        run_sentiment_feed(articles)

        from src.ingestion.macro_feed import run_macro_feed
        run_macro_feed()

        # Geopolitical intelligence (runs every 30 min)
        try:
            from src.ingestion.geopolitical_feed import run_geopolitical_feed
            geo_result = run_geopolitical_feed()
            logger.info("Geopolitical feed: %d events, %d sectors impacted",
                        geo_result.get("events_fetched", 0),
                        len(geo_result.get("sector_impact", {})))
        except Exception as e:
            logger.debug("Geopolitical feed skipped: %s", e)

        # Fundamentals only once daily after market close
        now = datetime.now()
        if now.hour >= 16 and now.hour <= 17:
            from src.ingestion.fundamentals import run_fundamentals_feed
            run_fundamentals_feed()

    except Exception as e:
        logger.error("After-hours cycle error: %s", e, exc_info=True)


def _risk_check_loop(broker):
    """60-second risk check on all open positions — price + sentiment."""
    if not is_market_hours():
        return

    try:
        from src.risk.stop_loss import check_all_stops
        from src.risk.take_profit import check_all_targets
        from src.risk.portfolio_guard import check_portfolio_health

        check_all_stops(broker)
        check_all_targets(broker)
        check_portfolio_health(broker)

        # Sentiment-aware exit: check if news turned against open positions
        _check_sentiment_exits(broker)

    except Exception as e:
        logger.error("Risk check error: %s", e, exc_info=True)


def _check_sentiment_exits(broker):
    """
    Check if sentiment has turned strongly negative for any open position.
    If a stock we hold has very bad news (sentiment < -0.5), ask the LLM
    whether to exit immediately — don't wait for the price to drop.
    
    Runs every 60 seconds as part of the risk check loop.
    Only fetches fresh sentiment every 5 minutes (cached).
    """
    import time as _time

    # Rate limit: only check sentiment every 5 minutes
    now = _time.time()
    last_check = getattr(_check_sentiment_exits, '_last_run', 0)
    if now - last_check < 300:  # 5 minutes
        return
    _check_sentiment_exits._last_run = now

    if not broker.positions:
        return

    try:
        # Get fresh sentiment for held stocks
        from src.ingestion.news_scraper import fetch_stock_specific_news
        from src.ingestion.sentiment_feed import fetch_news_sentiment
        from src.processing.nlp_sentiment import aggregate_sentiment

        held_tickers = list(broker.positions.keys())
        
        # Quick news check for held stocks only
        articles = []
        for ticker in held_tickers:
            clean = ticker.replace(".NS", "")
            try:
                import feedparser
                url = f"https://news.google.com/rss/search?q={clean}+NSE+stock&hl=en-IN&gl=IN&ceid=IN:en"
                feed = feedparser.parse(url)
                for entry in feed.entries[:3]:
                    title = entry.get("title", "").strip()
                    if title:
                        articles.append({
                            "source": f"SentinelCheck:{ticker}",
                            "title": title,
                            "summary": entry.get("summary", "")[:300],
                            "_ticker_hint": ticker,
                        })
            except Exception:
                pass

        if not articles:
            return

        # Score with FinBERT
        items = fetch_news_sentiment(articles)
        scores = aggregate_sentiment(items)

        # Check for strongly negative sentiment on held stocks
        for ticker in held_tickers:
            sent = scores.get(ticker, 0.0)
            if sent < -0.5:  # Strongly negative
                pos = broker.positions.get(ticker)
                if not pos or pos.get("qty", 0) <= 0:
                    continue

                entry_price = pos.get("avg_price", 0)
                current_price = pos.get("current_price", entry_price)
                pnl_pct = ((current_price - entry_price) / entry_price * 100) if entry_price > 0 else 0

                # Get fundamentals for this stock
                fundamentals = {}
                try:
                    conn_f = sqlite3.connect(DB_PATH)
                    feat_row = conn_f.execute(
                        "SELECT features_json FROM features WHERE ticker = ? ORDER BY timestamp DESC LIMIT 1",
                        (ticker,)
                    ).fetchone()
                    conn_f.close()
                    if feat_row:
                        all_feat = json.loads(feat_row[0]) if feat_row[0] else {}
                        fundamentals = {k: v for k, v in all_feat.items() if k.startswith("f_")}
                except Exception:
                    pass

                quality = fundamentals.get("f_quality_score", 0)
                value = fundamentals.get("f_value_score", 0)

                # DECISION FORK: Is this a panic sell or a buying opportunity?
                if pnl_pct < -5 and quality > 0.3 and value > 0:
                    # Stock dropped >5%, but fundamentals are decent — evaluate dip buy
                    try:
                        from src.decision.llm_evaluator import evaluate_dip_opportunity
                        # Find the bad headline
                        bad_headline = ""
                        for a in articles:
                            if a.get("_ticker_hint") == ticker:
                                bad_headline = a.get("title", "")
                                break

                        dip_decision = evaluate_dip_opportunity(
                            ticker=ticker, entry_price=entry_price,
                            current_price=current_price, drop_pct=pnl_pct,
                            fundamentals=fundamentals, sentiment=sent,
                            news_headline=bad_headline,
                            portfolio_value=broker.get_portfolio_value(),
                            cash_available=broker.cash,
                            existing_qty=pos.get("qty", 0),
                        )

                        if dip_decision.get("action") == "BUY_MORE":
                            add_pct = dip_decision.get("add_pct", 5)
                            add_value = broker.get_portfolio_value() * (add_pct / 100)
                            add_qty = max(1, int(add_value / current_price))
                            hold_weeks = dip_decision.get("hold_weeks", 2)

                            if broker.cash >= add_value + 100:
                                # Extend time stop for this position
                                pos["_extended_hold"] = hold_weeks * 7  # days
                                result = broker.buy(
                                    ticker=ticker, qty=add_qty,
                                    limit_price=current_price,
                                    reason="DIP_BUY",
                                )
                                if result.get("status") == "filled":
                                    logger.info(
                                        "DIP BUY: Added %d shares of %s @ Rs %.0f (hold %dw) — %s",
                                        add_qty, ticker, current_price, hold_weeks,
                                        dip_decision.get("reasoning", "")[:60]
                                    )
                            else:
                                logger.info("DIP BUY: Would add %s but insufficient cash (Rs %.0f)",
                                            ticker, broker.cash)

                        elif dip_decision.get("action") == "EXIT":
                            logger.warning("DIP EVAL says EXIT %s despite good fundamentals — %s",
                                           ticker, dip_decision.get("reasoning", "")[:60])
                            broker.sell(ticker, pos["qty"], reason="DIP_EXIT")
                        else:
                            logger.info("DIP EVAL: HOLD %s — %s",
                                        ticker, dip_decision.get("reasoning", "")[:60])

                    except Exception as e:
                        logger.debug("Dip evaluation failed for %s: %s", ticker, e)

                else:
                    # Bad news + weak fundamentals = exit
                    try:
                        from src.decision.llm_evaluator import evaluate_exit
                        features = {"t_rsi": 50, "t_ema_signal": 0}
                        decision = evaluate_exit(
                            ticker=ticker, entry_price=entry_price,
                            current_price=current_price, days_held=0,
                            pnl_pct=pnl_pct, features=features, sentiment=sent,
                        )

                        if decision.get("action") == "EXIT":
                            logger.warning(
                                "SENTIMENT EXIT: %s — sentiment %.2f, LLM says EXIT: %s",
                                ticker, sent, decision.get("reasoning", "")[:60]
                            )
                            broker.sell(ticker, pos["qty"], reason="SENTIMENT_EXIT")
                        else:
                            logger.info("Sentiment negative for %s (%.2f) but LLM says %s: %s",
                                        ticker, sent, decision.get("action"),
                                        decision.get("reasoning", "")[:60])
                    except Exception as e:
                        if sent < -0.8:
                            logger.warning("EMERGENCY SENTIMENT EXIT: %s — sentiment %.2f, LLM unavailable",
                                            ticker, sent)
                            broker.sell(ticker, pos["qty"], reason="EMERGENCY_SENTIMENT_EXIT")
                        else:
                            logger.debug("Sentiment exit check failed for %s: %s", ticker, e)

    except Exception as e:
        logger.debug("Sentiment exit check error: %s", e)


def _mirofish_scheduled_analysis():
    """
    Scheduled MiroFish analysis — runs 3x daily:
      8:30 AM  — Pre-market: overnight news → set day's strategy
      12:30 PM — Midday: morning trading news → refresh signals
      4:00 PM  — Post-market: day's results → feed into next day's strategy

    Each run takes 5-10 minutes (llama3.1:8b on VPS).
    Results are cached and applied to stock scores in the intraday cycle.
    """
    logger.info("═══ MIROFISH SCHEDULED ANALYSIS ═══")

    try:
        # Scrape fresh news
        from src.ingestion.news_scraper import run_news_scraper
        articles = run_news_scraper()

        if not articles:
            logger.warning("MiroFish: no news articles to analyze")
            return

        # Include trade results in post-market run (4 PM)
        now = datetime.now()
        if now.hour >= 16:
            try:
                from src.ml.pattern_memory import get_all_completed_trades
                trades = get_all_completed_trades()
                if trades:
                    for t in trades[-10:]:
                        outcome = "profit" if t["outcome_pct"] > 0 else "loss"
                        articles.append({
                            "title": f"Argus trade {t['ticker']}: {t['outcome_pct']:+.1f}% {outcome}",
                            "summary": f"Strategy: {t.get('strategy_tag', 'unknown')}, Regime: {t.get('regime', 'unknown')}",
                            "source": "Argus Trading Bot",
                        })
                    logger.info("Added %d trade results to MiroFish analysis", min(len(trades), 10))
            except Exception as e:
                logger.debug("Could not add trade results: %s", e)

        # Add geopolitical events to MiroFish analysis
        try:
            from src.ingestion.geopolitical_feed import get_recent_events
            geo_events = get_recent_events(10)
            for evt in geo_events:
                cls = evt.get("classification", {})
                articles.append({
                    "title": evt["title"],
                    "summary": f"Geopolitical: {cls.get('direction', 'MIXED')} for {', '.join(cls.get('affected_sectors', []))}. Severity: {cls.get('severity', 0)}/5",
                    "source": f"Geopolitical:{evt.get('source', '')}",
                })
            if geo_events:
                logger.info("Added %d geopolitical events to MiroFish analysis", len(geo_events))
        except Exception as e:
            logger.debug("Could not add geo events to MiroFish: %s", e)

        # Run MiroFish analysis (background thread — non-blocking)
        from src.mirofish.strategy_optimizer import run_mirofish_analysis
        run_mirofish_analysis(articles)

    except Exception as e:
        logger.error("MiroFish scheduled analysis error: %s", e, exc_info=True)


def _weekly_retrain():
    """Sunday night: retrain ML models + LLM portfolio review + refresh correlation graph."""
    logger.info("═══ WEEKLY RETRAIN START ═══")
    try:
        # LLM Portfolio Review — Argus evaluates its own performance
        try:
            from src.decision.llm_evaluator import evaluate_portfolio
            from src.ml.pattern_memory import get_trade_stats
            stats = get_trade_stats()
            from src.execution.paper_broker import PaperBroker
            broker = PaperBroker(initial_capital=INITIAL_CAPITAL)
            broker.restore_from_db()
            
            review = evaluate_portfolio(
                portfolio_value=broker.get_portfolio_value(),
                cash=broker.cash,
                open_positions=broker.get_open_positions(),
                closed_trades_summary={
                    "wins": stats.get("wins", 0),
                    "losses": stats.get("losses", 0),
                    "net_pnl": (broker.get_portfolio_value() - INITIAL_CAPITAL),
                    "avg_win": stats.get("avg_win_pct", 0),
                    "avg_loss": stats.get("avg_loss_pct", 0),
                },
            )
            logger.info("LLM REVIEW: %s", review.get("assessment", "no review")[:100])
        except Exception as e:
            logger.debug("LLM portfolio review skipped: %s", e)

        # Refresh stock correlation matrix
        try:
            from src.processing.correlation_graph import refresh_correlation_data
            refresh_correlation_data()
            logger.info("Correlation graph refreshed")
        except Exception as e:
            logger.warning("Correlation refresh failed: %s", e)

        from src.ml.trainer import run_weekly_retrain
        run_weekly_retrain()
        logger.info("═══ WEEKLY RETRAIN COMPLETE ═══")
    except Exception as e:
        logger.error("Weekly retrain error: %s", e, exc_info=True)


def start_scheduler(broker) -> BackgroundScheduler:
    """
    Start the APScheduler with all jobs.

    Returns:
        The scheduler instance (call .shutdown() to stop).
    """
    scheduler = BackgroundScheduler(timezone="Asia/Kolkata")

    # 1. Intraday cycle — every 5 minutes (Mon-Fri, 9:15-15:30)
    scheduler.add_job(
        _intraday_cycle,
        trigger=IntervalTrigger(minutes=INTRADAY_INTERVAL_MINUTES),
        args=[broker],
        id="intraday_cycle",
        name="5-min Intraday Cycle",
        max_instances=1,
    )

    # 2. After-hours news/data cycle — every 30 minutes
    scheduler.add_job(
        _after_hours_cycle,
        trigger=IntervalTrigger(minutes=AFTER_HOURS_INTERVAL_MINUTES),
        id="after_hours_cycle",
        name="30-min After-Hours Cycle",
        max_instances=1,
    )

    # 3. Risk check loop — every 60 seconds
    scheduler.add_job(
        _risk_check_loop,
        trigger=IntervalTrigger(seconds=RISK_CHECK_INTERVAL_SECONDS),
        args=[broker],
        id="risk_check",
        name="60s Risk Check",
        max_instances=1,
    )

    # 4. Weekly retrain — Sunday 11 PM
    scheduler.add_job(
        _weekly_retrain,
        trigger=CronTrigger(
            day_of_week=WEEKLY_RETRAIN_DAY,
            hour=WEEKLY_RETRAIN_HOUR,
        ),
        id="weekly_retrain",
        name="Weekly Model Retrain",
    )

    # 5. MiroFish analysis — 3x daily (Mon-Fri)
    #    8:30 AM  Pre-market strategy
    #    12:30 PM Midday refresh
    #    4:00 PM  Post-market with trade results
    scheduler.add_job(
        _mirofish_scheduled_analysis,
        trigger=CronTrigger(day_of_week="mon-fri", hour=8, minute=30),
        id="mirofish_premarket",
        name="MiroFish Pre-Market Analysis",
        max_instances=1,
    )
    scheduler.add_job(
        _mirofish_scheduled_analysis,
        trigger=CronTrigger(day_of_week="mon-fri", hour=12, minute=30),
        id="mirofish_midday",
        name="MiroFish Midday Analysis",
        max_instances=1,
    )
    scheduler.add_job(
        _mirofish_scheduled_analysis,
        trigger=CronTrigger(day_of_week="mon-fri", hour=16, minute=0),
        id="mirofish_postmarket",
        name="MiroFish Post-Market Analysis",
        max_instances=1,
    )

    # 6. Watchdog — self-monitoring every 10 minutes
    def _watchdog_job():
        try:
            from src.monitoring.watchdog import run_watchdog_check
            run_watchdog_check()
        except Exception as e:
            logger.error("Watchdog error: %s", e)

    scheduler.add_job(
        _watchdog_job,
        trigger=IntervalTrigger(minutes=10),
        id="watchdog",
        name="Watchdog Self-Monitor",
        max_instances=1,
    )

    scheduler.start()
    logger.info("Scheduler started with 8 jobs (4 core + 3 MiroFish + 1 Watchdog)")

    return scheduler
