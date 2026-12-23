"""Authentication, invitation, and protected-route regression tests."""

from __future__ import annotations

import json
import re
from datetime import timedelta
from urllib.parse import parse_qs, urlparse

import httpx
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

import app.api.auth as auth_api
from app.core.config import Settings
from app.core.policies import load_security_policy
from app.db.models import LoginOtpChallenge, User, utc_now
from app.db.session import get_session_factory
from app.main import create_app
from app.services.auth_service import create_access_token, hash_password

_JWT_KEY = "test-jwt-signing-key-that-is-long-enough-0123456789"
_OTP_PEPPER = "test-otp-hmac-pepper-that-is-long-enough-0123456789"


def _build_auth_app(
    db_session: Session, email_outbox: list[dict[str, object]]
) -> tuple[object, httpx.Client, Settings]:
    """Build a secure test app with a mocked transactional email provider."""
    def email_handler(request: httpx.Request) -> httpx.Response:
        email_outbox.append(json.loads(request.content))
        return httpx.Response(200, json={"id": "email-test"}, request=request)

    settings = Settings(
        _env_file=None,
        jwt_signing_key=_JWT_KEY,
        otp_hmac_pepper=_OTP_PEPPER,
        resend_api_key="test-resend-key",
        resend_from="Etaxfiler <no-reply@example.test>",
        app_base_url="https://frontend.example.test",
        allowed_frontend_origins="https://frontend.example.test",
    )
    mail_client = httpx.Client(transport=httpx.MockTransport(email_handler))
    app = create_app(
        settings=settings,
        session_factory=get_session_factory(db_session.get_bind()),
        email_http_client=mail_client,
    )
    return app, mail_client, settings


def test_login_requires_single_use_otp_before_protected_access(
    db_session: Session,
) -> None:
    email_outbox: list[dict[str, object]] = []
    app, mail_client, settings = _build_auth_app(db_session, email_outbox)
    policy = load_security_policy(settings)
    user = User(
        id="auth-user-1",
        email="payroll@example.test",
        password_hash=hash_password("correct horse battery staple", policy),
        role="payroll_admin",
        active=True,
    )
    db_session.add(user)
    db_session.commit()

    with TestClient(app, base_url="https://testserver") as client:
        preflight = client.options(
            "/auth/refresh",
            headers={
                "Origin": "https://frontend.example.test",
                "Access-Control-Request-Method": "POST",
                "Access-Control-Request-Headers": "content-type",
            },
        )
        assert preflight.status_code == 200
        assert preflight.headers["access-control-allow-origin"] == "https://frontend.example.test"
        assert preflight.headers["access-control-allow-credentials"] == "true"
        rejected_preflight = client.options(
            "/auth/refresh",
            headers={
                "Origin": "https://untrusted.example.test",
                "Access-Control-Request-Method": "POST",
            },
        )
        assert "access-control-allow-origin" not in rejected_preflight.headers
        assert client.get("/runs").status_code == 401
        challenge_response = client.post(
            "/auth/login",
            json={
                "email": user.email,
                "password": "correct horse battery staple",
            },
        )
        assert challenge_response.status_code == 200
        assert "access_token" not in challenge_response.json()
        challenge_id = challenge_response.json()["challenge_id"]
        otp = re.search(r"code is (\d{6})", str(email_outbox[-1]["text"]))
        assert otp is not None

        wrong_code = "111111" if otp.group(1) != "111111" else "222222"
        assert client.post(
            "/auth/login/otp/verify",
            json={"challenge_id": challenge_id, "otp": wrong_code},
        ).status_code == 401
        verified = client.post(
            "/auth/login/otp/verify",
            json={"challenge_id": challenge_id, "otp": otp.group(1)},
        )
        assert verified.status_code == 200
        assert "HttpOnly" in verified.headers["set-cookie"]
        assert "Secure" in verified.headers["set-cookie"]
        assert client.get(
            "/runs",
            headers={"Authorization": f"Bearer {verified.json()['access_token']}"},
        ).status_code == 200
        assert client.post(
            "/auth/login/otp/verify",
            json={"challenge_id": challenge_id, "otp": otp.group(1)},
        ).status_code == 401

        old_refresh_token = client.cookies.get("refresh_token")
        assert old_refresh_token
        rotated = client.post(
            "/auth/refresh",
            headers={"Origin": "https://frontend.example.test"},
        )
        assert rotated.status_code == 200
        assert client.cookies.get("refresh_token") != old_refresh_token

        replay = client.post(
            "/auth/refresh",
            headers={
                "Origin": "https://frontend.example.test",
                "Cookie": f"refresh_token={old_refresh_token}",
            },
        )
        assert replay.status_code == 401
        assert client.post(
            "/auth/refresh",
            headers={"Origin": "https://frontend.example.test"},
        ).status_code == 401
    mail_client.close()


