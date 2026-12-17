"""Expo push notifications, in the player's language.

Sent in the background: a slow or broken push service never holds up a move."""
import asyncio
import logging

import httpx

from app.models.user import User

logger = logging.getLogger(__name__)

EXPO_PUSH_URL = "https://exp.host/--/api/v2/push/send"

MESSAGES = {
    "en": {
        "your_turn": ("SK8 — your turn", "{name} sent a clip. Go skate."),
        "match_found": ("SK8 — match found", "You're matched with {name}. Game on."),
        "won": ("SK8 — game over", "You won. Respect."),
        "lost": ("SK8 — game over", "You lost. Run it back."),
    },
    "ja": {
        "your_turn": ("SK8 — あなたの番", "{name}がクリップを送りました。滑ろう。"),
        "match_found": ("SK8 — マッチ成立", "{name}とマッチしました。ゲームスタート。"),
        "won": ("SK8 — 試合終了", "勝ち！リスペクト。"),
        "lost": ("SK8 — 試合終了", "負け。もう一回やろう。"),
    },
}

_in_flight: set[asyncio.Task] = set()


async def _post(message: dict) -> None:
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            await client.post(EXPO_PUSH_URL, json=message)
    except Exception as e:
        logger.warning("Push send failed: %s", e)


class PushService:

    @staticmethod
    def send(user: User | None, kind: str, match_id: str, **values: str) -> None:
        token = user.expo_push_token if user else None
        if not token or not token.startswith("ExponentPushToken"):
            return
        title, body = MESSAGES.get(user.language or "en", MESSAGES["en"])[kind]
        task = asyncio.create_task(_post({
            "to": token,
            "title": title,
            "body": body.format(**values),
            "data": {"match_id": match_id},
            "sound": "default",
        }))
        _in_flight.add(task)  # keep a reference until it is done
        task.add_done_callback(_in_flight.discard)

    @staticmethod
    def your_turn(user: User | None, opponent: str, match_id: str) -> None:
        PushService.send(user, "your_turn", match_id, name=opponent)

    @staticmethod
    def match_found(user: User | None, opponent: str, match_id: str) -> None:
        PushService.send(user, "match_found", match_id, name=opponent)

    @staticmethod
    def match_over(user: User | None, won: bool, match_id: str) -> None:
        PushService.send(user, "won" if won else "lost", match_id)

    @staticmethod
    async def finish() -> None:
        """Wait for pushes still being sent (a one-off command that is about to exit)."""
        if _in_flight:
            await asyncio.gather(*_in_flight, return_exceptions=True)
