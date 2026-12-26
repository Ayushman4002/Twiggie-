import logging
from typing import Literal
import os
from fastapi import Cookie, Response

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, EmailStr, Field

from app.database import supabase, get_auth_client
from app.routes.auth import get_current_user
from app.services.auth_service import is_verified_user

router = APIRouter(prefix="/api/auth", tags=["Authentication"])
logger = logging.getLogger(__name__)
CITIES = {"Bengaluru", "Mumbai", "Delhi", "Hyderabad", "Chennai", "Pune"}


class Credentials(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)


class EmailCode(BaseModel):
    email: EmailStr
    token: str = Field(pattern=r"^\d{6,10}$")


class ResendEmail(BaseModel):
    email: EmailStr
    mode: Literal["signup", "existing"]


class ProfileUpdate(BaseModel):
    city: str
    address: str = Field(default="", max_length=500)
    diet: Literal["veg", "nonveg", "jain", "eggetarian"]
    allergens: list[str] = Field(default_factory=list, max_length=30)
    lat: float | None = Field(default=None, ge=-90, le=90)
    lng: float | None = Field(default=None, ge=-180, le=180)


REFRESH_COOKIE = "twiggy_refresh"

COOKIE_SECURE = (
    os.getenv("SESSION_COOKIE_SECURE", "false").lower()
    == "true"
)


def set_refresh_cookie(response, session):
    response.set_cookie(
        key=REFRESH_COOKIE,
        value=session.refresh_token,
        httponly=True,
        secure=COOKIE_SECURE,
        samesite="strict",
        max_age=30 * 24 * 60 * 60,
        path="/api/auth"
    )

    response.headers["Cache-Control"] = "no-store"

def ensure_profile(user_id):
    supabase.table("profiles").upsert({
        "id": str(user_id), "city": "", "full_name": "Food lover",
        "address": "", "diet": "veg", "allergens": [], "budget": None
    }, on_conflict="id", ignore_duplicates=True).execute()


def send_code(email, mode):
    client = get_auth_client()
    try:
        if mode == "signup":
            client.auth.resend({"type": "signup", "email": email})
        else:
            client.auth.sign_in_with_otp({"email": email, "options": {"should_create_user": False}})
    except Exception as exc:
        logger.warning("Email delivery request failed: %s", getattr(exc, "code", type(exc).__name__))
        if getattr(exc, "status", None) == 429:
            raise HTTPException(429, "Please wait before requesting another code.")
        raise HTTPException(503, "Verification email could not be sent. Check SMTP settings or try again later.")


def verification_response(mode):
    return {"requires_verification": True, "mode": mode,
            "message": "Enter the verification code sent to your email. Check spam if needed."}


@router.post("/signup")
def signup(data: Credentials):
    try:
        response = get_auth_client().auth.sign_up({"email": str(data.email), "password": data.password})
    except Exception as exc:
        logger.warning("Signup failed: %s", getattr(exc, "code", type(exc).__name__))
        if getattr(exc, "status", None) == 429:
            raise HTTPException(429, "Please wait before trying again.")
        if getattr(exc, "code", "") in {"user_already_exists", "email_exists"}:
            raise HTTPException(400, "Unable to register. If you already have an account, sign in.")
        raise HTTPException(503, "Registration or email delivery failed. Check your email and SMTP configuration.")
    if response.session:
        # Require a fresh mailbox OTP even if the provider automatically confirmed the address.
        send_code(str(data.email), "existing")
        return verification_response("existing")
    return verification_response("signup")


@router.post("/login")
def login(data: Credentials, http_response: Response):
    try:
        response = get_auth_client().auth.sign_in_with_password({"email": str(data.email), "password": data.password})
    except Exception as exc:
        if getattr(exc, "code", "") == "email_not_confirmed":
            send_code(str(data.email), "signup")
            return verification_response("signup")
        raise HTTPException(401, "Invalid email or password.")
    if not response.user or not response.session:
        raise HTTPException(401, "Unable to sign in.")
    if not is_verified_user(response.user):
        # Older accounts were potentially auto-confirmed, so require mailbox proof once.
        send_code(str(data.email), "existing")
        return verification_response("existing")
    ensure_profile(response.user.id)
    set_refresh_cookie(http_response, response.session)
    return {"token": response.session.access_token}


