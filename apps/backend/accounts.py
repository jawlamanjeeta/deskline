"""Email credentials and opaque, revocable sessions for the business application."""

import asyncio
from hashlib import sha256
from secrets import token_urlsafe
from typing import Annotated
from uuid import uuid4

from argon2 import PasswordHasher
from argon2.exceptions import VerificationError
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request, Response
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, ConfigDict, EmailStr, StringConstraints
from sqlalchemy import text
from sqlalchemy.engine import RowMapping
from sqlalchemy.ext.asyncio import AsyncConnection

from apps.backend.account_mail import reset_origin, send_password_reset

router = APIRouter(prefix="/api/auth", tags=["accounts"])
bearer = HTTPBearer(auto_error=False)
hasher = PasswordHasher()
dummy_hash = hasher.hash(token_urlsafe(32))
AccountToken = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9_-]{43}$")]
NewPassword = Annotated[str, StringConstraints(min_length=12, max_length=128)]


class EmailInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    email: EmailStr


class SignIn(EmailInput):
    password: Annotated[str, StringConstraints(min_length=1, max_length=128)]


class SignUp(EmailInput):
    display_name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]
    password: NewPassword


class ResetPassword(BaseModel):
    model_config = ConfigDict(extra="forbid")
    token: AccountToken
    password: NewPassword


class ChangePassword(BaseModel):
    model_config = ConfigDict(extra="forbid")
    current_password: Annotated[str, StringConstraints(min_length=1, max_length=128)]
    new_password: NewPassword


def engine_for(request: Request):
    engine = getattr(request.app.state, "appointment_engine", None)
    if engine is None:
        raise HTTPException(503, "The business workspace database is unavailable.")
    return engine


def digest(value: str) -> str:
    return sha256(value.encode()).hexdigest()


async def limit(request: Request, operation: str, subject: str) -> None:
    async with engine_for(request).begin() as conn:
        # A per-account bucket plus an application-wide ceiling bounds hashing and email work.
        counts = []
        for bucket, ceiling in ((f"{operation}:all", 120), (f"{operation}:{digest(subject)}", 8)):
            result = await conn.execute(text("""
                INSERT INTO account_rate_limits(bucket, attempts, expires_at)
                VALUES (:bucket, 1, now() + interval '10 minutes')
                ON CONFLICT (bucket) DO UPDATE SET
                    attempts = CASE WHEN account_rate_limits.expires_at <= now()
                        THEN 1 ELSE account_rate_limits.attempts + 1 END,
                    expires_at = CASE WHEN account_rate_limits.expires_at <= now()
                        THEN excluded.expires_at ELSE account_rate_limits.expires_at END
                RETURNING attempts
            """), {"bucket": bucket})
            counts.append(result.scalar_one() > ceiling)
    if any(counts):
        raise HTTPException(429, "Too many attempts. Try again in a few minutes.")


async def issue_session(conn: AsyncConnection, user_id, response: Response) -> dict:
    token = token_urlsafe(32)
    await conn.execute(text("""
        INSERT INTO account_sessions(token_hash, user_id, expires_at)
        VALUES (:token, :user, now() + interval '7 days')
    """), {"token": digest(token), "user": user_id})
    response.headers["Cache-Control"] = "no-store"
    return {"session_token": token}


async def current_account(
    request: Request,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
):
    if credentials is None or len(credentials.credentials) != 43:
        raise HTTPException(401, "Sign in to continue.")
    async with engine_for(request).connect() as conn:
        result = await conn.execute(text("""
            SELECT u.id, u.email, u.display_name FROM account_sessions s
            JOIN account_users u ON u.id=s.user_id
            WHERE s.token_hash=:token AND s.expires_at > now()
        """), {"token": digest(credentials.credentials)})
        user = result.mappings().one_or_none()
    if user is None:
        raise HTTPException(401, "Sign in to continue.")
    return user


Account = Annotated[RowMapping, Depends(current_account)]


@router.post("/sign-up", status_code=201)
async def sign_up(body: SignUp, request: Request, response: Response):
    email = body.email.casefold()
    await limit(request, "signup", email)
    password_hash = await asyncio.to_thread(hasher.hash, body.password)
    async with engine_for(request).begin() as conn:
        result = await conn.execute(text("""
            INSERT INTO account_users(id, email, display_name, password_hash)
            VALUES (:id, :email, :name, :password_hash)
            ON CONFLICT (email) DO NOTHING RETURNING id
        """), {"id": uuid4(), "email": email, "name": body.display_name, "password_hash": password_hash})
        user_id = result.scalar_one_or_none()
        if user_id is None:
            raise HTTPException(409, "Could not create the account. Try signing in or resetting your password.")
        return await issue_session(conn, user_id, response)


