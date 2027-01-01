from collections.abc import Iterator
from typing import Annotated

from fastapi import Depends, HTTPException, Request
from sqlalchemy.orm import Session

from app.db import session
from app.models import User
from app.security import read_token

COOKIE = "marginalia_session"


def get_db() -> Iterator[Session]:
    with session() as db:
        yield db


Db = Annotated[Session, Depends(get_db)]


def current_user(request: Request, db: Db) -> User:
    claims = read_token(request.cookies.get(COOKIE, ""))
    # Read on every request, so removing a user takes effect at once.
    user = db.get(User, claims["sub"]) if claims else None
    if user is None or not user.active:
        raise HTTPException(401, "Sign in to continue")
    return user


def librarian(user: Annotated[User, Depends(current_user)]) -> User:
    if not user.librarian:
        raise HTTPException(403, "Only a librarian can do this")
    return user


CurrentUser = Annotated[User, Depends(current_user)]
Librarian = Annotated[User, Depends(librarian)]
