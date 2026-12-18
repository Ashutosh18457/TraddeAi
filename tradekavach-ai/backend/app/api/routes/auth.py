from datetime import datetime, timedelta
from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials
from sqlalchemy.orm import Session

from app.api.deps import bearer_scheme, get_current_user
from app.core.config import settings
from app.core.database import get_db
from app.core.rate_limit import rate_limiter
from app.core.security import (
    create_access_token,
    decode_access_token,
    generate_reset_token,
    hash_password,
    hash_token,
    verify_password,
)
from app.models.entities import PasswordResetToken, RiskRule, User, UserConsentRecord, UserSession
from app.schemas.auth import (
    ChangePasswordRequest,
    LoginRequest,
    PasswordResetConfirmRequest,
    PasswordResetRequest,
    ProfileUpdateRequest,
    RegisterRequest,
    TokenResponse,
    UserProfileResponse,
)
from app.services.audit import record_audit_event

router = APIRouter(prefix="/auth", tags=["Authentication"])


@router.post("/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
def register(payload: RegisterRequest, request: Request, db: Session = Depends(get_db)):
    """Register a new trader account, record explicit non-advisory consent, and issue a session token."""
    if not payload.accept_non_advisory_terms:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Explicit acceptance of non-advisory and privacy terms is required.",
        )

    existing = db.query(User).filter(User.email == payload.email.lower()).first()
    if existing:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Email is already registered.")

    user = User(
        email=payload.email.lower(),
        full_name=payload.full_name.strip(),
        password_hash=hash_password(payload.password),
        role="trader",
        preferred_language=payload.preferred_language,
    )
    db.add(user)
    db.flush()

    db.add(RiskRule(user_id=user.id))
    db.add(
        UserConsentRecord(
            user_id=user.id,
            consent_type="NON_ADVISORY_AND_DATA_PROCESSING",
            consent_version="v1.0",
            granted=True,
        )
    )

    token, jti, expires_at = create_access_token(user.id, user.role)
    db.add(UserSession(user_id=user.id, token_jti=jti, expires_at=expires_at))
    db.commit()
    db.refresh(user)

    ip = request.client.host if request.client else None
    record_audit_event(db, action="USER_REGISTERED", user_id=user.id, resource_type="user", resource_id=user.id, ip_address=ip)

    return TokenResponse(access_token=token, expires_at=expires_at, user=UserProfileResponse.model_validate(user))


@router.post("/login", response_model=TokenResponse)
def login(payload: LoginRequest, request: Request, db: Session = Depends(get_db)):
    """Authenticate an existing user with progressive lockout and rate limiting."""
    ip = request.client.host if request.client else "unknown"
    email_norm = payload.email.lower()
    rate_limiter.check(f"login:{ip}:{email_norm}", limit=15, window_seconds=300)

    user = db.query(User).filter(User.email == email_norm).first()
    now = datetime.utcnow()

    if user and user.locked_until and user.locked_until > now:
        record_audit_event(db, action="USER_LOGIN_BLOCKED_LOCKED", user_id=user.id, ip_address=ip)
        raise HTTPException(
            status_code=status.HTTP_423_LOCKED,
            detail="Account temporarily locked due to repeated failed login attempts. Try again later.",
        )

    if not user or not verify_password(payload.password, user.password_hash):
        if user:
            user.failed_login_attempts += 1
            if user.failed_login_attempts >= settings.lockout_max_failed_attempts:
                user.locked_until = now + timedelta(minutes=settings.lockout_duration_minutes)
                db.commit()
                record_audit_event(db, action="ACCOUNT_LOCKED", user_id=user.id, ip_address=ip)
            else:
                db.commit()
                record_audit_event(db, action="USER_LOGIN_FAILED", user_id=user.id, ip_address=ip)
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid email or password.")

    if not user.is_active:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Account is deactivated.")

    user.failed_login_attempts = 0
    user.locked_until = None
    ua = (request.headers.get("user-agent") or "")[:255]
    token, jti, expires_at = create_access_token(user.id, user.role)
    db.add(UserSession(user_id=user.id, token_jti=jti, expires_at=expires_at, ip_address=ip, user_agent=ua))
    db.commit()

    record_audit_event(db, action="USER_LOGIN", user_id=user.id, resource_type="session", resource_id=jti, ip_address=ip)

    return TokenResponse(access_token=token, expires_at=expires_at, user=UserProfileResponse.model_validate(user))


