"""What several endpoints share when they turn rows into answers."""

from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.library import GROUPS
from app.models import Document, Passage, Request, User
from app.requests import decisions_needed, may_decide
from app.schemas import ApprovalOut, RequestDetail, RequestOut, SourceOut
from app.search import readable


def sources(db: Session, user: User, passage_ids: set[str]) -> dict[str, SourceOut]:
    """Cited passages, as far as this person may read them today."""
    found = db.scalars(
        select(Passage)
        .join(Passage.document)
        .where(Passage.id.in_(passage_ids), readable(user))
        .options(joinedload(Passage.document).selectinload(Document.access))
    )
    return {passage.id: SourceOut.model_validate(passage) for passage in found}


def cited(pieces: list[dict]) -> set[str]:
    return {citation["passage"] for piece in pieces for citation in piece["citations"]}


def summary(request: Request, user: User) -> RequestOut:
    return RequestOut(
        number=request.number,
        kind=request.kind,
        title=request.title,
        status=request.status,
        amount=request.amount,
        person=request.user.name,
        mine=request.user_id == user.id,
        may_decide=may_decide(user, request),
        created_at=request.created_at,
        submitted_at=request.submitted_at,
    )


def detail(db: Session, request: Request, user: User) -> RequestDetail:
    approvals = decisions_needed(request) if request.status == "draft" else request.approvals
    places = [line["source"] for line in request.details.get("lines", []) if line["source"]]
    return RequestDetail(
        **summary(request, user).model_dump(),
        details=request.details,
        approvals=[
            ApprovalOut(
                who=db.get(User, a.user_id).name if a.user_id else GROUPS[a.group],
                reason=a.reason,
                decision=a.decision,
                decided_by=a.decided_by,
                decided_at=a.decided_at,
                note=a.note,
            )
            for a in approvals
        ],
        sources=sources(db, user, {place["passage"] for place in places}),
        # The question is private, so an approver does not get a link to it.
        question_id=request.question_id if request.user_id == user.id else None,
    )