@router.post("/sign-in")
async def sign_in(body: SignIn, request: Request, response: Response):
    email = body.email.casefold()
    await limit(request, "signin", email)
    async with engine_for(request).begin() as conn:
        result = await conn.execute(text("""
            SELECT id, password_hash FROM account_users WHERE email=:email FOR UPDATE
        """), {"email": email})
        user = result.one_or_none()
        try:
            await asyncio.to_thread(hasher.verify, user.password_hash if user else dummy_hash, body.password)
        except VerificationError:
            raise HTTPException(401, "Email or password is incorrect.") from None
        if user is None:
            raise HTTPException(401, "Email or password is incorrect.")
        return await issue_session(conn, user.id, response)


@router.post("/sign-out", status_code=204)
async def sign_out(request: Request, credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)]):
    if credentials and len(credentials.credentials) == 43:
        async with engine_for(request).begin() as conn:
            await conn.execute(text("DELETE FROM account_sessions WHERE token_hash=:token"),
                               {"token": digest(credentials.credentials)})


@router.post("/sign-out-other-sessions", status_code=204)
async def sign_out_others(
    request: Request, account: Account,
    credentials: Annotated[HTTPAuthorizationCredentials, Depends(bearer)],
):
    async with engine_for(request).begin() as conn:
        await conn.execute(text("""
            DELETE FROM account_sessions WHERE user_id=:user AND token_hash<>:current
        """), {"user": account.id, "current": digest(credentials.credentials)})


async def replace_password(conn: AsyncConnection, user_id, password: str) -> None:
    await conn.execute(text("UPDATE account_users SET password_hash=:password_hash WHERE id=:user"),
                       {"password_hash": await asyncio.to_thread(hasher.hash, password), "user": user_id})
    await conn.execute(text("DELETE FROM account_sessions WHERE user_id=:user"), {"user": user_id})
    await conn.execute(text("DELETE FROM password_resets WHERE user_id=:user"), {"user": user_id})


@router.post("/change-password", status_code=204)
async def change_password(body: ChangePassword, request: Request, account: Account):
    await limit(request, "change-password", str(account.id))
    async with engine_for(request).begin() as conn:
        password = (await conn.execute(text("""
            SELECT password_hash FROM account_users WHERE id=:id FOR UPDATE
        """), {"id": account.id})).scalar_one_or_none()
        if password is None:
            raise HTTPException(401, "Sign in to continue.")
        try:
            await asyncio.to_thread(hasher.verify, password, body.current_password)
        except VerificationError:
            raise HTTPException(400, "The current password is incorrect.") from None
        if body.current_password == body.new_password:
            raise HTTPException(422, "Choose a different password.")
        await replace_password(conn, account.id, body.new_password)


@router.post("/forgot-password", status_code=202)
async def forgot_password(body: EmailInput, request: Request, background: BackgroundTasks):
    origin = reset_origin()
    if origin is None:
        raise HTTPException(503, "Password recovery delivery is unavailable.")
    email = body.email.casefold()
    await limit(request, "forgot", email)
    token = token_urlsafe(32)
    async with engine_for(request).begin() as conn:
        result = await conn.execute(text("SELECT id FROM account_users WHERE email=:email FOR UPDATE"), {"email": email})
        user_id = result.scalar_one_or_none()
        if user_id:
            await conn.execute(text("DELETE FROM password_resets WHERE user_id=:user"), {"user": user_id})
            await conn.execute(text("""
                INSERT INTO password_resets(token_hash, user_id, expires_at)
                VALUES (:token, :user, now() + interval '30 minutes')
            """), {"token": digest(token), "user": user_id})
    if user_id:
        background.add_task(send_password_reset, email, origin, token)
    return {"message": "If an account uses that email, you’ll receive a reset link."}


@router.post("/reset-password", status_code=204)
async def reset_password(body: ResetPassword, request: Request):
    await limit(request, "reset", body.token)
    token = digest(body.token)
    async with engine_for(request).begin() as conn:
        result = await conn.execute(text("""
            SELECT u.id FROM account_users u JOIN password_resets r ON r.user_id=u.id
            WHERE r.token_hash=:token AND r.expires_at > now() FOR UPDATE OF u
        """), {"token": token})
        user_id = result.scalar_one_or_none()
        if user_id:
            result = await conn.execute(text("""
                DELETE FROM password_resets WHERE token_hash=:token AND expires_at > now()
                RETURNING user_id
            """), {"token": token})
            user_id = result.scalar_one_or_none()
        if user_id is None:
            raise HTTPException(400, "This reset link is invalid or has expired.")
        await replace_password(conn, user_id, body.password)
