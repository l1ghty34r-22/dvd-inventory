from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Depends, Form, HTTPException, Request, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy import select

from app import demo, lockout, ratelimit, two_factor
from app.config import settings
from app.deps import CurrentUser, DbSession, no_demo
from app.models import User
from app.ratelimit import per_ip, per_user
from app.schemas import (
    EmailChange,
    Message,
    PasswordChange,
    PasswordConfirm,
    RecoveryCodes,
    Token,
    TwoFactorCode,
    TwoFactorDisable,
    TwoFactorSetup,
    UserCreate,
    UserOut,
)
from app.security import create_access_token, hash_password, verify_password

router = APIRouter(prefix="/api/auth", tags=["auth"])

# Changing email, password or two-factor needs the password: limit tries per user, so a stolen
# login token can't be used to guess it.
ACCOUNT_CHANGES = Depends(per_user("account", 10, 900))
NO_DEMO = Depends(no_demo)

# The log-in page looks for this exact message to show the code box.
TWO_FACTOR_REQUIRED = "Two-factor code required"
EMAIL_NOT_VERIFIED = "Please confirm your email first"
SAME_PASSWORD = "Your new password can't be the same as your current one."


def _check_password(user: User, password: str) -> None:
    if not verify_password(password, user.password_hash):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Incorrect password")


def _use_second_factor(user: User, code: str) -> bool:
    """True if `code` is a valid authenticator code (not used before) or an unused recovery
    code. Records the use so neither can be replayed. The caller commits."""
    if user.totp_secret:
        step = two_factor.matching_step(user.totp_secret, code)
        if step is not None and (user.totp_last_step is None or step > user.totp_last_step):
            user.totp_last_step = step
            return True
    hashed = two_factor.hash_recovery_code(code)
    remaining = list(user.recovery_codes or [])
    if hashed in remaining:
        remaining.remove(hashed)
        user.recovery_codes = remaining
        return True
    return False


@router.post(
    "/register",
    response_model=UserOut,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(per_ip("register", 10, 3600))],
)
def register(
    payload: UserCreate, request: Request, db: DbSession, background: BackgroundTasks
) -> User:
    """Create the account and email a link to confirm the address; logging in waits for it."""
    from app.routers.account import require_mail, send_confirmation

    require_mail()
    email = payload.email.lower()
    if db.scalar(select(User).where(User.email == email)) is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, "Email already registered")
    user = User(email=email, password_hash=hash_password(payload.password), email_verified=False)
    db.add(user)
    db.flush()
    send_confirmation(db, user, email, request, background)
    db.commit()
    return user


@router.post("/login", response_model=Token, dependencies=[Depends(per_ip("login", 30, 300))])
def login(
    form: Annotated[OAuth2PasswordRequestForm, Depends()],
    db: DbSession,
    otp: Annotated[str | None, Form(description="Two-factor code, if turned on")] = None,
) -> Token:
    # The OAuth2 form calls the field "username"; we use the email there.
    email = form.username.lower()
    # Per account as well as per address, so spreading guesses over many addresses doesn't help.
    ratelimit.check("login-email", email, 10, 300)
    user = db.scalar(select(User).where(User.email == email))
    if user is None:
        # Say so plainly so the page can point people to sign-up. Registering already reveals
        # whether an email is taken, so this gives nothing extra away.
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No account found for that email",
        )
    lockout.check_not_locked(user)
    if not verify_password(form.password, user.password_hash):
        _fail(user, db, "Incorrect password")
    if not user.email_verified:
        # Right password, but the address was never confirmed. Not a failed attempt.
        raise HTTPException(status.HTTP_403_FORBIDDEN, EMAIL_NOT_VERIFIED)
    if user.totp_enabled:
        if not otp:
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, TWO_FACTOR_REQUIRED)
        if not _use_second_factor(user, otp):
            _fail(user, db, "Incorrect two-factor code")
    lockout.clear(user)
    db.commit()
    return Token(access_token=create_access_token(user.id, user.token_version or 0))


@router.post(
    "/demo",
    response_model=Token,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(per_ip("demo", 5, 3600))],
)
def start_demo(db: DbSession) -> Token:
    """Make a fresh demo account with a sample shelf and log straight in (see app/demo.py)."""
    if not settings.demo_enabled:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "The demo is switched off.")
    # In total as well as per address: each demo account can send a few paid-for photos.
    ratelimit.check("demo-all", "everyone", 200, 86400)
    user = demo.create(db)
    return Token(access_token=create_access_token(user.id, user.token_version or 0))


