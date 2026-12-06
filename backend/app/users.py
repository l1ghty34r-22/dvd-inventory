"""Removing a user and everything that belongs to them."""

from sqlalchemy import delete
from sqlalchemy.orm import Session

from app.models import EmailVerification, PasswordReset, PhotoScanJob, User


def delete_user(db: Session, user: User) -> None:
    """Delete the user, their shelf, picture, photo jobs and emailed links. The caller commits."""
    db.execute(delete(EmailVerification).where(EmailVerification.user_id == user.id))
    db.execute(delete(PasswordReset).where(PasswordReset.user_id == user.id))
    db.execute(delete(PhotoScanJob).where(PhotoScanJob.user_id == user.id))
    db.delete(user)  # the shelf and profile picture go with it (ORM cascade)
