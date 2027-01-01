"""Requests to the company and the decisions they need.

    draft -- submit --> waiting -- all approve --> approved
      |                    |
      +--> withdrawn <-----+------ one declines --> declined

A ticket that needs no decision goes from draft straight to open. Only a person can submit: the
agent has no function for it. Who has to approve is decided here, by rules.
"""

from datetime import date

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.models import Approval, Request, Trip, User, now
from app.reimbursement import FINANCE_ABOVE, calculate, money

CATEGORIES = {
    "it": "IT service desk",
    "facilities": "Building and office",
    "hr": "HR team",
    "access": "Access to systems or data",
}
ALIVE = ("draft", "waiting", "approved")


class NotPossible(RuntimeError):
    """The message is for people."""


def prepare_reimbursement(
    db: Session, user: User, trip_id: str, question_id: str | None = None
) -> Request:
    trip = db.get(Trip, trip_id)
    if trip is None or trip.user_id != user.id:
        raise NotPossible("You have no trip with this number")
    if trip.ends_on > date.today():
        raise NotPossible("This trip has not ended yet")
    if not trip.expenses:
        raise NotPossible("No expenses are recorded for this trip")
    request = db.scalar(
        select(Request).where(Request.trip_id == trip.id, Request.status.in_(ALIVE))
    )
    if request and request.status != "draft":
        raise NotPossible(f"Request {request.number} for this trip is already {request.status}")
    details = calculate(db, trip, date.today())
    if request is None:
        request = Request(user_id=user.id, kind="reimbursement", trip_id=trip.id, status="draft")
    request.question_id = question_id or request.question_id
    request.title = f"Trip to {trip.city}, {trip.purpose}"
    request.details, request.amount = details, details["refunded"]
    db.add(request)
    db.flush()
    return request


def prepare_ticket(
    db: Session, user: User, category: str, title: str, text: str, question_id: str | None = None
) -> Request:
    if category not in CATEGORIES:
        raise NotPossible(f"The category has to be one of: {', '.join(CATEGORIES)}")
    if not title.strip() or not text.strip():
        raise NotPossible("A ticket needs a title and a description")
    request = Request(
        user_id=user.id,
        kind="ticket",
        title=title.strip()[:200],
        details={"category": category, "text": text.strip()},
        status="draft",
        question_id=question_id,
    )
    db.add(request)
    db.flush()
    return request


def decisions_needed(request: Request) -> list[Approval]:
    """Who has to agree before this request goes ahead."""
    needed = []
    manager, finance = request.user.manager_id, False
    if request.kind == "ticket":
        if request.details["category"] != "access":
            return []
        needed.append(Approval(user_id=manager, reason="Needs to know why you need the access"))
        needed.append(Approval(group="it", reason="Checks every new access to systems and data"))
    else:
        reason, details = "Approves every trip of the team", request.details
        if details["late_days"]:
            reason = f"Has to confirm why this is {details['late_days']} days late"
        needed.append(Approval(user_id=manager, reason=reason))
        if request.amount > FINANCE_ABOVE:
            finance = True
            text = f"Approves refunds above {money(FINANCE_ABOVE)}"
        elif details["policy_changed"]:
            finance = True
            text = "The policy has changed, so the amounts need a check"
        if finance:
            needed.append(Approval(group="finance", reason=text))
    if manager is None:  # the person at the top has no manager
        needed[0].group = "finance"
    for position, approval in enumerate(needed):
        approval.position = position
    return needed


def submit(request: Request) -> None:
    if request.status != "draft":
        raise NotPossible("This request was already submitted")
    request.approvals = decisions_needed(request)
    request.status = "waiting" if request.approvals else "open"
    request.submitted_at = now()


def withdraw(request: Request) -> None:
    if request.status not in ("draft", "waiting"):
        raise NotPossible(f"This request is already {request.status}")
    request.status, request.closed_at = "withdrawn", now()


def next_approval(request: Request) -> Approval | None:
    """Decisions are made one after the other, so finance does not check what a manager declines."""
    if request.status != "waiting":
        return None
    return next((approval for approval in request.approvals if approval.decision is None), None)


def may_decide(user: User, request: Request) -> bool:
    approval = next_approval(request)
    if approval is None or request.user_id == user.id:  # nobody decides about their own request
        return False
    return approval.user_id == user.id or approval.group in user.groups


def decide(request: Request, user: User, approve: bool, note: str | None) -> None:
    if not may_decide(user, request):
        raise NotPossible("This request is not waiting for your decision")
    if not approve and not note:
        raise NotPossible("Say why you decline, so that the person knows what to change")
    approval = next_approval(request)
    approval.decision = "approved" if approve else "declined"
    approval.decided_by, approval.decided_at, approval.note = user.name, now(), note
    if not approve:
        request.status, request.closed_at = "declined", now()
    elif next_approval(request) is None:
        done = "open" if request.kind == "ticket" else "approved"
        request.status, request.closed_at = done, now() if done == "approved" else None


def visible(user: User):
    """Requests this person may see: their own and those they decide or decided about."""
    involved = select(Approval.request_number).where(
        or_(Approval.user_id == user.id, Approval.group.in_(user.groups))
    )
    return or_(Request.user_id == user.id, Request.number.in_(involved))