def _fail(user: User, db, message: str) -> None:
    """Count a wrong password or code, then refuse (with the lock message if it just locked)."""
    locked = lockout.record_failure(user)
    db.commit()
    if locked is not None:
        raise locked
    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail=message,
        headers={"WWW-Authenticate": "Bearer"},
    )


@router.get("/me", response_model=UserOut)
def me(user: CurrentUser) -> User:
    return user


@router.post("/email", response_model=Message, dependencies=[NO_DEMO, ACCOUNT_CHANGES])
def change_email(
    payload: EmailChange,
    user: CurrentUser,
    request: Request,
    db: DbSession,
    background: BackgroundTasks,
) -> Message:
    """Email a link to the new address; the email only changes once that link is clicked."""
    from app.routers.account import require_mail, send_confirmation

    _check_password(user, payload.password)
    new_email = payload.new_email.lower()
    if new_email == user.email:
        raise HTTPException(422, "That's already your email.")
    if db.scalar(select(User).where(User.email == new_email)) is not None:
        raise HTTPException(
            status.HTTP_409_CONFLICT, "That email is already used by another account"
        )
    require_mail()
    send_confirmation(db, user, new_email, request, background, changing=True)
    db.commit()
    return Message(
        message=f"We've sent a link to {new_email}. Your email changes once you click it."
    )


@router.post("/password", response_model=Token, dependencies=[NO_DEMO, ACCOUNT_CHANGES])
def change_password(payload: PasswordChange, user: CurrentUser, db: DbSession) -> Token:
    """Change the password and sign out every other device. Returns a fresh token for this one."""
    _check_password(user, payload.current_password)
    if verify_password(payload.new_password, user.password_hash):
        raise HTTPException(422, SAME_PASSWORD)
    user.password_hash = hash_password(payload.new_password)
    user.token_version = (user.token_version or 0) + 1
    db.commit()
    return Token(access_token=create_access_token(user.id, user.token_version))


@router.post("/2fa/setup", response_model=TwoFactorSetup, dependencies=[NO_DEMO, ACCOUNT_CHANGES])
def start_two_factor(payload: PasswordConfirm, user: CurrentUser, db: DbSession) -> TwoFactorSetup:
    """Make a new secret to scan. It only takes effect once confirmed with /2fa/enable."""
    _check_password(user, payload.password)
    if user.totp_enabled:
        raise HTTPException(status.HTTP_409_CONFLICT, "Two-factor authentication is already on")
    user.totp_secret = two_factor.new_secret()
    user.totp_last_step = None
    db.commit()
    uri = two_factor.otpauth_uri(user.totp_secret, user.email)
    return TwoFactorSetup(
        secret=user.totp_secret, otpauth_uri=uri, qr_svg=two_factor.qr_svg_data_uri(uri)
    )


@router.post("/2fa/enable", response_model=RecoveryCodes, dependencies=[NO_DEMO, ACCOUNT_CHANGES])
def enable_two_factor(payload: TwoFactorCode, user: CurrentUser, db: DbSession) -> RecoveryCodes:
    """Turn 2FA on once the app shows a matching code. Returns the recovery codes, once."""
    if user.totp_enabled:
        raise HTTPException(status.HTTP_409_CONFLICT, "Two-factor authentication is already on")
    if not user.totp_secret:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Start the set-up first")
    step = two_factor.matching_step(user.totp_secret, payload.code)
    if step is None:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST, "That code doesn't match. Try the newest one."
        )
    codes = two_factor.new_recovery_codes()
    user.totp_enabled = True
    user.totp_last_step = step
    user.recovery_codes = [two_factor.hash_recovery_code(c) for c in codes]
    db.commit()
    return RecoveryCodes(recovery_codes=codes)


@router.post("/2fa/disable", response_model=UserOut, dependencies=[NO_DEMO, ACCOUNT_CHANGES])
def disable_two_factor(payload: TwoFactorDisable, user: CurrentUser, db: DbSession) -> User:
    _check_password(user, payload.password)
    if not user.totp_enabled:
        return user
    if not _use_second_factor(user, payload.code):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Incorrect two-factor code")
    user.totp_enabled = False
    user.totp_secret = None
    user.totp_last_step = None
    user.recovery_codes = None
    db.commit()
    return user