@router.post("/resend-email")
def resend_email(data: ResendEmail):
    send_code(str(data.email), data.mode)
    return verification_response(data.mode)


@router.post("/verify-email")
def verify_email(data: EmailCode):
    try:
        response = get_auth_client().auth.verify_otp({
            "email": str(data.email), "token": data.token, "type": "email"
        })
    except Exception:
        raise HTTPException(400, "Invalid or expired code. Request a new code.")
    user = response.user
    if not user or not response.session or not user.email_confirmed_at:
        raise HTTPException(400, "Email could not be verified.")
    try:
        supabase.auth.admin.update_user_by_id(str(user.id), {
            "app_metadata": {**(user.app_metadata or {}), "twiggy_verified_email": str(user.email).strip().lower()}
        })
    except Exception:
        logger.exception("Could not record verified email")
        raise HTTPException(503, "Email confirmation was not saved. Sign in and request a new code.")
    return {"verified": True, "message": "Email verified. Sign in to continue."}


@router.get("/profile")
def profile(user_id: str = Depends(get_current_user)):
    result = supabase.table("profiles").select("*").eq("id", str(user_id)).execute()
    if not result.data:
        raise HTTPException(404, "Profile not found")
    return result.data[0]


@router.patch("/profile")
def update_profile(data: ProfileUpdate, user_id: str = Depends(get_current_user)):
    if data.city not in CITIES:
        raise HTTPException(400, "Select a supported city.")
    if data.address.strip() and len(data.address.strip()) < 5:
        raise HTTPException(400, "Enter a complete delivery address.")
    if (data.lat is None) != (data.lng is None):
        raise HTTPException(400, "Both coordinates are required together.")
    try:
        supabase.rpc("twiggy_v2_update_profile", {"p_user_id": str(user_id), "p_profile": data.model_dump()}).execute()
    except Exception as exc:
        logger.exception("Profile update failed")
        if "CART_NOT_EMPTY" in str(exc):
            raise HTTPException(409, "Clear your cart before changing cities.")
        raise HTTPException(400, "Unable to update profile.")
    return profile(user_id)

@router.post("/refresh")
def refresh_session(
    response: Response,
    refresh_token: str | None = Cookie(
        default=None,
        alias=REFRESH_COOKIE
    )
):
    if not refresh_token:
        raise HTTPException(401, "Session expired")

    try:
        client = get_auth_client()
        result = client.auth.refresh_session(refresh_token)

    except Exception as exc:
        if getattr(exc, "status", None) in (400, 401, 403):
            raise HTTPException(401, "Session expired")

        raise HTTPException(
            503, "Session refresh temporarily unavailable"
        )

    if not result.session or not result.user:
        raise HTTPException(401, "Invalid session")

    if not is_verified_user(result.user):
        raise HTTPException(401, "Email verification required")

    ensure_profile(result.user.id)
    set_refresh_cookie(response, result.session)

    return {"token": result.session.access_token}


@router.post("/logout")
def logout(
    response: Response,
    refresh_token: str | None = Cookie(
        default=None,
        alias=REFRESH_COOKIE
    )
):
    revoked = not bool(refresh_token)

    if refresh_token:
        try:
            client = get_auth_client()
            client.auth.refresh_session(refresh_token)
            client.auth.sign_out({"scope": "local"})
            revoked = True

        except Exception:
            logger.warning("Session revocation unsuccessful")

    response.delete_cookie(
        key=REFRESH_COOKIE,
        path="/api/auth"
    )

    return {"logged_out": True, "revoked": revoked}