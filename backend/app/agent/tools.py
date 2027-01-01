"""What the agent can do. Every tool acts as the person who asked, with that person's rights.

There is a tool to prepare a request and none to submit one.
"""

from dataclasses import dataclass, field
from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ingest.passages import units
from app.library import GROUPS
from app.models import Passage, Question, Request, Trip, User
from app.reimbursement import money
from app.requests import (
    CATEGORIES,
    NotPossible,
    decisions_needed,
    prepare_reimbursement,
    prepare_ticket,
)
from app.search import search


def _tool(name: str, description: str, required: bool = True, **fields) -> dict:
    return {
        "name": name,
        "description": description,
        "input_schema": {
            "type": "object",
            "properties": fields,
            "required": list(fields) if required else [],
            "additionalProperties": False,
        },
    }


TOOLS = [
    _tool(
        "search_documents",
        "Search the company documents this person can read. Returns the best passages, or nothing "
        "when none answers the question. Describe what you look for in a full sentence.",
        query={"type": "string"},
    ),
    _tool(
        "my_trips",
        "The business trips of the person who asks, newest first, with their expenses and whether "
        "a reimbursement was requested.",
    ),
    _tool(
        "prepare_reimbursement",
        "Prepare the reimbursement request for one finished trip of this person. Applies the "
        "limits of the travel policy and returns the amounts and who has to approve.",
        trip_id={"type": "string", "description": "The number of the trip, from my_trips"},
    ),
    _tool(
        "prepare_ticket",
        "Prepare a ticket for the IT, building or HR team. Use the category 'access' for any "
        "access to systems or data, because that needs an approval.",
        category={"type": "string", "enum": sorted(CATEGORIES)},
        title={"type": "string", "description": "A few words"},
        text={"type": "string", "description": "What is needed and why, for the team"},
    ),
    _tool(
        "start_report",
        "Call this before you write a report. Your next answer is then saved as a document that "
        "the person can download.",
        title={"type": "string"},
    ),
]


@dataclass
class Result:
    content: list[dict]  # for the model
    label: str  # what was done, for the person
    detail: str = ""
    failed: bool = False


def _day(iso: str) -> str:
    day = date.fromisoformat(iso)
    return f"{day.day} {day:%B %Y}"


def _count(number: int, one: str) -> str:
    return f"{number} {one}" if number == 1 else f"{number} {one}s"


@dataclass
class Toolbox:
    db: Session
    user: User
    question: Question
    shown: dict[str, Passage] = field(default_factory=dict)  # passages the model has seen
    report_title: str | None = None

    def run(self, name: str, arguments: dict) -> Result:
        action = {
            "search_documents": self._search,
            "my_trips": self._trips,
            "prepare_reimbursement": self._reimbursement,
            "prepare_ticket": self._ticket,
            "start_report": self._report,
        }.get(name)
        if action is None:
            return self._problem(f"There is no tool called {name}")
        try:
            return action(**arguments)
        except TypeError:
            return self._problem(f"The arguments for {name} are wrong")
        except NotPossible as problem:
            return self._problem(str(problem))

    def _problem(self, text: str) -> Result:
        return Result([{"type": "text", "text": text}], text, failed=True)

    def _search(self, query: str) -> Result:
        hits = search(self.db, self.user, query)
        label = f"Searched for “{query}”"
        if not hits:
            nothing = "No passage this person can read answers this."
            return Result([{"type": "text", "text": nothing}], label, "Nothing found")
        content = []
        for hit in hits:
            passage = hit.passage
            self.shown[passage.id] = passage
            content.append(
                {
                    "type": "search_result",
                    "source": passage.id,
                    "title": " > ".join([passage.document.title, *passage.headings]),
                    "content": [{"type": "text", "text": unit} for unit in units(passage.blocks)],
                    "citations": {"enabled": True},
                }
            )
        documents = {hit.passage.document_id for hit in hits}
        found = f"{_count(len(hits), 'passage')} in {_count(len(documents), 'document')}"
        return Result(content, label, found)

    def _trips(self) -> Result:
        trips = self.db.scalars(
            select(Trip).where(Trip.user_id == self.user.id).order_by(Trip.ends_on.desc()).limit(10)
        ).all()
        if not trips:
            return Result(
                [{"type": "text", "text": "No trips are recorded for you."}],
                "Looked up your trips",
                "None",
            )
        lines = []
        for trip in trips:
            request = self.db.scalar(
                select(Request)
                .where(Request.trip_id == trip.id, Request.status.not_in(("withdrawn", "declined")))
                .limit(1)
            )
            state = f"request {request.number} is {request.status}" if request else "not requested"
            if trip.ends_on > date.today():
                state = "not finished"
            lines.append(
                f"{trip.id}: {trip.city}, {trip.purpose}, {trip.starts_on} to {trip.ends_on}, "
                f"reimbursement {state}. Expenses: "
                + "; ".join(f"{e.description} {money(e.amount)}" for e in trip.expenses)
            )
        detail = f"{_count(len(trips), 'trip')}, the last one to {trips[0].city}"
        text = [{"type": "text", "text": line} for line in lines]
        return Result(text, "Looked up your trips", detail)

    def _reimbursement(self, trip_id: str) -> Result:
        request = prepare_reimbursement(self.db, self.user, trip_id, self.question.id)
        details = request.details
        cuts = [
            f"{line['description']} ({line['reason'][:1].lower()}{line['reason'][1:]})"
            for line in details["lines"]
            if line["reason"]
        ]
        late = details["late_days"]
        text = (
            f"Request {request.number} for the trip to {details['city']}, "
            f"{_day(details['from'])} to {_day(details['to'])}, is ready as a draft. "
            f"{money(details['paid'])} was paid and {money(details['refunded'])} can be refunded. "
            + (f"Not refunded in full: {', '.join(cuts)}. " if cuts else "")
            + f"The deadline {'was' if late else 'is'} {_day(details['deadline'])}"
            + (f", {_count(late, 'day')} ago. " if late else ". ")
            + self._approvers(request)
        )
        label = f"Prepared the reimbursement for {details['city']}"
        return Result([{"type": "text", "text": text}], label, money(details["refunded"]))

    def _ticket(self, category: str, title: str, text: str) -> Result:
        request = prepare_ticket(self.db, self.user, category, title, text, self.question.id)
        answer = (
            f"Ticket {request.number}, “{request.title}”, is ready as a draft. "
            f"{self._approvers(request)}"
        )
        return Result([{"type": "text", "text": answer}], "Prepared a ticket", request.title)

    def _approvers(self, request: Request) -> str:
        self.db.refresh(request, ["user"])
        names = [
            self.db.get(User, approval.user_id).name
            if approval.user_id
            else f"the {GROUPS[approval.group]}"
            for approval in decisions_needed(request)
        ]
        if not names:
            return "The person has to submit it. No approval is needed."
        return f"The person has to submit it. Then it needs the approval of {' and '.join(names)}."

    def _report(self, title: str) -> Result:
        self.report_title = title.strip()[:200] or "Report"
        text = "Now write the report as your answer, with a '## ' line above each section."
        return Result([{"type": "text", "text": text}], "Started a report", self.report_title)
