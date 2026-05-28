"""
Telegram Alerts — Send notifications when confidence > 0.80.
"""
import logging
from typing import Optional

from config.settings import TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID

logger = logging.getLogger("dashboard.alerts")


async def send_telegram_alert(message: str) -> bool:
    """Send a message via Telegram bot."""
    if not TELEGRAM_BOT_TOKEN or not TELEGRAM_CHAT_ID:
        logger.debug("Telegram not configured — skipping alert")
        return False

    try:
        from telegram import Bot
        bot = Bot(token=TELEGRAM_BOT_TOKEN)
        await bot.send_message(
            chat_id=TELEGRAM_CHAT_ID,
            text=message,
            parse_mode="Markdown",
        )
        logger.info("Telegram alert sent: %s", message[:50])
        return True
    except ImportError:
        logger.debug("python-telegram-bot not installed")
        return False
    except Exception as e:
        logger.warning("Telegram send failed: %s", e)
        return False


def format_signal_alert(
    ticker: str,
    action: str,
    confidence: float,
    signal_type: str,
    entry_price: float = 0,
    stop_price: float = 0,
    target_price: float = 0,
) -> str:
    """Format a trade signal as a Telegram message."""
    emoji = "🟢" if action in ("BUY", "ADD") else "🔴"

    msg = (
        f"{emoji} *{action} Signal — {ticker}*\n"
        f"━━━━━━━━━━━━━━━━\n"
        f"📊 Confidence: *{confidence:.0%}*\n"
        f"🏷 Type: {signal_type}\n"
    )

    if entry_price:
        msg += f"💰 Entry: ₹{entry_price:,.2f}\n"
    if stop_price:
        msg += f"🛑 Stop: ₹{stop_price:,.2f}\n"
    if target_price:
        msg += f"🎯 Target: ₹{target_price:,.2f}\n"

    return msg


def format_daily_summary(summary: dict) -> str:
    """Format daily P&L summary for Telegram."""
    emoji = "🟢" if summary.get("total_return_pct", 0) >= 0 else "🔴"

    return (
        f"📈 *Daily Summary*\n"
        f"━━━━━━━━━━━━━━━━\n"
        f"💰 Portfolio: ₹{summary.get('total_value', 0):,.0f}\n"
        f"{emoji} Return: {summary.get('total_return_pct', 0):+.1f}%\n"
        f"🎯 Win Rate: {summary.get('win_rate', 0):.0f}%\n"
        f"📊 Trades: {summary.get('total_trades', 0)}\n"
        f"💵 Cash: ₹{summary.get('cash', 0):,.0f}\n"
    )
