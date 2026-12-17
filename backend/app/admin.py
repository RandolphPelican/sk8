"""Operator tool. Run where the server's settings are (on Fly: fly ssh console -C "..."):

    python -m app.admin reports
    python -m app.admin remove-clip <clip_id>
    python -m app.admin ban <username>
    python -m app.admin unban <username>
    python -m app.admin delete-account <username>   (a player who emailed and can't log in)
"""
import asyncio
import sys

from sqlalchemy import select

from app.api.v1.auth import find_by_username
from app.core.clock import utcnow
from app.core.database import AsyncSessionLocal
from app.models.clip import Clip
from app.models.moderation import Report
from app.models.user import User
from app.services.account_service import AccountService
from app.services.game_service import GameService
from app.services.push_service import PushService
from app.services.storage_service import StorageService, StorageUnavailable


async def reports(db) -> str:
    rows = (await db.execute(select(Report).order_by(Report.created_at.desc()).limit(50))).scalars().all()
    lines = []
    for r in rows:
        who = await db.get(User, r.reported_user_id)
        by = await db.get(User, r.reporter_id)
        line = f"{r.created_at:%Y-%m-%d %H:%M}  {who.username}  (by {by.username}): {r.reason}"
        if r.clip_id:
            line += f"\n    clip {r.clip_id}: {StorageService.playback_url(r.clip_id)}"
        lines.append(line)
    return "\n".join(lines) or "No reports."


async def remove_clip(db, clip_id: str) -> str:
    clip = await db.get(Clip, clip_id)
    if not clip:
        return "No such clip."
    if not await StorageService.delete_clip(clip_id):
        return "Storage refused the delete. Nothing changed, try again."
    match = await GameService.lock_match(db, clip.match_id)
    if match.current_set_clip_id == clip.id:
        match.current_set_clip_id = None  # that trick is off the table; the clock restarts
    clip.removed_at = utcnow()
    clip.is_highlight = False
    await db.commit()
    return "Clip removed."


async def set_banned(db, username: str, banned: bool) -> str:
    user = await find_by_username(db, username)
    if not user or user.deleted_at:
        return "No such user."
    user.is_active = not banned
    await db.commit()
    if banned:
        await AccountService.leave_all_matches(db, user.id)
    return f"{user.username} {'banned' if banned else 'unbanned'}."


async def delete_account(db, username: str) -> str:
    user = await find_by_username(db, username)
    if not user or user.deleted_at:
        return "No such user."
    try:
        await AccountService.delete_account(db, user)
    except StorageUnavailable:
        return "Storage refused to delete the videos. Nothing is lost, try again."
    return f"{username} deleted."


async def run(args: list[str]) -> str:
    async with AsyncSessionLocal() as db:
        match args:
            case ["reports"]:
                return await reports(db)
            case ["remove-clip", clip_id]:
                return await remove_clip(db, clip_id)
            case ["ban", name]:
                return await set_banned(db, name, True)
            case ["unban", name]:
                return await set_banned(db, name, False)
            case ["delete-account", name]:
                return await delete_account(db, name)
        return __doc__


async def main(args: list[str]) -> str:
    result = await run(args)
    await PushService.finish()  # a ban forfeits games: let those notifications go out
    return result


if __name__ == "__main__":
    print(asyncio.run(main(sys.argv[1:])))
