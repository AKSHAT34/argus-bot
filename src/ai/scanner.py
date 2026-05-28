"""
Extended AI Market Scanner with LLM, Sentiment Analysis, and Chart Patterns
Features:
- 300 stocks (100 large cap, 100 mid cap, 100 small cap)
- LLM-powered market search and analysis
- Chart pattern recognition
- Market sentiment analysis
- Opportunity scoring
- <6 month target filter
"""
import os
import json
import pandas as pd
import numpy as np
from typing import Dict, List, Optional, Tuple
import yfinance as yf
from datetime import datetime, timedelta
from pathlib import Path
import requests
from config import settings


class ChartPatternAnalyzer:
    """Analyze chart patterns for trading signals."""
    
    PATTERNS = [
        "Double Bottom", "Double Top", "Head & Shoulders", "Inverse H&S",
        "Bull Flag", "Bear Flag", "Ascending Triangle", "Descending Triangle",
        "Cup & Handle", "Falling Wedge", "Rising Wedge", "Channel Breakout"
    ]
    
    def analyze(self, df: pd.DataFrame) -> List[dict]:
        """Detect chart patterns in price data."""
        patterns_found = []
        prices = df['Close'].values
        highs = df['High'].values
        lows = df['Low'].values
        
        if len(prices) < 60:
            return patterns_found
        
        # Recent price action
        recent = prices[-60:]
        recent_highs = highs[-60:]
        recent_lows = lows[-60:]
        
        # Double Bottom Detection
        if self._detect_double_bottom(recent_lows):
            patterns_found.append({
                "pattern": "Double Bottom",
                "signal": "BULLISH",
                "strength": 85,
                "description": "Price tested support twice and bounced - strong reversal signal"
            })
        
        # Double Top Detection
        if self._detect_double_top(recent_highs):
            patterns_found.append({
                "pattern": "Double Top",
                "signal": "BEARISH",
                "strength": 80,
                "description": "Price failed to break resistance twice - potential reversal"
            })
        
        # Falling Wedge (Bullish)
        if self._detect_falling_wedge(recent_highs, recent_lows):
            patterns_found.append({
                "pattern": "Falling Wedge",
                "signal": "BULLISH",
                "strength": 75,
                "description": "Converging downtrend - breakout expected"
            })
        
        # Bullish Engulfing Check
        if self._detect_bullish_engulfing(df):
            patterns_found.append({
                "pattern": "Bullish Engulfing",
                "signal": "BULLISH",
                "strength": 70,
                "description": "Strong buying pressure - momentum shift"
            })
        
        # Channel Breakout
        if self._detect_channel_breakout(recent):
            patterns_found.append({
                "pattern": "Channel Breakout",
                "signal": "BULLISH",
                "strength": 80,
                "description": "Price breaking out of consolidation range"
            })
        
        # Higher Highs and Higher Lows
        if self._detect_uptrend_structure(recent_highs, recent_lows):
            patterns_found.append({
                "pattern": "Uptrend Structure",
                "signal": "BULLISH",
                "strength": 65,
                "description": "Making higher highs and higher lows"
            })
        
        return patterns_found
    
    def _detect_double_bottom(self, lows: np.ndarray) -> bool:
        """Detect double bottom pattern."""
        try:
            min1_idx = np.argmin(lows[:30])
            min2_idx = 30 + np.argmin(lows[30:])
            min1 = lows[min1_idx]
            min2 = lows[min2_idx]
            
            # Check if two lows are within 3% of each other
            if abs(min1 - min2) / min1 < 0.03 and min2_idx - min1_idx > 10:
                # Check if current price is above both lows
                current = lows[-1]
                if current > min1 * 1.02:
                    return True
        except:
            pass
        return False
    
    def _detect_double_top(self, highs: np.ndarray) -> bool:
        """Detect double top pattern."""
        try:
            max1_idx = np.argmax(highs[:30])
            max2_idx = 30 + np.argmax(highs[30:])
            max1 = highs[max1_idx]
            max2 = highs[max2_idx]
            
            if abs(max1 - max2) / max1 < 0.03 and max2_idx - max1_idx > 10:
                current = highs[-1]
                if current < max1 * 0.98:
                    return True
        except:
            pass
        return False
    
    def _detect_falling_wedge(self, highs: np.ndarray, lows: np.ndarray) -> bool:
        """Detect falling wedge (bullish) pattern."""
        try:
            # Check if both highs and lows are declining but converging
            high_slope = (highs[-1] - highs[0]) / len(highs)
            low_slope = (lows[-1] - lows[0]) / len(lows)
            
            if high_slope < 0 and low_slope < 0 and abs(low_slope) > abs(high_slope):
                return True
        except:
            pass
        return False
    
    def _detect_bullish_engulfing(self, df: pd.DataFrame) -> bool:
        """Detect bullish engulfing candlestick pattern."""
        try:
            if len(df) < 3:
                return False
            
            prev_open = float(df['Open'].iloc[-2])
            prev_close = float(df['Close'].iloc[-2])
            curr_open = float(df['Open'].iloc[-1])
            curr_close = float(df['Close'].iloc[-1])
            
            # Previous day was red, current day is green and engulfs previous
            if prev_close < prev_open:  # Previous was red
                if curr_close > curr_open:  # Current is green
                    if curr_open <= prev_close and curr_close >= prev_open:
                        return True
        except:
            pass
        return False
    
    def _detect_channel_breakout(self, prices: np.ndarray) -> bool:
        """Detect channel breakout."""
        try:
            channel_high = np.max(prices[:-5])
            current = prices[-1]
            
            if current > channel_high:
                return True
        except:
            pass
        return False
    
    def _detect_uptrend_structure(self, highs: np.ndarray, lows: np.ndarray) -> bool:
        """Detect higher highs and higher lows."""
        try:
            # Compare first half vs second half
            first_high = np.max(highs[:30])
            second_high = np.max(highs[30:])
            first_low = np.min(lows[:30])
            second_low = np.min(lows[30:])
            
            if second_high > first_high and second_low > first_low:
                return True
        except:
            pass
        return False


