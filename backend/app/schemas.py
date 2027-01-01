from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class Out(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class LoginIn(BaseModel):
    email: EmailStr
    password: str


class MeOut(Out):
    id: str
    name: str
    email: str
    title: str
    groups: list[str]
    librarian: bool


class QuestionIn(BaseModel):
    text: str = Field(min_length=3, max_length=2000)


class DocumentOut(Out):
    id: str
    series: str
    version: int
    title: str
    filename: str
    kind: str
    current: bool
    groups: list[str]
    uploaded_by: str
    created_at: datetime


class PassageOut(Out):
    id: str
    headings: list[str]
    page: int | None
    blocks: list[dict]


class DocumentDetail(DocumentOut):
    passages: list[PassageOut]
    versions: list[DocumentOut]


class SourceOut(PassageOut):
    document: DocumentOut


class ReaderOut(BaseModel):
    name: str
    how: str
    at: datetime


class AccessIn(BaseModel):
    groups: list[str] = Field(min_length=1)


class ApprovalOut(BaseModel):
    who: str
    reason: str
    decision: str | None
    decided_by: str | None
    decided_at: datetime | None
    note: str | None


class RequestOut(BaseModel):
    number: int
    kind: str
    title: str
    status: str
    amount: float | None
    person: str
    mine: bool
    may_decide: bool
    created_at: datetime
    submitted_at: datetime | None


class RequestDetail(RequestOut):
    details: dict
    approvals: list[ApprovalOut]  # for a draft, the ones it will need
    sources: dict[str, SourceOut]
    question_id: str | None


class DecisionIn(BaseModel):
    approve: bool
    note: str | None = Field(default=None, max_length=1000)


class QuestionOut(Out):
    id: str
    text: str
    status: str
    created_at: datetime


class ReportOut(Out):
    id: str
    title: str
    created_at: datetime


class QuestionDetail(QuestionOut):
    steps: list[dict]
    answer: list[dict]
    error: str | None
    model: str | None
    # True when the person has since lost access to a document the answer is based on.
    withheld: bool
    sources: dict[str, SourceOut]
    requests: list[RequestOut]
    report: ReportOut | None


class ReportDetail(ReportOut):
    sections: list[dict]
    withheld: bool
    sources: dict[str, SourceOut]


class TripOut(Out):
    id: str
    city: str
    purpose: str
    starts_on: date
    ends_on: date
