"""Best-effort Expo push notifications. Failures never break gameplay."""
import httpx
import logging

logger = logging.getLogger(__name__)

EXPO_PUSH_URL = "https://exp.host/--/api/v2/push/send"


class PushService:

    @staticmethod
    async def send(token: str | None, title: str, body: str, data: dict | None = None) -> None:
        if not token or not token.startswith("ExponentPushToken"):
            return
        try:
            async with httpx.AsyncClient(timeout=5.0) as client:
                await client.post(EXPO_PUSH_URL, json={
                    "to": token,
                    "title": title,
                    "body": body,
                    "data": data or {},
                    "sound": "default",
                })
        except Exception as e:
            logger.warning(f"Push send failed: {e}")

    @staticmethod
    async def notify_your_turn(token: str | None, opponent_name: str, match_id: str) -> None:
        await PushService.send(
            token,
            "SK8 — your turn",
            f"{opponent_name} sent a clip. Go skate.",
            {"match_id": match_id},
        )

    @staticmethod
    async def notify_match_found(token: str | None, opponent_name: str, match_id: str) -> None:
        await PushService.send(
            token,
            "SK8 — match found",
            f"You're matched with {opponent_name}. Game on.",
            {"match_id": match_id},
        )

    @staticmethod
    async def notify_match_over(token: str | None, won: bool, match_id: str) -> None:
        await PushService.send(
            token,
            "SK8 — game over",
            "You won. Respect." if won else "You lost. Run it back.",
            {"match_id": match_id},
        )
