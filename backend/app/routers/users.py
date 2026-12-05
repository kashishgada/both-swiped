"""User endpoint (SPEC 7): create a user, or return the existing one by name.

There is no auth in M0-M4 (SPEC 1), so a "user" is just a name. The endpoint is
create-or-return by name because users.name is UNIQUE and the frontend simply
wants a stable id for whoever is playing, whether or not they have played before.
"""

from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, Depends, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session as OrmSession

from .. import models
from ..deps import get_db
from ..schemas import UserCreate, UserResponse

router = APIRouter(prefix="/users", tags=["users"])


@router.post("", response_model=UserResponse)
def create_or_get_user(
    payload: UserCreate,
    response: Response,
    db: OrmSession = Depends(get_db),
) -> models.User:
    """Return the user with this name, creating it if new.

    Idempotent by name: calling it twice with "Ada" returns the same user. A
    brand-new user gets 201 Created; an existing one gets 200 OK, so the caller
    can tell which happened.
    """
    existing = db.scalar(select(models.User).where(models.User.name == payload.name))
    if existing is not None:
        return existing  # 200 OK (default)

    user = models.User(name=payload.name, created_at=datetime.now())
    db.add(user)
    db.commit()
    db.refresh(user)  # load the DB-assigned id onto the instance
    response.status_code = status.HTTP_201_CREATED
    return user
