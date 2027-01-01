from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select

from app import requests
from app.api import views
from app.deps import CurrentUser, Db
from app.models import Request
from app.schemas import DecisionIn, RequestDetail, RequestOut

router = APIRouter(prefix="/api/requests", tags=["requests"])


def _find(number: int, db: Db, user: CurrentUser) -> Request:
    # Locked, so that two decisions at the same moment are made one after the other.
    request = db.scalar(
        select(Request)
        .where(Request.number == number, requests.visible(user))
        .with_for_update(of=Request)
    )
    if request is None:
        raise HTTPException(404, "No such request")
    return request


Found = Annotated[Request, Depends(_find)]


def _mine(request: Found, user: CurrentUser) -> Request:
    if request.user_id != user.id:
        raise HTTPException(403, "Only the person who made this request can do this")
    return request


Mine = Annotated[Request, Depends(_mine)]


@router.get("")
def list_requests(db: Db, user: CurrentUser) -> list[RequestOut]:
    found = db.scalars(
        select(Request).where(requests.visible(user)).order_by(Request.number.desc()).limit(100)
    )
    return [views.summary(request, user) for request in found]


@router.get("/{number}")
def get_request(request: Found, db: Db, user: CurrentUser) -> RequestDetail:
    return views.detail(db, request, user)


@router.post("/{number}/submit")
def submit(request: Mine, db: Db, user: CurrentUser) -> RequestDetail:
    requests.submit(request)
    db.commit()
    return views.detail(db, request, user)


@router.post("/{number}/withdraw")
def withdraw(request: Mine, db: Db, user: CurrentUser) -> RequestDetail:
    requests.withdraw(request)
    db.commit()
    return views.detail(db, request, user)


@router.post("/{number}/decide")
def decide(request: Found, body: DecisionIn, db: Db, user: CurrentUser) -> RequestDetail:
    requests.decide(request, user, body.approve, (body.note or "").strip() or None)
    db.commit()
    return views.detail(db, request, user)
