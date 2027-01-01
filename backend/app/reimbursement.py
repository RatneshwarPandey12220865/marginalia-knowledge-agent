"""Works out what a trip is refunded, by the rules of the travel policy.

Money is calculated by code, never by a language model. Each rule names the sentence of the policy
it comes from. If that sentence is no longer in the current policy, the rule may be out of date, so
the request says so and goes to the finance team.
"""

from collections import defaultdict
from dataclasses import dataclass
from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ingest.passages import units
from app.models import Document, Expense, Passage, Trip

POLICY = "travel-policy"
CLASS_A = {"Mumbai", "Delhi", "Bengaluru", "Hyderabad", "Chennai"}
HOTEL = {"A": 7_500, "B": 5_000}
MEALS = {"A": 1_500, "B": 1_000}
RECEIPT_ABOVE = 500
DEADLINE = timedelta(days=30)
FINANCE_ABOVE = 50_000

# Exactly the words of the policy.
SOURCES = {
    "hotel": "We refund the room and breakfast, up to the limit of the city.",
    "meals": "The limit is INR 1,500 per day in class A cities, INR 1,000 per day in class B "
    "cities and INR 4,000 per day abroad.",
    "alcohol": "Alcohol is not refunded, even when it is on the same bill as a meal.",
    "customer": "The daily limit does not apply to meals with customers.",
    "receipt": "Without a receipt we cannot refund it.",
    "deadline": "Submit one reimbursement request per trip, within 30 days after your return.",
    "finance": "Requests above INR 50,000 also need the approval of the finance team.",
}


@dataclass(frozen=True)
class Source:
    passage: str
    unit: int


def money(amount: float) -> str:
    return f"INR {amount:,.0f}"


def find_sources(db: Session) -> dict[str, Source]:
    """Where in the current policy each rule is written. A rule that is missing has changed."""
    passages = db.scalars(
        select(Passage)
        .join(Passage.document)
        .where(Document.series == POLICY, Document.current.is_(True))
    )
    where = {
        unit: Source(passage.id, number)
        for passage in passages
        for number, unit in enumerate(units(passage.blocks))
    }
    return {rule: where[words] for rule, words in SOURCES.items() if words in where}


def _judge(expense: Expense, city_class: str, meals_left: float) -> tuple[float, str, str | None]:
    """The refunded amount, the reason if it is less than what was paid, and the rule."""
    if expense.kind == "alcohol":
        return 0, "Alcohol is not refunded", "alcohol"
    if expense.amount > RECEIPT_ABOVE and not expense.receipt:
        return 0, f"Needs a receipt above {money(RECEIPT_ABOVE)}", "receipt"
    if expense.kind == "hotel":
        limit = HOTEL[city_class] * max(1, expense.nights)
        if expense.amount > limit:
            each = money(HOTEL[city_class])
            return limit, f"Limit of {each} per night in a class {city_class} city", "hotel"
    if expense.kind == "meal" and expense.amount > meals_left:
        return meals_left, f"Limit of {money(MEALS[city_class])} per day for meals", "meals"
    return expense.amount, "", None


def calculate(db: Session, trip: Trip, today: date) -> dict:
    city_class = "A" if trip.city in CLASS_A else "B"
    sources = find_sources(db)
    eaten: dict[date, float] = defaultdict(float)
    lines = []
    for expense in trip.expenses:
        left = max(0, MEALS[city_class] - eaten[expense.spent_on])
        refunded, reason, rule = _judge(expense, city_class, left)
        if expense.kind == "meal":
            eaten[expense.spent_on] += refunded
        source = sources.get(rule) if rule else None
        lines.append(
            {
                "expense": expense.id,
                "date": expense.spent_on.isoformat(),
                "description": expense.description,
                "receipt": expense.receipt,
                "paid": expense.amount,
                "refunded": refunded,
                "reason": reason,
                "source": {"passage": source.passage, "unit": source.unit} if source else None,
            }
        )
    return {
        "city": trip.city,
        "purpose": trip.purpose,
        "from": trip.starts_on.isoformat(),
        "to": trip.ends_on.isoformat(),
        "lines": lines,
        "paid": sum(line["paid"] for line in lines),
        "refunded": sum(line["refunded"] for line in lines),
        "deadline": (trip.ends_on + DEADLINE).isoformat(),
        "late_days": max(0, (today - trip.ends_on - DEADLINE).days),
        "policy_changed": len(sources) < len(SOURCES),
    }