def test_invitation_is_single_use_and_deactivation_takes_effect_immediately(
    db_session: Session,
) -> None:
    email_outbox: list[dict[str, object]] = []
    app, mail_client, settings = _build_auth_app(db_session, email_outbox)
    policy = load_security_policy(settings)
    superadmin = User(
        id="auth-superadmin",
        email="root@example.test",
        password_hash=hash_password("superadmin password", policy),
        role="superadmin",
        active=True,
    )
    db_session.add(superadmin)
    db_session.commit()
    token = create_access_token(superadmin.id, False, _JWT_KEY, policy)
    headers = {"Authorization": f"Bearer {token}"}

    with TestClient(app, base_url="https://testserver") as client:
        invitation = client.post(
            "/auth/invitations",
            headers=headers,
            json={"email": "new-admin@example.test"},
        )
        assert invitation.status_code == 201
        assert "token" not in invitation.json()
        registration_token = parse_qs(
            urlparse(str(email_outbox[-1]["text"]).split(": ", 1)[1]).query
        )["token"][0]

        assert client.post(
            "/auth/register",
            json={"token": registration_token, "password": "a sufficiently long password", "role": "superadmin"},
        ).status_code == 422
        registered = client.post(
            "/auth/register",
            json={
                "token": registration_token,
                "password": "a sufficiently long password",
            },
        )
        assert registered.status_code == 201
        admin = registered.json()
        assert admin["role"] == "payroll_admin"
        assert client.post(
            "/auth/register",
            json={
                "token": registration_token,
                "password": "another sufficiently long password",
            },
        ).status_code == 400
        assert client.patch(
            f"/auth/admins/{superadmin.id}",
            headers=headers,
            json={"active": False},
        ).status_code == 403

        admin_token = create_access_token(admin["id"], False, _JWT_KEY, policy)
        deactivated = client.patch(
            f"/auth/admins/{admin['id']}",
            headers=headers,
            json={"active": False},
        )
        assert deactivated.status_code == 200
        assert deactivated.json()["active"] is False
        assert client.get(
            "/auth/me",
            headers={"Authorization": f"Bearer {admin_token}"},
        ).status_code == 401
        assert client.get("/employees/A111111111B/summary").status_code == 401
        assert client.get("/").status_code == 401
    mail_client.close()


