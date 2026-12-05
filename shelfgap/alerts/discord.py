"""Discord webhook alert sender."""

from __future__ import annotations

import logging

import httpx

from shelfgap.config import get_settings
from shelfgap.models.opportunity import Opportunity

logger = logging.getLogger(__name__)


class DiscordAlert:
    def __init__(self) -> None:
        self.webhook_url = get_settings().alerts.discord_webhook_url
        self._client = httpx.Client(timeout=15.0)

    def send(self, opp: Opportunity) -> bool:
        """Send an opportunity as a Discord embed via webhook."""
        if not self.webhook_url:
            logger.warning("Discord webhook not configured — skipping")
            return False

        color = {"hot": 0xFF4500, "watch": 0xFFD700, "pass": 0x808080}.get(
            opp.decision.value, 0x808080
        )

        payload = {
            "embeds": [
                {
                    "title": f"{opp.decision.value.upper()} — {opp.opportunity_type.value}",
                    "description": opp.title,
                    "color": color,
                    "fields": [
                        {"name": "Buy", "value": f"${opp.buy_price:.2f} ({opp.buy_marketplace})", "inline": True},
                        {"name": "Sell", "value": f"${opp.sell_price:.2f} ({opp.sell_marketplace})", "inline": True},
                        {"name": "Profit", "value": f"${opp.net_profit:.2f}", "inline": True},
                        {"name": "ROI", "value": f"{opp.roi_pct:.1f}%", "inline": True},
                        {"name": "Margin", "value": f"{opp.margin_pct:.1f}%", "inline": True},
                        {"name": "Sellers", "value": str(opp.seller_count), "inline": True},
                        {"name": "Score", "value": f"{opp.score_overall:.0f}/100", "inline": True},
                        {"name": "Type", "value": opp.opportunity_type.value, "inline": True},
                    ],
                    "url": opp.product_url or None,
                }
            ]
        }

        try:
            resp = self._client.post(self.webhook_url, json=payload)
            if resp.status_code not in (200, 204):
                logger.error("Discord send failed: %s %s", resp.status_code, resp.text)
                return False
            return True
        except Exception:
            logger.exception("Discord send error")
            return False

    def close(self) -> None:
        self._client.close()
