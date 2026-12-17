from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db, get_current_user
from app.core import throttle
from app.core.clock import utcnow
from app.core.config import settings
from app.core.security import create_access_token, get_password_hash, verify_password
from app.models.user import User
from app.schemas.user import AccountDelete, Token, UserCreate, UserLogin, UserResponse
from app.services.account_service import AccountService
from app.services.storage_service import StorageUnavailable

router = APIRouter()


async def find_by_username(db: AsyncSession, username: str) -> User | None:
    """Usernames match whatever the capitals: "Tony" logs in as "tony"."""
    result = await db.execute(select(User).where(func.lower(User.username) == username.lower()))
    return result.scalar_one_or_none()


@router.post("/register", response_model=Token, status_code=status.HTTP_201_CREATED)
async def register(user_data: UserCreate, db: AsyncSession = Depends(get_db)):
    if not user_data.accept_terms:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"You must be {settings.MIN_AGE} or older and accept the Terms of Use",
        )
    if await find_by_username(db, user_data.username):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Username already registered")
    if await db.scalar(select(User.id).where(User.email == user_data.email)):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Email already registered")

    user = User(
        username=user_data.username,
        email=user_data.email,
        hashed_password=get_password_hash(user_data.password),
        stance=user_data.stance,
        terms_version=settings.TERMS_VERSION,
        terms_accepted_at=utcnow(),
    )
    db.add(user)
    try:
        await db.commit()
    except IntegrityError:  # someone took the name or email a moment ago
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Username already registered")
    return Token(access_token=create_access_token(user.id))


@router.post("/login", response_model=Token)
async def login(login_data: UserLogin, request: Request, db: AsyncSession = Depends(get_db)):
    throttle.check(request, login_data.username)
    user = await find_by_username(db, login_data.username)
    if not user or not verify_password(login_data.password, user.hashed_password):
        throttle.failed(request, login_data.username)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect username or password",
            headers={"WWW-Authenticate": "Bearer"},
        )
    if not user.is_active:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Inactive user")
    return Token(access_token=create_access_token(user.id))


@router.get("/me", response_model=UserResponse)
async def get_me(current_user: User = Depends(get_current_user)):
    return current_user


@router.post("/delete-account", response_model=dict)
async def delete_account(
    payload: AccountDelete,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Permanently delete your account and videos (Google Play requirement)."""
    throttle.check(request, current_user.username)
    if not verify_password(payload.password, current_user.hashed_password):
        throttle.failed(request, current_user.username)
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Wrong password")
    try:
        await AccountService.delete_account(db, current_user)
    except StorageUnavailable:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                            detail="Could not delete your videos, try again")
    return {"deleted": True}