def test_otp_resend_obeys_cooldown_and_invalidates_the_previous_code(
    db_session: Session, monkeypatch
) -> None:
    email_outbox: list[dict[str, object]] = []
    app, mail_client, settings = _build_auth_app(db_session, email_outbox)
    policy = load_security_policy(settings)
    user = User(
        id="auth-resend-user",
        email="resend@example.test",
        password_hash=hash_password("correct horse battery staple", policy),
        role="payroll_admin",
        active=True,
    )
    db_session.add(user)
    db_session.commit()
    codes = iter(("123456", "654321"))
    def deterministic_otp(length: int) -> str:
        assert length == policy.otp_length
        return next(codes)

    monkeypatch.setattr(auth_api, "create_otp", deterministic_otp)

    with TestClient(app, base_url="https://testserver") as client:
        challenge = client.post(
            "/auth/login",
            json={"email": user.email, "password": "correct horse battery staple"},
        ).json()
        first_code = "123456"
        assert client.post(
            "/auth/login/otp/resend",
            json={"challenge_id": challenge["challenge_id"]},
        ).status_code == 429
        stored = db_session.get(LoginOtpChallenge, challenge["challenge_id"])
        assert stored is not None
        stored.last_sent_at = utc_now() - timedelta(seconds=policy.otp_resend_cooldown_seconds + 1)
        db_session.commit()

        resent = client.post(
            "/auth/login/otp/resend",
            json={"challenge_id": challenge["challenge_id"]},
        )
        assert resent.status_code == 200
        assert resent.json()["challenge_id"] == challenge["challenge_id"]
        assert re.search(r"code is 654321", str(email_outbox[-1]["text"]))
        assert client.post(
            "/auth/login/otp/verify",
            json={"challenge_id": challenge["challenge_id"], "otp": first_code},
        ).status_code == 401
        assert client.post(
            "/auth/login/otp/verify",
            json={"challenge_id": challenge["challenge_id"], "otp": "654321"},
        ).status_code == 200
    mail_client.close()


def test_password_reset_response_is_generic_and_token_is_single_use(
    db_session: Session,
) -> None:
    email_outbox: list[dict[str, object]] = []
    app, mail_client, _ = _build_auth_app(db_session, email_outbox)
    policy = load_security_policy(Settings(_env_file=None))
    user = User(
        id="auth-reset-user",
        email="reset@example.test",
        password_hash=hash_password("old sufficiently long password", policy),
        role="payroll_admin",
        active=True,
    )
    db_session.add(user)
    db_session.commit()

    with TestClient(app, base_url="https://testserver") as client:
        known = client.post(
            "/auth/password-reset/request", json={"email": user.email}
        )
        unknown = client.post(
            "/auth/password-reset/request",
            json={"email": "missing@example.test"},
        )
        assert known.status_code == unknown.status_code == 200
        assert known.json() == unknown.json()
        reset_link = str(email_outbox[-1]["text"]).split(": ", 1)[1]
        reset_token = parse_qs(urlparse(reset_link).query)["token"][0]

        body = {
            "token": reset_token,
            "new_password": "new sufficiently long password",
        }
        assert client.post("/auth/password-reset/confirm", json=body).status_code == 204
        assert client.post("/auth/password-reset/confirm", json=body).status_code == 400
    mail_client.close()


def test_bootstrap_session_is_restricted_until_password_change(
    db_session: Session,
) -> None:
    email_outbox: list[dict[str, object]] = []
    app, mail_client, settings = _build_auth_app(db_session, email_outbox)
    policy = load_security_policy(settings)
    user = User(
        id="auth-bootstrap-user",
        email="bootstrap@example.test",
        password_hash=hash_password("temporary bootstrap password", policy),
        role="superadmin",
        active=True,
        must_change_password=True,
    )
    db_session.add(user)
    db_session.commit()

    with TestClient(app, base_url="https://testserver") as client:
        challenge = client.post(
            "/auth/login",
            json={"email": user.email, "password": "temporary bootstrap password"},
        ).json()
        code = re.search(r"code is (\d{6})", str(email_outbox[-1]["text"]))
        assert code is not None
        authenticated = client.post(
            "/auth/login/otp/verify",
            json={"challenge_id": challenge["challenge_id"], "otp": code.group(1)},
        )
        assert authenticated.status_code == 200
        headers = {
            "Authorization": f"Bearer {authenticated.json()['access_token']}"
        }
        assert client.get("/runs", headers=headers).status_code == 403
        changed = client.post(
            "/auth/password/change",
            headers=headers,
            json={"new_password": "a new bootstrap password"},
        )
        assert changed.status_code == 200
        assert changed.json()["must_change_password"] is False
        assert client.get("/runs", headers=headers).status_code == 200
    mail_client.close()