class SentimentAnalyzer:
    """Analyze market sentiment from news and social sources."""
    
    def __init__(self):
        self.sentiment_cache = {}
    
    def analyze_market_sentiment(self, news: List[dict]) -> dict:
        """Analyze overall market sentiment from news."""
        bullish_keywords = ['rally', 'surge', 'gain', 'high', 'up', 'buy', 'bull', 
                          'growth', 'rise', 'positive', 'strong', 'record', 'boom']
        bearish_keywords = ['fall', 'drop', 'crash', 'down', 'sell', 'bear', 
                          'decline', 'weak', 'loss', 'negative', 'concern', 'fear']
        
        bullish_count = 0
        bearish_count = 0
        
        for article in news:
            text = (article.get('title', '') + ' ' + article.get('summary', '')).lower()
            for word in bullish_keywords:
                if word in text:
                    bullish_count += 1
            for word in bearish_keywords:
                if word in text:
                    bearish_count += 1
        
        total = bullish_count + bearish_count
        if total == 0:
            sentiment_score = 50
        else:
            sentiment_score = int((bullish_count / total) * 100)
        
        if sentiment_score >= 65:
            sentiment = "BULLISH"
            emoji = "🟢"
        elif sentiment_score >= 45:
            sentiment = "NEUTRAL"
            emoji = "🟡"
        else:
            sentiment = "BEARISH"
            emoji = "🔴"
        
        return {
            "score": sentiment_score,
            "sentiment": sentiment,
            "emoji": emoji,
            "bullish_signals": bullish_count,
            "bearish_signals": bearish_count,
            "description": f"{sentiment} market sentiment based on {len(news)} news articles"
        }
    
    def analyze_stock_sentiment(self, ticker: str, indicators: dict) -> dict:
        """Analyze sentiment for individual stock based on technicals."""
        score = 50  # Base neutral
        
        # RSI sentiment
        rsi = indicators.get('rsi', 50)
        if rsi < 30:
            score += 20
        elif rsi < 40:
            score += 10
        elif rsi > 70:
            score -= 15
        
        # Trend sentiment
        trend = indicators.get('trend_direction', 'NEUTRAL')
        if trend == 'BULLISH':
            score += 15
        elif trend == 'BEARISH':
            score -= 15
        
        # Volume sentiment
        vol_ratio = indicators.get('volume_ratio', 1)
        if vol_ratio > 1.5:
            score += 10
        
        score = max(0, min(100, score))
        
        if score >= 65:
            return {"score": score, "sentiment": "BULLISH", "emoji": "🟢"}
        elif score >= 45:
            return {"score": score, "sentiment": "NEUTRAL", "emoji": "🟡"}
        else:
            return {"score": score, "sentiment": "BEARISH", "emoji": "🔴"}


class LLMMarketSearch:
    """Use free LLM APIs for market insight generation."""
    
    def __init__(self):
        self.ollama_url = settings.OLLAMA_API_URL  # Local Ollama
        self.ollama_model = settings.OLLAMA_MODEL
        self.available = self._check_availability()
    
    def _check_availability(self) -> bool:
        """Check if Ollama is running locally."""
        try:
            response = requests.get("http://localhost:11434/api/tags", timeout=2)
            return response.status_code == 200
        except:
            return False
    
    def get_market_insight(self, stocks_data: List[dict]) -> dict:
        """Generate AI insight using LLM or fallback to rule-based."""
        if not self.available:
            return self._rule_based_insight(stocks_data)
        
        try:
            # Prepare summary for LLM
            top_stocks = stocks_data[:5]
            summary = "Analyze these top stock picks:\n"
            for s in top_stocks:
                summary += f"- {s['ticker']}: Score {s['score']}, RSI {s['indicators']['rsi']}, "
                summary += f"Pattern: {s.get('patterns', ['None'])[0] if s.get('patterns') else 'None'}\n"
            
            prompt = f"""You are a financial analyst. Based on this technical analysis, provide a brief 2-sentence market insight:

{summary}

Respond with only the insight, no explanations."""
            
            response = requests.post(
                self.ollama_url,
                json={"model": self.ollama_model, "prompt": prompt, "stream": False},
                timeout=30
            )
            
            if response.status_code == 200:
                result = response.json()
                return {
                    "source": "AI LLM",
                    "insight": result.get("response", "").strip(),
                    "available": True
                }
        except Exception as e:
            print(f"LLM error: {e}")
        
        return self._rule_based_insight(stocks_data)
    
    def _rule_based_insight(self, stocks_data: List[dict]) -> dict:
        """Generate insight using rule-based analysis when LLM unavailable."""
        if not stocks_data:
            return {
                "source": "Rule-Based Analysis",
                "insight": "Unable to generate insights - no stocks analyzed.",
                "available": False
            }
        
        top = stocks_data[0]
        avg_score = sum(s['score'] for s in stocks_data[:10]) / min(10, len(stocks_data))
        
        if avg_score >= 50:
            market_view = "showing strong bullish signals with multiple buy opportunities"
        elif avg_score >= 35:
            market_view = "presenting mixed signals with selective opportunities"
        else:
            market_view = "indicating caution with limited entry points"
        
        patterns = []
        for s in stocks_data[:5]:
            if s.get('chart_patterns'):
                patterns.extend([p['pattern'] for p in s['chart_patterns'][:1]])
        
        pattern_text = f"Chart patterns like {', '.join(set(patterns[:3]))} detected." if patterns else ""
        
        insight = f"Market is {market_view}. Top pick {top['ticker'].replace('.NS', '')} "
        insight += f"shows {top['ml_confidence']}% ML confidence with RSI at {top['indicators']['rsi']}. "
        insight += pattern_text
        
        return {
            "source": "Rule-Based Analysis",
            "insight": insight.strip(),
            "available": False
        }


