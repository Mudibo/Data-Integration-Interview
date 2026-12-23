"""Invitation-only administrator authentication and session endpoints."""

from __future__ import annotations

import logging
import re
import secrets
import uuid
from datetime import timedelta
from urllib.parse import quote

import httpx
from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.api.auth_dependencies import get_current_user, require_superadmin
from app.api.dependencies import get_app_settings
from app.core.config import Settings
from app.core.policies import SecurityPolicy
from app.db.models import (
    Invitation,
    LoginOtpChallenge,
    PasswordResetToken,
    RefreshSession,
    User,
)
from app.db.session import get_db
from app.schemas import (
    AccessTokenResponse,
    AdminResponse,
    AdminStatusUpdate,
    CurrentUserResponse,
    InvitationRequest,
    InvitationResponse,
    LoginRequest,
    OtpChallengeResponse,
    OtpResendRequest,
    OtpVerifyRequest,
    PasswordChangeRequest,
    PasswordResetConfirm,
    PasswordResetRequest,
    RegistrationRequest,
)
from app.services.auth_service import (
    create_access_token,
    create_otp,
    enforce_rate_limit,
    hash_opaque_token,
    hash_password,
    is_expired,
    send_transactional_email,
    utc_now,
    verify_password,
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/auth", tags=["authentication"])
_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_GENERIC_RESET_MESSAGE = "If the account exists, password reset instructions will be sent."


def _policy(request: Request) -> SecurityPolicy:
    return request.app.state.security_policy


def _pepper(settings: Settings) -> str:
    if not settings.otp_hmac_pepper or len(settings.otp_hmac_pepper.encode("utf-8")) < 32:
        raise HTTPException(status_code=503, detail="Authentication is not configured.")
    return settings.otp_hmac_pepper


def _signing_key(settings: Settings) -> str:
    if not settings.jwt_signing_key or len(settings.jwt_signing_key.encode("utf-8")) < 32:
        raise HTTPException(status_code=503, detail="Authentication is not configured.")
    return settings.jwt_signing_key


def _normalize_email(email: str) -> str:
    normalized = email.strip().lower()
    if len(normalized) > 320 or not _EMAIL_RE.fullmatch(normalized):
        raise HTTPException(status_code=422, detail="A valid email address is required.")
    return normalized


def _mask_email(email: str) -> str:
    local, domain = email.split("@", 1)
    return f"{local[:1]}***@{domain}"


def _rate_limit(
    session: Session,
    request: Request,
    settings: Settings,
    policy: SecurityPolicy,
    *,
    category: str,
    subject: str,
    limit: int,
) -> None:
    client_host = request.client.host if request.client is not None else "unknown"
    for key in (f"ip:{client_host}", f"subject:{subject}"):
        try:
            enforce_rate_limit(
                session,
                category=category,
                subject=key,
                limit=limit,
                window_seconds=policy.rate_limit_window_seconds,
                pepper=_pepper(settings),
            )
        except PermissionError as exc:
            raise HTTPException(status_code=429, detail="Too many requests.") from exc


def _send_email_or_502(
    request: Request,
    settings: Settings,
    *,
    to: str,
    subject: str,
    text: str,
) -> None:
    try:
        send_transactional_email(
            settings=settings,
            client=request.app.state.email_http_client,
            to=to,
            subject=subject,
            text=text,
        )
    except (httpx.HTTPError, RuntimeError) as exc:
        logger.warning("Transactional email delivery failed", extra={"category": subject})
        raise HTTPException(status_code=502, detail="Email delivery failed.") from exc


def _set_refresh_cookie(response: Response, token: str, policy: SecurityPolicy) -> None:
    response.set_cookie(
        key="refresh_token",
        value=token,
        max_age=policy.jwt_refresh_lifetime_seconds,
        httponly=True,
        secure=True,
        samesite="strict",
        path="/auth",
    )


def _check_cookie_origin(request: Request, settings: Settings) -> None:
    origin = request.headers.get("origin")
    allowed = {
        value.strip().rstrip("/")
        for value in settings.allowed_frontend_origins.split(",")
        if value.strip()
    }
    if not origin or origin.rstrip("/") not in allowed:
        raise HTTPException(status_code=403, detail="Untrusted request origin.")


@router.post("/login", response_model=OtpChallengeResponse)
def login(
    body: LoginRequest,
    request: Request,
    session: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> OtpChallengeResponse:
    """Verify credentials, then send a short-lived OTP without issuing a session."""
    policy = _policy(request)
    _signing_key(settings)
    email = _normalize_email(body.email)
    _rate_limit(session, request, settings, policy, category="login", subject=email, limit=policy.login_rate_limit)
    user = session.scalar(select(User).where(User.email == email))
    if user is None or not user.active or not verify_password(
        body.password, user.password_hash, policy
    ):
        raise HTTPException(status_code=401, detail="Invalid email or password.")

    now = utc_now()
    session.execute(
        update(LoginOtpChallenge)
        .where(
            LoginOtpChallenge.user_id == user.id,
            LoginOtpChallenge.consumed_at.is_(None),
            LoginOtpChallenge.revoked_at.is_(None),
        )
        .values(revoked_at=now)
    )
    otp = create_otp(policy.otp_length)
    challenge = LoginOtpChallenge(
        id=str(uuid.uuid4()),
        user_id=user.id,
        code_hash=hash_opaque_token(otp, _pepper(settings)),
        expires_at=now + timedelta(seconds=policy.otp_lifetime_seconds),
        last_sent_at=now,
    )
    session.add(challenge)
    session.flush()
    _send_email_or_502(
        request,
        settings,
        to=user.email,
        subject="Etaxfiler login verification",
        text=f"Your login verification code is {otp}. It expires in five minutes.",
    )
    session.commit()
    return OtpChallengeResponse(
        challenge_id=challenge.id,
        masked_destination=_mask_email(user.email),
        expires_in_seconds=policy.otp_lifetime_seconds,
    )


@router.post("/login/otp/verify", response_model=AccessTokenResponse)
def verify_login_otp(
    body: OtpVerifyRequest,
    request: Request,
    response: Response,
    session: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> AccessTokenResponse:
    """Consume one valid OTP and issue the access JWT and refresh cookie."""
    policy = _policy(request)
    signing_key = _signing_key(settings)
    _rate_limit(
        session,
        request,
        settings,
        policy,
        category="otp_verify",
        subject=body.challenge_id,
        limit=policy.otp_rate_limit,
    )
    challenge = session.get(LoginOtpChallenge, body.challenge_id)
    if (
        challenge is None
        or challenge.consumed_at is not None
        or challenge.revoked_at is not None
        or challenge.attempt_count >= policy.otp_max_attempts
        or is_expired(challenge.expires_at)
    ):
        raise HTTPException(status_code=401, detail="Invalid or expired challenge.")

    user = session.get(User, challenge.user_id)
    if user is None or not user.active:
        raise HTTPException(status_code=401, detail="Invalid or expired challenge.")
    expected_hash = hash_opaque_token(body.otp, _pepper(settings))
    if not secrets.compare_digest(challenge.code_hash, expected_hash):
        session.execute(
            update(LoginOtpChallenge)
            .where(
                LoginOtpChallenge.id == challenge.id,
                LoginOtpChallenge.consumed_at.is_(None),
                LoginOtpChallenge.revoked_at.is_(None),
                LoginOtpChallenge.attempt_count < policy.otp_max_attempts,
                LoginOtpChallenge.expires_at > utc_now(),
            )
            .values(attempt_count=LoginOtpChallenge.attempt_count + 1)
            .execution_options(synchronize_session=False)
        )
        session.commit()
        raise HTTPException(status_code=401, detail="Invalid or expired challenge.")

    now = utc_now()
    consumed = session.execute(
        update(LoginOtpChallenge)
        .where(
            LoginOtpChallenge.id == challenge.id,
            LoginOtpChallenge.code_hash == expected_hash,
            LoginOtpChallenge.consumed_at.is_(None),
            LoginOtpChallenge.revoked_at.is_(None),
            LoginOtpChallenge.attempt_count < policy.otp_max_attempts,
            LoginOtpChallenge.expires_at > now,
        )
        .values(consumed_at=now)
        .execution_options(synchronize_session=False)
    )
    if consumed.rowcount != 1:
        session.rollback()
        raise HTTPException(status_code=401, detail="Invalid or expired challenge.")
    refresh_token = secrets.token_urlsafe(48)
    refresh_session = RefreshSession(
        id=str(uuid.uuid4()),
        user_id=user.id,
        family_id=str(uuid.uuid4()),
        token_hash=hash_opaque_token(refresh_token, _pepper(settings)),
        expires_at=utc_now() + timedelta(seconds=policy.jwt_refresh_lifetime_seconds),
    )
    session.add(refresh_session)
    session.commit()
    access_token = create_access_token(
        user.id, user.must_change_password, signing_key, policy
    )
    _set_refresh_cookie(response, refresh_token, policy)
    return AccessTokenResponse(
        access_token=access_token,
        expires_in=policy.jwt_access_lifetime_seconds,
    )


@router.post("/login/otp/resend", response_model=OtpChallengeResponse)
def resend_login_otp(
    body: OtpResendRequest,
    request: Request,
    session: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> OtpChallengeResponse:
    """Replace the pending OTP subject to persisted attempt and resend limits."""
    policy = _policy(request)
    _rate_limit(
        session,
        request,
        settings,
        policy,
        category="otp_resend",
        subject=body.challenge_id,
        limit=policy.otp_rate_limit,
    )
    challenge = session.get(LoginOtpChallenge, body.challenge_id)
    if (
        challenge is None
        or challenge.consumed_at is not None
        or challenge.revoked_at is not None
        or is_expired(challenge.expires_at)
    ):
        raise HTTPException(status_code=404, detail="Challenge not found.")
    user = session.get(User, challenge.user_id)
    if user is None or not user.active:
        raise HTTPException(status_code=404, detail="Challenge not found.")
    now = utc_now()
    sent_at = challenge.last_sent_at
    if sent_at.tzinfo is None:
        sent_at = sent_at.replace(tzinfo=now.tzinfo)
    if (now - sent_at).total_seconds() < policy.otp_resend_cooldown_seconds:
        raise HTTPException(status_code=429, detail="OTP resend cooldown is active.")
    otp = create_otp(policy.otp_length)
    resent = session.execute(
        update(LoginOtpChallenge)
        .where(
            LoginOtpChallenge.id == challenge.id,
            LoginOtpChallenge.consumed_at.is_(None),
            LoginOtpChallenge.revoked_at.is_(None),
            LoginOtpChallenge.expires_at > now,
            LoginOtpChallenge.last_sent_at
            <= now - timedelta(seconds=policy.otp_resend_cooldown_seconds),
        )
        .values(
            code_hash=hash_opaque_token(otp, _pepper(settings)),
            expires_at=now + timedelta(seconds=policy.otp_lifetime_seconds),
            attempt_count=0,
            last_sent_at=now,
        )
        .execution_options(synchronize_session=False)
    )
    if resent.rowcount != 1:
        raise HTTPException(status_code=429, detail="OTP resend cooldown is active.")
    _send_email_or_502(
        request,
        settings,
        to=user.email,
        subject="Etaxfiler login verification",
        text=f"Your login verification code is {otp}. It expires in five minutes.",
    )
    session.commit()
    return OtpChallengeResponse(
        challenge_id=challenge.id,
        masked_destination=_mask_email(user.email),
        expires_in_seconds=policy.otp_lifetime_seconds,
    )


@router.post("/refresh", response_model=AccessTokenResponse)
def refresh_session(
    request: Request,
    response: Response,
    session: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> AccessTokenResponse:
    """Rotate a refresh token once and revoke its family if reuse is detected."""
    _check_cookie_origin(request, settings)
    policy = _policy(request)
    signing_key = _signing_key(settings)
    token = request.cookies.get("refresh_token")
    if not token:
        raise HTTPException(status_code=401, detail="Refresh session required.")
    token_hash = hash_opaque_token(token, _pepper(settings))
    current = session.scalar(
        select(RefreshSession).where(RefreshSession.token_hash == token_hash)
    )
    if current is None:
        raise HTTPException(status_code=401, detail="Invalid refresh session.")
    if current.revoked_at is not None:
        session.execute(
            update(RefreshSession)
            .where(RefreshSession.family_id == current.family_id)
            .values(revoked_at=utc_now())
        )
        session.commit()
        raise HTTPException(status_code=401, detail="Refresh token reuse detected.")
    now = utc_now()
    rotated = session.execute(
        update(RefreshSession)
        .where(
            RefreshSession.id == current.id,
            RefreshSession.revoked_at.is_(None),
            RefreshSession.expires_at > now,
        )
        .values(revoked_at=now)
        .execution_options(synchronize_session=False)
    )
    if rotated.rowcount != 1:
        session.execute(
            update(RefreshSession)
            .where(RefreshSession.family_id == current.family_id)
            .values(revoked_at=now)
        )
        session.commit()
        raise HTTPException(status_code=401, detail="Refresh token reuse detected.")
    user = session.get(User, current.user_id)
    if user is None or not user.active or is_expired(current.expires_at):
        current.revoked_at = utc_now()
        session.commit()
        raise HTTPException(status_code=401, detail="Invalid refresh session.")

    next_token = secrets.token_urlsafe(48)
    next_session = RefreshSession(
        id=str(uuid.uuid4()),
        user_id=user.id,
        family_id=current.family_id,
        token_hash=hash_opaque_token(next_token, _pepper(settings)),
        expires_at=utc_now() + timedelta(seconds=policy.jwt_refresh_lifetime_seconds),
    )
    current.replaced_by_id = next_session.id
    session.add(next_session)
    session.commit()
    access_token = create_access_token(
        user.id, user.must_change_password, signing_key, policy
    )
    _set_refresh_cookie(response, next_token, policy)
    return AccessTokenResponse(
        access_token=access_token,
        expires_in=policy.jwt_access_lifetime_seconds,
    )


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(
    request: Request,
    response: Response,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> Response:
    """Revoke the current refresh session and clear its HTTP-only cookie."""
    _check_cookie_origin(request, settings)
    token = request.cookies.get("refresh_token")
    if token:
        token_hash = hash_opaque_token(token, _pepper(settings))
        refresh = session.scalar(
            select(RefreshSession).where(
                RefreshSession.token_hash == token_hash,
                RefreshSession.user_id == user.id,
            )
        )
        if refresh is not None and refresh.revoked_at is None:
            refresh.revoked_at = utc_now()
            session.commit()
    response.delete_cookie(
        key="refresh_token",
        path="/auth",
        secure=True,
        httponly=True,
        samesite="strict",
    )
    response.status_code = status.HTTP_204_NO_CONTENT
    return response


@router.get("/me", response_model=CurrentUserResponse)
def read_current_user(user: User = Depends(get_current_user)) -> CurrentUserResponse:
    """Return the current authenticated administrator's public profile."""
    return CurrentUserResponse(
        id=user.id,
        email=user.email,
        role=user.role,
        active=user.active,
        must_change_password=user.must_change_password,
    )


@router.post("/invitations", response_model=InvitationResponse, status_code=201)
def create_invitation(
    body: InvitationRequest,
    request: Request,
    actor: User = Depends(require_superadmin),
    session: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> InvitationResponse:
    """Invite a payroll administrator using a hashed, seven-day registration token."""
    policy = _policy(request)
    email = _normalize_email(body.email)
    _rate_limit(session, request, settings, policy, category="invitation", subject=actor.id, limit=policy.invitation_rate_limit)
    if session.scalar(select(User.id).where(User.email == email)) is not None:
        raise HTTPException(status_code=409, detail="An account already exists for this email.")

    now = utc_now()
    session.execute(
        update(Invitation)
        .where(
            Invitation.email == email,
            Invitation.consumed_at.is_(None),
            Invitation.revoked_at.is_(None),
        )
        .values(revoked_at=now)
    )
    token = secrets.token_urlsafe(32)
    invitation = Invitation(
        id=str(uuid.uuid4()),
        email=email,
        token_hash=hash_opaque_token(token, _pepper(settings)),
        invited_by=actor.id,
        expires_at=now + timedelta(seconds=policy.invitation_lifetime_seconds),
    )
    session.add(invitation)
    session.flush()
    base_url = (settings.app_base_url or "").rstrip("/")
    if not base_url:
        session.rollback()
        raise HTTPException(status_code=503, detail="Invitation delivery is not configured.")
    link = f"{base_url}/register?token={quote(token)}"
    try:
        send_transactional_email(
            settings=settings,
            client=request.app.state.email_http_client,
            to=email,
            subject="Etaxfiler administrator invitation",
            text=f"Register as a payroll administrator: {link}",
        )
    except (httpx.HTTPError, RuntimeError) as exc:
        session.rollback()
        logger.warning("Transactional email delivery failed", extra={"category": "invitation"})
        raise HTTPException(status_code=502, detail="Email delivery failed.") from exc
    session.commit()
    return InvitationResponse(
        id=invitation.id,
        email=invitation.email,
        expires_at=invitation.expires_at,
        status="pending",
    )


@router.get(
    "/invitations",
    response_model=list[InvitationResponse],
    dependencies=[Depends(require_superadmin)],
)
def list_invitations(
    session: Session = Depends(get_db),
) -> list[InvitationResponse]:
    """List outstanding and expired invitations for the admin console."""
    invitations = list(
        session.scalars(
            select(Invitation)
            .where(Invitation.consumed_at.is_(None))
            .order_by(Invitation.created_at.desc())
        )
    )
    return [
        InvitationResponse(
            id=item.id,
            email=item.email,
            expires_at=item.expires_at,
            status=(
                "revoked"
                if item.revoked_at is not None
                else "expired"
                if is_expired(item.expires_at)
                else "pending"
            ),
        )
        for item in invitations
    ]


@router.delete(
    "/invitations/{invitation_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(require_superadmin)],
)
def revoke_invitation(
    invitation_id: str,
    session: Session = Depends(get_db),
) -> Response:
    """Revoke an invitation that has not already been accepted."""
    invitation = session.get(Invitation, invitation_id)
    if invitation is None:
        raise HTTPException(status_code=404, detail="Invitation not found.")
    if invitation.consumed_at is not None:
        raise HTTPException(status_code=409, detail="Invitation has already been accepted.")
    if invitation.revoked_at is None:
        invitation.revoked_at = utc_now()
        session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/register", response_model=AdminResponse, status_code=201)
def register_admin(
    body: RegistrationRequest,
    request: Request,
    session: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> AdminResponse:
    """Accept a single-use invitation and create only a payroll_admin account."""
    policy = _policy(request)
    _rate_limit(session, request, settings, policy, category="invitation_register", subject="register", limit=policy.invitation_rate_limit)
    invitation = session.scalar(
        select(Invitation).where(
            Invitation.token_hash == hash_opaque_token(body.token, _pepper(settings))
        )
    )
    if (
        invitation is None
        or invitation.consumed_at is not None
        or invitation.revoked_at is not None
        or is_expired(invitation.expires_at)
    ):
        raise HTTPException(status_code=400, detail="Invalid or expired invitation.")
    if session.scalar(select(User.id).where(User.email == invitation.email)) is not None:
        raise HTTPException(status_code=409, detail="An account already exists for this email.")

    now = utc_now()
    claimed = session.execute(
        update(Invitation)
        .where(
            Invitation.id == invitation.id,
            Invitation.consumed_at.is_(None),
            Invitation.revoked_at.is_(None),
            Invitation.expires_at > now,
        )
        .values(consumed_at=now)
        .execution_options(synchronize_session=False)
    )
    if claimed.rowcount != 1:
        session.rollback()
        raise HTTPException(status_code=400, detail="Invalid or expired invitation.")
    user = User(
        id=str(uuid.uuid4()),
        email=invitation.email,
        password_hash=hash_password(body.password, policy),
        role="payroll_admin",
        active=True,
    )
    session.add(user)
    session.commit()
    return AdminResponse(
        id=user.id,
        email=user.email,
        role="payroll_admin",
        active=True,
        must_change_password=False,
        created_at=user.created_at,
    )


@router.get(
    "/admins",
    response_model=list[AdminResponse],
    dependencies=[Depends(require_superadmin)],
)
def list_admins(
    session: Session = Depends(get_db),
) -> list[AdminResponse]:
    """List administrator accounts without exposing hashes or session data."""
    users = session.scalars(
        select(User).order_by(User.created_at.desc(), User.email.asc())
    )
    return [
        AdminResponse(
            id=user.id,
            email=user.email,
            role=user.role,
            active=user.active,
            must_change_password=user.must_change_password,
            created_at=user.created_at,
        )
        for user in users
    ]


@router.patch("/admins/{admin_id}", response_model=AdminResponse)
def update_admin_status(
    admin_id: str,
    body: AdminStatusUpdate,
    actor: User = Depends(require_superadmin),
    session: Session = Depends(get_db),
) -> AdminResponse:
    """Activate or deactivate a payroll admin but never the superadmin or actor."""
    admin = session.get(User, admin_id)
    if admin is None:
        raise HTTPException(status_code=404, detail="Administrator not found.")
    if admin.id == actor.id or admin.role != "payroll_admin":
        raise HTTPException(status_code=403, detail="This administrator cannot be changed.")
    admin.active = body.active
    admin.updated_at = utc_now()
    if not body.active:
        session.execute(
            update(RefreshSession)
            .where(
                RefreshSession.user_id == admin.id,
                RefreshSession.revoked_at.is_(None),
            )
            .values(revoked_at=utc_now())
        )
    session.commit()
    return AdminResponse(
        id=admin.id,
        email=admin.email,
        role=admin.role,
        active=admin.active,
        must_change_password=admin.must_change_password,
        created_at=admin.created_at,
    )


@router.post("/password-reset/request")
def request_password_reset(
    body: PasswordResetRequest,
    request: Request,
    session: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> dict[str, str]:
    """Request a single-use reset link without revealing whether an account exists."""
    policy = _policy(request)
    email = _normalize_email(body.email)
    _rate_limit(session, request, settings, policy, category="password_reset", subject=email, limit=policy.reset_rate_limit)
    user = session.scalar(select(User).where(User.email == email, User.active.is_(True)))
    if user is not None and settings.app_base_url:
        token = secrets.token_urlsafe(32)
        now = utc_now()
        session.execute(
            update(PasswordResetToken)
            .where(
                PasswordResetToken.user_id == user.id,
                PasswordResetToken.consumed_at.is_(None),
            )
            .values(consumed_at=now)
        )
        reset = PasswordResetToken(
            id=str(uuid.uuid4()),
            user_id=user.id,
            token_hash=hash_opaque_token(token, _pepper(settings)),
            expires_at=now + timedelta(seconds=policy.reset_lifetime_seconds),
        )
        session.add(reset)
        session.flush()
        link = f"{settings.app_base_url.rstrip('/')}/reset-password?token={quote(token)}"
        try:
            send_transactional_email(
                settings=settings,
                client=request.app.state.email_http_client,
                to=user.email,
                subject="Etaxfiler password reset",
                text=f"Reset your password using this single-use link: {link}",
            )
            session.commit()
        except (httpx.HTTPError, RuntimeError):
            session.rollback()
            logger.warning("Transactional email delivery failed", extra={"category": "password_reset"})
    elif user is not None:
        logger.warning(
            "Password reset email unavailable because APP_BASE_URL is not configured",
            extra={"category": "password_reset"},
        )
    return {"message": _GENERIC_RESET_MESSAGE}


@router.post("/password-reset/confirm", status_code=status.HTTP_204_NO_CONTENT)
def confirm_password_reset(
    body: PasswordResetConfirm,
    request: Request,
    session: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> Response:
    """Consume a reset token and revoke the user's refresh sessions."""
    policy = _policy(request)
    _rate_limit(session, request, settings, policy, category="password_reset_confirm", subject="confirm", limit=policy.reset_rate_limit)
    reset = session.scalar(
        select(PasswordResetToken).where(
            PasswordResetToken.token_hash
            == hash_opaque_token(body.token, _pepper(settings))
        )
    )
    if reset is None or reset.consumed_at is not None or is_expired(reset.expires_at):
        raise HTTPException(status_code=400, detail="Invalid or expired reset token.")
    user = session.get(User, reset.user_id)
    if user is None or not user.active:
        raise HTTPException(status_code=400, detail="Invalid or expired reset token.")
    now = utc_now()
    claimed = session.execute(
        update(PasswordResetToken)
        .where(
            PasswordResetToken.id == reset.id,
            PasswordResetToken.consumed_at.is_(None),
            PasswordResetToken.expires_at > now,
        )
        .values(consumed_at=now)
        .execution_options(synchronize_session=False)
    )
    if claimed.rowcount != 1:
        session.rollback()
        raise HTTPException(status_code=400, detail="Invalid or expired reset token.")
    user.password_hash = hash_password(body.new_password, policy)
    user.must_change_password = False
    user.updated_at = utc_now()
    session.execute(
        update(RefreshSession)
        .where(RefreshSession.user_id == user.id, RefreshSession.revoked_at.is_(None))
        .values(revoked_at=utc_now())
    )
    session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/password/change", response_model=CurrentUserResponse)
def change_password(
    body: PasswordChangeRequest,
    request: Request,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_db),
) -> CurrentUserResponse:
    """Change a password, including the required first change for a bootstrap account."""
    policy = _policy(request)
    if not user.must_change_password:
        if body.current_password is None or not verify_password(
            body.current_password, user.password_hash, policy
        ):
            raise HTTPException(status_code=401, detail="Current password is incorrect.")
    user.password_hash = hash_password(body.new_password, policy)
    user.must_change_password = False
    user.updated_at = utc_now()
    session.execute(
        update(RefreshSession)
        .where(RefreshSession.user_id == user.id, RefreshSession.revoked_at.is_(None))
        .values(revoked_at=utc_now())
    )
    session.commit()
    return CurrentUserResponse(
        id=user.id,
        email=user.email,
        role=user.role,
        active=user.active,
        must_change_password=False,
    )
