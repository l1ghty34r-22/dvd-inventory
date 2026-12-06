from typing import Annotated

from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.orm import Session

from app import demo
from app.database import get_db
from app.models import User
from app.security import decode_access_token

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/auth/login")

DbSession = Annotated[Session, Depends(get_db)]


def get_current_user(token: Annotated[str, Depends(oauth2_scheme)], db: DbSession) -> User:
    decoded = decode_access_token(token)
    user = db.get(User, decoded[0]) if decoded is not None else None
    # A password change bumps token_version, so older tokens (other devices) stop working.
    if user is None or decoded[1] != (user.token_version or 0) or demo.is_expired(user):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired token",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]

DEMO_REFUSED = "The demo account can't do this. Create a free account to try it."


def no_demo(user: CurrentUser) -> None:
    """For email, password, two-factor and deleting: not something a demo account can change."""
    if user.is_demo:
        raise HTTPException(status.HTTP_403_FORBIDDEN, DEMO_REFUSED)
