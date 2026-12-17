"""Public web pages Google Play asks for: terms, privacy, account deletion.

DRAFT TEXT written to match what the code does. Not legal advice. Have the
Japanese read by a native speaker before launch.
"""
from html import escape
from urllib.parse import parse_qs

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import HTMLResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db
from app.api.v1.auth import find_by_username
from app.core import throttle
from app.core.config import settings
from app.core.security import verify_password
from app.services.account_service import AccountService
from app.services.storage_service import StorageUnavailable

router = APIRouter()


def page(title: str, body: str) -> HTMLResponse:
    return HTMLResponse(f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title} - SK8</title>
<style>body{{font:16px/1.6 system-ui,sans-serif;max-width:40rem;margin:0 auto;padding:1.5rem}}
input,button{{font:inherit;padding:.5rem;width:100%;box-sizing:border-box;margin:.25rem 0}}</style>
</head><body><h1>{title}</h1>{body}
<p><a href="/terms">Terms of Use</a> · <a href="/privacy">Privacy Policy</a> ·
<a href="/delete-account">Delete account</a></p></body></html>""")


def operator() -> str:
    return escape(settings.OPERATOR_NAME)


def contact() -> str:
    address = escape(settings.CONTACT_EMAIL or "(contact email not set)")
    return f'<a href="mailto:{address}">{address}</a>'


@router.get("/terms", response_class=HTMLResponse)
async def terms():
    return page("Terms of Use", f"""
<p>Version {escape(settings.TERMS_VERSION)}. SK8 is run by {operator()}. Contact: {contact()}.</p>
<h2>Who can play</h2>
<p>You must be {settings.MIN_AGE} or older.</p>
<h2>Skate at your own risk</h2>
<p>Skateboarding can injure you and others. You choose what to try and where. Skate only where
you are allowed to, keep clear of other people and traffic, and wear protection. {operator()}
is not responsible for injuries or damage from tricks you attempt.</p>
<h2>What you may not post or do</h2>
<ul><li>Any sexual content, nudity, or anything that sexualises or endangers a child. Child
sexual abuse and exploitation is banned and will be reported to the authorities.</li>
<li>Harassment, bullying, threats, or hate speech.</li>
<li>Violence, self-harm, illegal activity, or dangerous stunts meant to hurt someone.</li>
<li>Filming people who have not agreed to be filmed.</li>
<li>Spam, impersonation, or content you have no right to share.</li></ul>
<h2>Your clips</h2>
<p>Your clips stay yours. You let us store them and show them to your opponents, and on your
profile if you pin them. Matched players are strangers: do not film anything you would not
want them to see.</p>
<h2>Reporting and enforcement</h2>
<p>Every player and clip can be reported in the app, and any player can be blocked. We may
remove clips and ban accounts that break these terms.</p>
<h2>日本語</h2>
<p>{settings.MIN_AGE}歳以上の方が利用できます。スケートボードは自己責任で、許可された場所で、周囲に注意して行ってください。
性的な内容、児童の性的虐待・搾取(当局に通報します)、嫌がらせ、脅迫、差別、暴力、違法行為、無断撮影、なりすまし、
スパムは禁止です。クリップの権利は投稿者にあり、対戦相手と(ピン留めした場合は)プロフィールに表示されます。
アプリ内で通報・ブロックができます。違反があればクリップの削除やアカウント停止を行います。</p>""")


@router.get("/privacy", response_class=HTMLResponse)
async def privacy():
    return page("Privacy Policy", f"""
<p>Version {escape(settings.TERMS_VERSION)}. SK8 is run by {operator()}. Contact: {contact()}.</p>
<h2>What we collect</h2>
<ul><li>Account: username, email, password (stored only as a hash), stance.</li>
<li>Game: matches, results, letters, reports and blocks.</li>
<li>Video and audio you record in the app.</li>
<li>A push notification token, if you allow notifications.</li></ul>
<p>We do not collect your location or contacts, and there are no ads or tracking tools.</p>
<h2>Why</h2>
<p>To run the game, show your clips to your opponents, send game notifications and keep
players safe. We do not sell your data.</p>
<h2>Who processes it</h2>
<p>Our hosting and video storage providers (Fly.io, Cloudflare), and Expo and Google to
deliver notifications. Data may be processed outside your country.</p>
<h2>Who sees it</h2>
<p>Your username, stance, record and pinned clips are visible to other players. Match clips
are visible to the players in that match, and to us when handling reports.</p>
<h2>Deleting your data</h2>
<p>Delete your account in the app (Profile → Delete account) or on the
<a href="/delete-account">delete account page</a>. Your videos, clips, email, username and
password are removed. Match results and safety reports are kept without your personal
details. Copies in backups expire on the provider's schedule.</p>
<h2>日本語</h2>
<p>取得する情報: ユーザー名、メールアドレス、パスワード(ハッシュのみ)、スタンス、対戦記録、通報・ブロック、
アプリで撮影した映像と音声、通知用トークン。位置情報や連絡先は取得せず、広告や追跡ツールもありません。
ゲームの運営、対戦相手へのクリップ表示、通知、安全対策のために使い、販売しません。
ホスティングと動画保存にFly.ioとCloudflare、通知にExpoとGoogleを利用し、国外で処理される場合があります。
アカウントはアプリ内または<a href="/delete-account">削除ページ</a>から削除できます。</p>""")


def delete_form(message: str = "") -> HTMLResponse:
    return page("Delete account", f"""<p><strong>{message}</strong></p>
<p>This permanently deletes your SK8 account and videos. It cannot be undone.
アカウントと動画は完全に削除され、元に戻せません。</p>
<form method="post" action="/delete-account">
<input name="username" placeholder="Username / ユーザー名" autocomplete="username" required>
<input name="password" type="password" placeholder="Password / パスワード" autocomplete="current-password" required>
<button type="submit">Delete my account / 削除する</button></form>
<p>Forgot your password? Email {contact()} from the address on the account.</p>""")


@router.get("/delete-account", response_class=HTMLResponse)
async def delete_account_page():
    return delete_form()


async def read_form(request: Request, limit: int = 2048) -> dict[str, str]:
    """The two fields of the form above. Parsed here, with a size cap, rather than
    through a multipart library: this page is public and that is all it needs."""
    if request.headers.get("content-type", "").split(";")[0].strip() != "application/x-www-form-urlencoded":
        return {}
    body = b""
    async for chunk in request.stream():
        body += chunk
        if len(body) > limit:
            return {}
    try:
        fields = parse_qs(body.decode("utf-8", errors="replace"), max_num_fields=5)
    except ValueError:  # more fields than the form has
        return {}
    return {name: values[0] for name, values in fields.items()}


@router.post("/delete-account", response_class=HTMLResponse)
async def delete_account_submit(request: Request, db: AsyncSession = Depends(get_db)):
    form = await read_form(request)
    username, password = form.get("username", ""), form.get("password", "")
    if not username or not password:
        return delete_form("Enter your username and password.")
    try:
        throttle.check(request, username)
    except HTTPException:
        return delete_form("Too many attempts. Wait 15 minutes.")
    user = await find_by_username(db, username)
    if not user or not verify_password(password, user.hashed_password):
        throttle.failed(request, username)
        return delete_form("Wrong username or password.")
    try:
        await AccountService.delete_account(db, user)
    except StorageUnavailable:
        return delete_form("Something went wrong. Please try again.")
    return page("Account deleted", "<p>Your account and videos have been deleted. 削除しました。</p>")