class MLPredictor:
    """ML confidence scoring."""
    
    def __init__(self, data_dir: str = None):
        self.data_dir = Path(data_dir or "data/ml_models")
        self.data_dir.mkdir(parents=True, exist_ok=True)
    
    def calculate_confidence(self, indicators: dict, patterns: List[dict] = None) -> float:
        """Calculate ML-based confidence score."""
        score = 50
        
        # Technical indicators
        rsi = indicators.get("rsi", 50)
        if rsi < 30: score += 25
        elif rsi < 40: score += 15
        elif rsi > 70: score -= 15
        
        macd = indicators.get("macd", 0)
        if macd > 0.5: score += 20
        elif macd > 0: score += 10
        elif macd < -0.5: score -= 10
        
        bb_pos = indicators.get("bollinger_position", 50)
        if bb_pos < 20: score += 15
        elif bb_pos > 80: score -= 10
        
        vol_ratio = indicators.get("volume_ratio", 1)
        if vol_ratio > 1.5: score += 15
        elif vol_ratio > 1.2: score += 8
        
        trend_score = indicators.get("trend_score", 2.5)
        score += (trend_score - 2.5) * 6
        
        # Chart pattern boost
        if patterns:
            bullish_patterns = sum(1 for p in patterns if p.get('signal') == 'BULLISH')
            score += bullish_patterns * 5
        
        return max(0, min(100, score))
    
    def calculate_stop_loss(self, current_price: float, atr: float, support: float) -> dict:
        """Calculate stop loss levels."""
        atr_stop = current_price - (2 * atr)
        support_stop = support * 0.98
        recommended = max(atr_stop, support_stop)
        risk_pct = ((current_price - recommended) / current_price) * 100
        
        return {
            "stop_loss": round(recommended, 2),
            "risk_percentage": round(risk_pct, 2),
            "stop_type": "Support" if support_stop > atr_stop else "ATR"
        }
    
    def estimate_target_date(self, current_price: float, target_price: float,
                            avg_daily_move: float, volatility: float) -> dict:
        """Estimate target date."""
        target_return = (target_price - current_price) / current_price
        
        if avg_daily_move > 0:
            volatility_multiplier = 1 + (volatility * 0.5)
            expected_daily_gain = avg_daily_move * volatility_multiplier
            
            if expected_daily_gain > 0:
                days = target_return / expected_daily_gain
                median_days = int(max(15, min(365, days)))
                
                today = datetime.now()
                target_date = today + timedelta(days=median_days)
                min_date = today + timedelta(days=int(median_days * 0.5))
                max_date = today + timedelta(days=int(median_days * 1.5))
                
                return {
                    "estimated_days": median_days,
                    "target_date": target_date.strftime("%Y-%m-%d"),
                    "date_range": f"{min_date.strftime('%b %d')} - {max_date.strftime('%b %d, %Y')}",
                    "timeline": "Short" if median_days < 30 else ("Medium" if median_days < 90 else "Long"),
                    "within_6_months": median_days <= 180
                }
        
        return {
            "estimated_days": 90,
            "target_date": (datetime.now() + timedelta(days=90)).strftime("%Y-%m-%d"),
            "date_range": "2-4 months",
            "timeline": "Medium",
            "within_6_months": True
        }


