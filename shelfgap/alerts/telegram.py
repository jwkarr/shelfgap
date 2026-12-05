"""Telegram alert sender."""

from __future__ import annotations

import logging
import time

import httpx

from shelfgap.config import get_settings
from shelfgap.models.opportunity import Decision, Opportunity

logger = logging.getLogger(__name__)

TELEGRAM_API = "https://api.telegram.org"


class TelegramAlert:
    def __init__(self) -> None:
        cfg = get_settings().alerts
        self.bot_token = cfg.telegram_bot_token
        self.chat_ids = cfg.telegram_chat_ids
        self._client = httpx.Client(timeout=15.0)

    def send(self, opp: Opportunity) -> bool:
        """Send an opportunity alert to all configured Telegram chats."""
        if not self.bot_token or not self.chat_ids:
            logger.warning("Telegram not configured — skipping alert")
            return False

        message = self._format(opp)
        success = True

        for chat_id in self.chat_ids:
            try:
                resp = self._client.post(
                    f"{TELEGRAM_API}/bot{self.bot_token}/sendMessage",
                    json={
                        "chat_id": chat_id,
                        "text": message,
                        "parse_mode": "HTML",
                        "disable_web_page_preview": True,
                    },
                )
                if resp.status_code != 200:
                    logger.error("Telegram send failed for chat %s: %s", chat_id, resp.text)
                    success = False
                time.sleep(2)  # Telegram rate limit protection
            except Exception:
                logger.exception("Telegram send error for chat %s", chat_id)
                success = False

        return success

    @staticmethod
    def _format(opp: Opportunity) -> str:
        emoji = {"hot": "🔥", "watch": "👀", "pass": "❌"}.get(opp.decision.value, "")

        return (
            f"{emoji} <b>{opp.decision.value.upper()}</b> — {opp.opportunity_type.value}\n\n"
            f"<b>{opp.title}</b>\n"
            f"Brand: {opp.brand}\n"
            f"Category: {opp.category}\n\n"
            f"💰 Buy: ${opp.buy_price:.2f} ({opp.buy_marketplace})\n"
            f"💵 Sell: ${opp.sell_price:.2f} ({opp.sell_marketplace})\n"
            f"📈 Profit: ${opp.net_profit:.2f} | ROI: {opp.roi_pct:.1f}% | Margin: {opp.margin_pct:.1f}%\n\n"
            f"Sellers: {opp.seller_count}\n"
            f"Score: {opp.score_overall:.0f}/100\n"
            f"  Profit: {opp.score_profit:.0f} | STR: {opp.score_sell_through:.0f} | "
            f"Comp: {opp.score_competition:.0f} | Demand: {opp.score_demand:.0f}\n\n"
            f"{opp.product_url}"
        )

    def close(self) -> None:
        self._client.close()