@router.post("/logout")
def logout(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Revoke the active JWT session."""
    if credentials:
        payload = decode_access_token(credentials.credentials)
        jti = payload.get("jti")
        session_row = db.query(UserSession).filter(UserSession.token_jti == jti, UserSession.user_id == current_user.id).first()
        if session_row:
            session_row.is_revoked = True
            db.commit()

    ip = request.client.host if request.client else None
    record_audit_event(db, action="USER_LOGOUT", user_id=current_user.id, ip_address=ip)
    return {"message": "Logged out successfully."}


@router.post("/logout-all")
def logout_all_devices(
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Revoke all active JWT sessions across all devices for the authenticated user."""
    revoked = (
        db.query(UserSession)
        .filter(UserSession.user_id == current_user.id, UserSession.is_revoked.is_(False))
        .update({"is_revoked": True})
    )
    db.commit()
    ip = request.client.host if request.client else None
    record_audit_event(db, action="USER_LOGOUT_ALL_DEVICES", user_id=current_user.id, ip_address=ip, metadata={"revoked_count": revoked})
    return {"message": "All active sessions revoked.", "revoked_count": revoked}


@router.post("/change-password")
def change_password(
    payload: ChangePasswordRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Change authenticated user password and revoke all prior sessions."""
    if not verify_password(payload.current_password, current_user.password_hash):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Current password is incorrect.")

    current_user.password_hash = hash_password(payload.new_password)
    db.query(UserSession).filter(UserSession.user_id == current_user.id).update({"is_revoked": True})
    db.commit()

    ip = request.client.host if request.client else None
    record_audit_event(db, action="PASSWORD_CHANGED", user_id=current_user.id, ip_address=ip)
    return {"message": "Password changed and all active sessions revoked."}


@router.get("/mfa/status")
def get_mfa_status(current_user: User = Depends(get_current_user)):
    """Report MFA readiness and enrollment status (TOTP architecture hook)."""
    return {
        "mfa_enabled": current_user.mfa_enabled,
        "supported_methods": ["TOTP_ARCHITECTURE_READY"],
        "note": "Authenticator-app TOTP enrollment requires an encrypted TOTP secret verification step.",
    }


@router.get("/me", response_model=UserProfileResponse)
def get_profile(current_user: User = Depends(get_current_user)):
    """Return authenticated user profile."""
    return current_user


@router.patch("/me", response_model=UserProfileResponse)
def update_profile(
    payload: ProfileUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Update authenticated user's profile fields."""
    if payload.full_name is not None:
        current_user.full_name = payload.full_name.strip()
    if payload.preferred_language is not None:
        current_user.preferred_language = payload.preferred_language
    db.commit()
    db.refresh(current_user)
    return current_user


@router.post("/password-reset/request")
def request_password_reset(payload: PasswordResetRequest, request: Request, db: Session = Depends(get_db)):
    """Generate a single-use password reset token.

    In production, integrate SMTP/transactional email delivery. In development mode only,
    returns the reset token for local testing convenience.
    """
    user = db.query(User).filter(User.email == payload.email.lower()).first()
    response = {"message": "If the account exists, password reset instructions have been issued."}
    if not user:
        return response

    raw_token, token_digest = generate_reset_token()
    reset_entry = PasswordResetToken(
        user_id=user.id,
        token_hash=token_digest,
        expires_at=datetime.utcnow() + timedelta(minutes=30),
    )
    db.add(reset_entry)
    db.commit()

    ip = request.client.host if request.client else None
    record_audit_event(db, action="PASSWORD_RESET_REQUESTED", user_id=user.id, ip_address=ip)

    if settings.app_env in ("development", "test"):
        response["dev_reset_token"] = raw_token
    return response


@router.post("/password-reset/confirm")
def confirm_password_reset(payload: PasswordResetConfirmRequest, request: Request, db: Session = Depends(get_db)):
    """Confirm password reset using a valid unconsumed token and revoke all prior sessions."""
    digest = hash_token(payload.token)
    entry = (
        db.query(PasswordResetToken)
        .filter(
            PasswordResetToken.token_hash == digest,
            PasswordResetToken.used_at.is_(None),
            PasswordResetToken.expires_at >= datetime.utcnow(),
        )
        .first()
    )
    if not entry:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid or expired reset token.")

    user = db.query(User).filter(User.id == entry.user_id).first()
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found.")

    user.password_hash = hash_password(payload.new_password)
    entry.used_at = datetime.utcnow()
    db.query(UserSession).filter(UserSession.user_id == user.id).update({"is_revoked": True})
    db.commit()

    ip = request.client.host if request.client else None
    record_audit_event(db, action="PASSWORD_RESET_COMPLETED", user_id=user.id, ip_address=ip)
    return {"message": "Password updated and all prior sessions revoked."}