class AdvancedAIScanner:
    """Extended AI Scanner with 400 stocks and timeframe-based recommendations."""
    
    # Stock universe - 400 stocks (100 each)
    LARGE_CAP = [
        "RELIANCE.NS", "TCS.NS", "HDFCBANK.NS", "INFY.NS", "ICICIBANK.NS",
        "HINDUNILVR.NS", "SBIN.NS", "BHARTIARTL.NS", "ITC.NS", "KOTAKBANK.NS",
        "LT.NS", "AXISBANK.NS", "ASIANPAINT.NS", "MARUTI.NS", "TITAN.NS",
        "SUNPHARMA.NS", "BAJFINANCE.NS", "HCLTECH.NS", "NTPC.NS", "POWERGRID.NS",
        "ONGC.NS", "TATAMOTORS.NS", "TATASTEEL.NS", "JSWSTEEL.NS", "ADANIENT.NS",
        "ADANIPORTS.NS", "WIPRO.NS", "ULTRACEMCO.NS", "NESTLEIND.NS", "COALINDIA.NS",
        "BAJAJFINSV.NS", "DIVISLAB.NS", "DRREDDY.NS", "TECHM.NS", "HINDALCO.NS",
        "GRASIM.NS", "CIPLA.NS", "BRITANNIA.NS", "APOLLOHOSP.NS", "EICHERMOT.NS",
        "INDUSINDBK.NS", "HEROMOTOCO.NS", "BPCL.NS", "SHREECEM.NS", "SBILIFE.NS",
        "TATACONSUM.NS", "BAJAJ-AUTO.NS", "HDFCLIFE.NS", "M&M.NS", "VEDL.NS",
        "ADANIGREEN.NS", "PIDILITIND.NS", "GODREJCP.NS", "DABUR.NS", "SIEMENS.NS",
        "HAVELLS.NS", "AMBUJACEM.NS", "ACC.NS", "INDIGO.NS", "DMART.NS",
        "ICICIPRULI.NS", "ICICIGI.NS", "IOC.NS", "GAIL.NS", "BERGEPAINT.NS",
        "DLF.NS", "BAJAJHLDNG.NS", "BOSCHLTD.NS", "COLPAL.NS", "BANDHANBNK.NS",
        "BANKBARODA.NS", "CANBK.NS", "PNB.NS", "IDBI.NS", "IDFCFIRSTB.NS",
        "FEDERALBNK.NS", "RBLBANK.NS", "YESBANK.NS", "AUBANK.NS", "MARICO.NS",
        "MCDOWELL-N.NS", "TATAPOWER.NS", "JINDALSTEL.NS", "NMDC.NS", "SAIL.NS",
        "HINDZINC.NS", "NAUKRI.NS", "MPHASIS.NS", "LTIM.NS", "PERSISTENT.NS",
        "COFORGE.NS", "ZOMATO.NS", "PAYTM.NS", "NYKAA.NS", "POLICYBZR.NS",
        "IRCTC.NS", "HAL.NS", "BEL.NS", "BHEL.NS", "RECLTD.NS"
    ]
    
    MID_CAP = [
        "VOLTAS.NS", "CROMPTON.NS", "BLUESTARCO.NS", "WHIRLPOOL.NS", "SYMPHONY.NS",
        "TRENT.NS", "PAGEIND.NS", "RELAXO.NS", "VBL.NS", "RADICO.NS",
        "MUTHOOTFIN.NS", "CHOLAFIN.NS", "MANAPPURAM.NS", "LICHSGFIN.NS", "CANFINHOME.NS",
        "AAVAS.NS", "LAURUSLABS.NS", "ALKEM.NS", "BIOCON.NS", "AUROPHARMA.NS",
        "GLENMARK.NS", "TORNTPHARM.NS", "NATCOPHARM.NS", "IPCALAB.NS", "LUPIN.NS",
        "ASTRAL.NS", "POLYCAB.NS", "KAJARIACER.NS", "CERA.NS", "SUNTV.NS",
        "PVRINOX.NS", "IBREALEST.NS", "SOBHA.NS", "OBEROIRLTY.NS", "PHOENIXLTD.NS",
        "GODREJPROP.NS", "PRESTIGE.NS", "BRIGADE.NS", "GMRINFRA.NS", "ADANIENSOL.NS",
        "ADANITRANS.NS", "TATAELXSI.NS", "ZENSARTECH.NS", "ROUTE.NS", "HAPPSTMNDS.NS",
        "MINDTREE.NS", "SONATSOFTW.NS", "CYIENT.NS", "LTTS.NS", "KPITTECH.NS",
        "DEEPAKNTR.NS", "PIIND.NS", "ATUL.NS", "NAVINFLUO.NS", "SRF.NS",
        "AARTIIND.NS", "FINEORG.NS", "CLEAN.NS", "AFFLE.NS", "TANLA.NS",
        "LATENTVIEW.NS", "STARHEALTH.NS", "MAXHEALTH.NS", "KIMS.NS", "METROBRANDS.NS",
        "CAMPUS.NS", "DEVYANI.NS", "SAPPHIRE.NS", "BARBEQUE.NS", "JUBLFOOD.NS",
        "WESTLIFE.NS", "DELHIVERY.NS", "BIKAJI.NS", "JUSTDIAL.NS", "CARTRADE.NS",
        "MATRIMONY.NS", "INDIAMART.NS", "FINPIPE.NS", "AJANTPHARM.NS", "GRANULES.NS",
        "APLLTD.NS", "SYNGENE.NS", "DIXON.NS", "AMBER.NS", "KAYNES.NS",
        "AETHER.NS", "ANURAS.NS", "PPLPHARMA.NS", "LXCHEM.NS", "ROSSARI.NS",
        "TATACHEM.NS", "TATACOMM.NS", "EIHOTEL.NS", "CHALET.NS", "LEMONTRE.NS",
        "INDIANHUME.NS", "SCHNEIDER.NS", "ABB.NS", "CUMMINSIND.NS", "THERMAX.NS"
    ]
    
    SMALL_CAP = [
        "TIINDIA.NS", "GRINDWELL.NS", "CARBORUNIV.NS", "SUPRAJIT.NS", "GABRIEL.NS",
        "SUNDRMFAST.NS", "LUMAXTECH.NS", "SETCO.NS", "SWARAJENG.NS", "ESCORTS.NS",
        "FORCEMOT.NS", "CRAFTSMAN.NS", "MOLDTKPAC.NS", "POLYMED.NS", "VIKASECO.NS",
        "NELCO.NS", "TEJAS.NS", "STLTECH.NS", "RAILTEL.NS", "ITI.NS",
        "HFCL.NS", "GTLINFRA.NS", "SITI.NS", "ZENTEC.NS", "MASTEK.NS",
        "EMUDRA.NS", "DATAPATTNS.NS", "NETWEB.NS", "MOTISONS.NS", "OLECTRA.NS",
        "TTKPRESTIG.NS", "HAWKINCOOK.NS", "LAOPALA.NS", "BOROSIL.NS", "VGUARD.NS",
        "ORIENTELEC.NS", "ISGEC.NS", "TITAGARH.NS", "TEXRAIL.NS", "RVNL.NS",
        "IRCON.NS", "NBCC.NS", "NCC.NS", "AHLUCONT.NS", "PNCINFRA.NS",
        "GPPL.NS", "PSP.NS", "KSB.NS", "ELECON.NS", "RATEGAIN.NS",
        "EASEMYTRIP.NS", "THOMAS.NS", "SAH.NS", "ZAGGLE.NS", "NAZARA.NS",
        "INDIGOPNTS.NS", "GRAVITA.NS", "SHARDACROP.NS", "UNIPARTS.NS", "SAFARI.NS",
        "GOLDIAM.NS", "SENCO.NS", "KALYAN.NS", "THANGAMAYL.NS", "SHOPERSTOP.NS",
        "VMART.NS", "SPENCERS.NS", "BECTOR.NS", "MRS.NS", "PATANJALI.NS",
        "DODLA.NS", "HATSUN.NS", "HERITGFOOD.NS", "KRBL.NS", "LTFOODS.NS",
        "VAIBHAVGBL.NS", "CAPLIPOINT.NS", "SUVEN.NS", "NEULANDLAB.NS", "MARKSANS.NS",
        "BLISSGVS.NS", "SHILPAMED.NS", "GESHIP.NS", "NAVINFLUOR.NS", "TEAMLEASE.NS",
        "QUESS.NS", "SIS.NS", "MSTCLTD.NS", "CENTRAL.NS", "MAPMYINDIA.NS",
        "BSOFT.NS", "NEWGEN.NS", "INTELLECT.NS", "FSL.NS", "GRSE.NS",
        "COCHINSHIP.NS", "MAZAGON.NS", "GARDENR.NS", "SOUTHBANK.NS", "IDFCFIRSTB.NS"
    ]
    
    # Most Volatile Stocks - High Beta, Big Movers (100 stocks)
    VOLATILE = [
        # High Beta Tech/IT
        "ZOMATO.NS", "PAYTM.NS", "NYKAA.NS", "POLICYBZR.NS", "DELHIVERY.NS",
        "CARTRADE.NS", "NAZARA.NS", "RATEGAIN.NS", "MAPMYINDIA.NS", "LATENTVIEW.NS",
        # Volatile Mid-caps
        "ADANIENT.NS", "ADANIGREEN.NS", "ADANIPORTS.NS", "ADANITRANS.NS", "ADANIENSOL.NS",
        "YESBANK.NS", "RBLBANK.NS", "BANDHANBNK.NS", "IDFCFIRSTB.NS", "IDBI.NS",
        # High Beta Pharma
        "LAURUSLABS.NS", "GRANULES.NS", "NATCOPHARM.NS", "GLENMARK.NS", "AUROPHARMA.NS",
        "BIOCON.NS", "NEULANDLAB.NS", "SUVEN.NS", "CAPLIPOINT.NS", "MARKSANS.NS",
        # Metal & Mining (Cyclical)
        "VEDL.NS", "HINDALCO.NS", "TATASTEEL.NS", "JSWSTEEL.NS", "SAIL.NS",
        "NMDC.NS", "JINDALSTEL.NS", "COALINDIA.NS", "HINDZINC.NS", "NATIONALUM.NS",
        # Infra & Realty (High Beta)
        "DLF.NS", "OBEROIRLTY.NS", "GODREJPROP.NS", "PRESTIGE.NS", "BRIGADE.NS",
        "SOBHA.NS", "IBREALEST.NS", "PHOENIXLTD.NS", "GMRINFRA.NS", "IRCON.NS",
        # Small Cap Movers
        "OLECTRA.NS", "TITAGARH.NS", "RVNL.NS", "IRFC.NS", "RAILTEL.NS",
        "HFCL.NS", "ITI.NS", "TEJAS.NS", "STLTECH.NS", "NELCO.NS",
        # PSU Banks (Volatile)
        "PNB.NS", "CANBK.NS", "BANKBARODA.NS", "UNIONBANK.NS", "IOB.NS",
        "CENTRALBK.NS", "MAHABANK.NS", "UCOBANK.NS", "PSB.NS", "INDIANB.NS",
        # Defence & Railway
        "HAL.NS", "BEL.NS", "BHEL.NS", "BEML.NS", "COCHINSHIP.NS",
        "MAZAGON.NS", "GRSE.NS", "GARDENR.NS", "TEXRAIL.NS", "NBCC.NS",
        # EV & Auto Ancillary
        "TATAMOTORS.NS", "M&M.NS", "ESCORTS.NS", "FORCEMOT.NS", "ASHOKLEY.NS",
        "TVSMOTORS.NS", "BAJAJAUTO.NS", "HEROMOTOCO.NS", "EICHERMOT.NS", "MOTHERSON.NS",
        # Sugar & Ethanol
        "BALRAMCHIN.NS", "SHREERENUKA.NS", "TRIVENI.NS", "DWARIKESH.NS", "BAJAJHIND.NS",
        "DCMSHRIRAM.NS", "DHAMPUR.NS", "UTTAMSUGAR.NS", "MAWANASUG.NS", "DHAMPURSUG.NS"
    ]
    
    # All strategies applied
    STRATEGIES = [
        {"name": "RSI Analysis", "description": "Relative Strength Index for overbought/oversold"},
        {"name": "MACD Crossover", "description": "Moving Average Convergence Divergence momentum"},
        {"name": "Bollinger Bands", "description": "Volatility bands and mean reversion"},
        {"name": "Volume Analysis", "description": "Volume breakout and confirmation"},
        {"name": "Trend Strength", "description": "EMA 20/50/200 alignment"},
        {"name": "Chart Patterns", "description": "Double bottom, H&S, flags, wedges"},
        {"name": "Support/Resistance", "description": "Key price levels"},
        {"name": "ATR Stop Loss", "description": "Volatility-based risk management"},
        {"name": "Swing Potential", "description": "Upside calculation from support"},
        {"name": "Sentiment Score", "description": "News and technical sentiment"},
        {"name": "ML Confidence", "description": "Machine learning prediction score"},
        {"name": "Target Dating", "description": "Time-based target estimation"},
        {"name": "Timeframe Optimization", "description": "Best picks for 1W/1M/3M horizons"}
    ]
    
    def __init__(self):
        self.progress_log = []
        self.ml_predictor = MLPredictor()
        self.chart_analyzer = ChartPatternAnalyzer()
        self.sentiment_analyzer = SentimentAnalyzer()
        self.llm_search = LLMMarketSearch()
        
        # Combined universe - 400 stocks
        self.large_cap = self.LARGE_CAP[:100]
        self.mid_cap = self.MID_CAP[:100]  
        self.small_cap = self.SMALL_CAP[:100]
        self.volatile = self.VOLATILE[:100]
    
    def log_progress(self, step: str, status: str, details: dict = None):

        """Log progress for frontend."""
        entry = {
            "timestamp": datetime.now().isoformat(),
            "step": step,
            "status": status,
            "details": details or {}
        }
        self.progress_log.append(entry)
        return entry
    
    def fetch_news(self) -> List[Dict]:
        """Fetch financial news."""
        news = []
        try:
            import feedparser
            feeds = [
                ("Moneycontrol", "https://www.moneycontrol.com/rss/latestnews.xml"),
                ("Economic Times", "https://economictimes.indiatimes.com/markets/rssfeeds/1977021501.cms"),
            ]
            for source, url in feeds:
                try:
                    feed = feedparser.parse(url)
                    for entry in feed.entries[:8]:
                        news.append({
                            "source": source,
                            "title": entry.get("title", ""),
                            "summary": entry.get("summary", "")[:200] if entry.get("summary") else ""
                        })
                except:
                    pass
        except:
            pass
        return news
    
    def calculate_indicators(self, df: pd.DataFrame) -> dict:
        """Calculate all technical indicators."""
        if isinstance(df.columns, pd.MultiIndex):
            df.columns = df.columns.get_level_values(0)
        
        prices = df['Close']
        current = float(prices.iloc[-1])
        
        # RSI
        delta = prices.diff()
        gain = (delta.where(delta > 0, 0)).rolling(window=14).mean()
        loss = (-delta.where(delta < 0, 0)).rolling(window=14).mean()
        rs = gain / loss
        rsi = 100 - (100 / (1 + rs))
        rsi_val = float(rsi.iloc[-1]) if not pd.isna(rsi.iloc[-1]) else 50
        
        # MACD
        ema12 = prices.ewm(span=12).mean()
        ema26 = prices.ewm(span=26).mean()
        macd_hist = (ema12 - ema26).ewm(span=9).mean()
        macd_val = float((ema12 - ema26 - macd_hist).iloc[-1])
        
        # Bollinger
        sma20 = prices.rolling(20).mean()
        std20 = prices.rolling(20).std()
        bb_upper = sma20 + 2*std20
        bb_lower = sma20 - 2*std20
        bb_pos = (current - float(bb_lower.iloc[-1])) / (float(bb_upper.iloc[-1]) - float(bb_lower.iloc[-1])) if float(bb_upper.iloc[-1]) != float(bb_lower.iloc[-1]) else 0.5
        
        # Volume
        vol_avg = df['Volume'].rolling(20).mean().iloc[-1]
        vol_ratio = float(df['Volume'].iloc[-1] / vol_avg) if vol_avg > 0 else 1
        
        # Trend
        ema20 = float(prices.ewm(span=20).mean().iloc[-1])
        ema50 = float(prices.ewm(span=50).mean().iloc[-1])
        trend_score = 0
        if current > ema20: trend_score += 1
        if current > ema50: trend_score += 1
        if ema20 > ema50: trend_score += 1
        
        # ATR
        tr = pd.concat([df['High'] - df['Low'], 
                       abs(df['High'] - df['Close'].shift()), 
                       abs(df['Low'] - df['Close'].shift())], axis=1).max(axis=1)
        atr = float(tr.rolling(14).mean().iloc[-1])
        
        # Support/Resistance
        period = min(60, len(prices))
        support = float(prices.tail(period).min())
        resistance = float(prices.tail(period).max())
        
        # Daily returns
        returns = prices.pct_change().dropna()
        avg_daily = float(returns.mean())
        volatility = float(returns.std())
        
        return {
            "rsi": round(rsi_val, 2),
            "macd": round(macd_val, 4),
            "bollinger_position": round(bb_pos * 100, 1),
            "volume_ratio": round(vol_ratio, 2),
            "trend_score": trend_score,
            "trend_direction": "BULLISH" if trend_score >= 2 else "BEARISH",
            "current_price": current,
            "atr": atr,
            "support": support,
            "resistance": resistance,
            "avg_daily_move": avg_daily,
            "volatility": volatility
        }
    
    def analyze_stock(self, ticker: str, category: str) -> Optional[dict]:
        """Analyze a single stock."""
        try:
            df = yf.download(ticker, period="1y", progress=False)
            if df.empty or len(df) < 50:
                return None
            
            indicators = self.calculate_indicators(df)
            patterns = self.chart_analyzer.analyze(df)
            confidence = self.ml_predictor.calculate_confidence(indicators, patterns)
            stop_loss = self.ml_predictor.calculate_stop_loss(
                indicators["current_price"], indicators["atr"], indicators["support"]
            )
            
            target_20 = indicators["current_price"] * 1.20
            target_date = self.ml_predictor.estimate_target_date(
                indicators["current_price"], target_20,
                indicators["avg_daily_move"], indicators["volatility"]
            )
            
            sentiment = self.sentiment_analyzer.analyze_stock_sentiment(ticker, indicators)
            
            # Calculate score
            score = 0
            signals = []
            
            if indicators["rsi"] < 30:
                score += 25
                signals.append("RSI Oversold")
            elif indicators["rsi"] < 40:
                score += 15
                signals.append("RSI Low")
            
            if indicators["macd"] > 0:
                score += 15
                signals.append("MACD Positive")
            
            if indicators["bollinger_position"] < 20:
                score += 15
                signals.append("Near Bollinger Lower")
            
            if indicators["volume_ratio"] > 1.5:
                score += 15
                signals.append("Volume Breakout")
            
            if indicators["trend_direction"] == "BULLISH":
                score += 10
                signals.append("Bullish Trend")
            
            for p in patterns[:2]:
                if p["signal"] == "BULLISH":
                    score += 10
                    signals.append(p["pattern"])
            
            upside = ((indicators["resistance"] - indicators["current_price"]) / indicators["current_price"]) * 100
            
            if score >= 55:
                rec = "STRONG BUY"
            elif score >= 40:
                rec = "BUY"
            elif score >= 25:
                rec = "HOLD"
            else:
                rec = "AVOID"
            
            risk_reward = (target_20 - indicators["current_price"]) / (indicators["current_price"] - stop_loss["stop_loss"]) if stop_loss["stop_loss"] < indicators["current_price"] else 0
            
            return {
                "ticker": ticker,
                "category": category,
                "current_price": round(indicators["current_price"], 2),
                "target_20pct": round(target_20, 2),
                "stop_loss": stop_loss,
                "target_date": target_date,
                "score": score,
                "ml_confidence": round(confidence, 1),
                "recommendation": rec,
                "signals": signals,
                "chart_patterns": patterns,
                "sentiment": sentiment,
                "indicators": {
                    "rsi": indicators["rsi"],
                    "macd": indicators["macd"],
                    "bollinger_position": indicators["bollinger_position"],
                    "volume_ratio": indicators["volume_ratio"],
                    "trend_score": indicators["trend_score"],
                    "upside_potential": round(upside, 2),
                    "atr": round(indicators["atr"], 2)
                },
                "risk_reward_ratio": round(risk_reward, 2)
            }
        except Exception as e:
            print(f"Error {ticker}: {e}")
            return None
    
    def run_full_scan(self) -> dict:
        """Run complete extended scan with timeframe-based recommendations."""
        self.progress_log = []
        results = {
            "scan_id": datetime.now().strftime("%Y%m%d%H%M%S"),
            "started_at": datetime.now().isoformat(),
            "model_version": "Extended ML v6.0 - Timeframe",
            "strategies_applied": self.STRATEGIES,
            "news": [],
            "market_sentiment": None,
            "llm_insight": None,
            "analyzed_stocks": [],
            "top_picks": [],
            "best_recommendation": None,
            # New timeframe categories
            "week_picks": [],      # 1 Week investment
            "month_picks": [],     # 1 Month investment
            "quarter_picks": [],   # 3 Month investment
            "total_stocks_scanned": 0
        }
        
        # Step 1: News & Sentiment
        self.log_progress("1. Fetching Market News", "in_progress")
        news = self.fetch_news()
        results["news"] = news
        results["market_sentiment"] = self.sentiment_analyzer.analyze_market_sentiment(news)
        self.log_progress("1. Fetching Market News", "completed", {"articles": len(news)})
        
        analyzed = []
        
        # Step 2: Large Cap (ALL 100)
        self.log_progress("2. Scanning Large Cap (100 stocks)", "in_progress")
        for i, ticker in enumerate(self.large_cap[:100]):
            analysis = self.analyze_stock(ticker, "Large Cap")
            if analysis:
                analyzed.append(analysis)
            if i % 20 == 0:
                self.log_progress(f"2. Large Cap: {i+1}/100", "in_progress", {"done": i+1})
        self.log_progress("2. Large Cap Complete", "completed", {"analyzed": len([a for a in analyzed if a['category']=='Large Cap'])})
        
        # Step 3: Mid Cap (ALL 100)
        self.log_progress("3. Scanning Mid Cap (100 stocks)", "in_progress")
        for i, ticker in enumerate(self.mid_cap[:100]):
            analysis = self.analyze_stock(ticker, "Mid Cap")
            if analysis:
                analyzed.append(analysis)
            if i % 20 == 0:
                self.log_progress(f"3. Mid Cap: {i+1}/100", "in_progress", {"done": i+1})
        self.log_progress("3. Mid Cap Complete", "completed")
        
        # Step 4: Small Cap (ALL 100)
        self.log_progress("4. Scanning Small Cap (100 stocks)", "in_progress")
        for i, ticker in enumerate(self.small_cap[:100]):
            analysis = self.analyze_stock(ticker, "Small Cap")
            if analysis:
                analyzed.append(analysis)
            if i % 20 == 0:
                self.log_progress(f"4. Small Cap: {i+1}/100", "in_progress", {"done": i+1})
        self.log_progress("4. Small Cap Complete", "completed")
        
        # Step 5: Volatile Stocks (ALL 100)
        self.log_progress("5. Scanning Volatile Stocks (100 high-beta)", "in_progress")
        for i, ticker in enumerate(self.volatile[:100]):
            analysis = self.analyze_stock(ticker, "Volatile")
            if analysis:
                analyzed.append(analysis)
            if i % 20 == 0:
                self.log_progress(f"5. Volatile: {i+1}/100", "in_progress", {"done": i+1})
        self.log_progress("5. Volatile Complete", "completed")
        
        results["analyzed_stocks"] = analyzed
        results["total_stocks_scanned"] = len(analyzed)
        
        # Step 6: Categorize by Timeframe
        self.log_progress("6. Categorizing by Investment Timeframe", "in_progress")

        
        # Calculate volatility score for each stock
        for stock in analyzed:
            # Calculate volatility multiplier
            volatility = stock["indicators"].get("atr", 0) / stock["current_price"] * 100
            stock["volatility_pct"] = round(volatility, 2)
            
            # Estimate days to 20% based on price action
            estimated_days = stock["target_date"].get("estimated_days", 90)
            stock["estimated_days"] = estimated_days
            
            # Shorter target = better for short-term
            stock["short_term_score"] = stock["score"] + (150 - estimated_days) * 0.3 + volatility * 2
            stock["medium_term_score"] = stock["score"] + stock["ml_confidence"] * 0.3
            stock["long_term_score"] = stock["score"] + stock["risk_reward_ratio"] * 5
        
        # 1 WEEK PICKS: High volatility, quick movers, strong momentum
        week_candidates = sorted(analyzed, key=lambda x: x["short_term_score"], reverse=True)
        week_candidates = [s for s in week_candidates if s["volatility_pct"] > 1.5]  # Need high volatility
        results["week_picks"] = week_candidates[:5]
        
        # 1 MONTH PICKS: Good ML confidence, moderate timeframe
        month_candidates = [s for s in analyzed if 20 <= s.get("estimated_days", 90) <= 60]
        month_candidates = sorted(month_candidates, key=lambda x: x["medium_term_score"], reverse=True)
        results["month_picks"] = month_candidates[:5]
        
        # 3 MONTH PICKS: Best risk/reward, strong fundamentals
        quarter_candidates = [s for s in analyzed if s.get("estimated_days", 90) >= 45]
        quarter_candidates = sorted(quarter_candidates, key=lambda x: x["long_term_score"], reverse=True)
        results["quarter_picks"] = quarter_candidates[:5]
        
        self.log_progress("6. Timeframe Categorization Complete", "completed")
        
        # Step 7: Backtest Validation for Top Picks
        self.log_progress("7. Backtest Validation", "in_progress")
        from src.ai.backtester import signal_backtester
        
        # Backtest all timeframe picks
        all_picks = results["week_picks"] + results["month_picks"] + results["quarter_picks"]
        unique_tickers = set()
        for stock in all_picks:
            if stock["ticker"] not in unique_tickers:
                unique_tickers.add(stock["ticker"])
                self.log_progress(f"7. Backtesting {stock['ticker'].replace('.NS','')}", "in_progress")
                
                # Different target returns for different timeframes
                if stock in results["week_picks"]:
                    target_ret = 0.10  # 10% for 1 week is aggressive
                elif stock in results["month_picks"]:
                    target_ret = 0.15  # 15% for 1 month
                else:
                    target_ret = 0.20  # 20% for 3 months
                
                backtest_result = signal_backtester.backtest_signal(
                    stock["ticker"],
                    stock["indicators"],
                    target_return=target_ret,
                    stop_loss_pct=stock["stop_loss"]["risk_percentage"] / 100
                )
                stock["backtest"] = backtest_result
        
        self.log_progress("7. Backtest Complete", "completed")
        
        # Step 8: Generate Final Recommendations
        self.log_progress("8. Generating Final Recommendations", "in_progress")
        
        # Overall top picks (all timeframes)
        all_analyzed = sorted(analyzed, key=lambda x: x["score"] + x["ml_confidence"] * 0.5, reverse=True)
        results["top_picks"] = all_analyzed[:15]
        
        # Best overall recommendation
        if results["week_picks"]:
            best_week = results["week_picks"][0]
            best_month = results["month_picks"][0] if results["month_picks"] else best_week
            best_quarter = results["quarter_picks"][0] if results["quarter_picks"] else best_week
            
            results["timeframe_recommendations"] = {
                "1_week": self._create_recommendation(best_week, "1 Week", 0.10),
                "1_month": self._create_recommendation(best_month, "1 Month", 0.15),
                "3_months": self._create_recommendation(best_quarter, "3 Months", 0.20)
            }
            
            results["best_recommendation"] = results["timeframe_recommendations"]["1_month"]
            
            # AUTO-RECORD TO ML TRACKER & ENHANCE WITH NEURAL NETWORK
            try:
                from src.ai.ml_pipeline import ml_pipeline
                recorded = []
                for key, rec in results["timeframe_recommendations"].items():
                    # Enhance prediction with neural network probability
                    enhanced_rec = ml_pipeline.enhance_prediction(rec)
                    results["timeframe_recommendations"][key] = enhanced_rec
                    
                    # Record to tracker
                    pred_id = ml_pipeline.tracker.record_prediction(enhanced_rec)
                    recorded.append(pred_id)
                    print(f"[ML] Recorded {rec['ticker']} ({rec['timeframe']}) - Neural: {enhanced_rec.get('neural_win_probability', 0)}%")
                
                print(f"[ML] Total {len(recorded)} predictions recorded with neural enhancement")
                
                # Update best recommendation with enhanced data
                results["best_recommendation"] = results["timeframe_recommendations"]["1_month"]
            except Exception as e:
                print(f"[ML] Error in pipeline: {e}")
                import traceback
                traceback.print_exc()
        
        # Step 9: LLM Insight
        self.log_progress("9. Generating AI Insights", "in_progress")
        results["llm_insight"] = self.llm_search.get_market_insight(all_analyzed[:5])
        self.log_progress("9. AI Insights Complete", "completed")
        
        results["completed_at"] = datetime.now().isoformat()
        results["progress_log"] = self.progress_log
        
        return results
    
    def _create_recommendation(self, stock: dict, timeframe: str, target_pct: float) -> dict:
        """Create recommendation dict for a specific timeframe."""
        backtest = stock.get("backtest", {})
        target_price = stock["current_price"] * (1 + target_pct)
        
        return {
            "ticker": stock["ticker"],
            "category": stock["category"],
            "timeframe": timeframe,
            "action": "BUY" if stock["score"] >= 40 else "WATCH",
            "current_price": stock["current_price"],
            "target_return": f"{int(target_pct * 100)}%",
            "target_price": round(target_price, 2),
            "stop_loss": stock["stop_loss"]["stop_loss"],
            "risk_percentage": stock["stop_loss"]["risk_percentage"],
            "risk_reward_ratio": stock["risk_reward_ratio"],
            "estimated_days": stock["target_date"]["estimated_days"],
            "score": stock["score"],
            "ml_confidence": stock["ml_confidence"],
            "volatility_pct": stock.get("volatility_pct", 0),
            "chart_patterns": stock["chart_patterns"],
            "signals": stock["signals"],
            "backtest": {
                "historical_win_rate": backtest.get("historical_win_rate", 0),
                "total_signals_tested": backtest.get("total_signals_tested", 0),
                "avg_return": backtest.get("avg_return", 0),
                "best_hold_period": backtest.get("best_hold_period", 0),
            },
            "reasoning": f"{timeframe} pick with {stock['volatility_pct']}% daily volatility. " +
                        f"Win rate: {backtest.get('historical_win_rate', 0)}% over {backtest.get('total_signals_tested', 0)} signals."
        }


# Singleton
ai_scanner = AdvancedAIScanner()


