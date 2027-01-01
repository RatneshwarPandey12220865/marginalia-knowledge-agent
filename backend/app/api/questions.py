from fastapi import APIRouter, HTTPException
from sqlalchemy import select

from app.agent import runner
from app.api import views
from app.deps import CurrentUser, Db
from app.library import may_read_all
from app.models import Question
from app.schemas import QuestionDetail, QuestionIn, QuestionOut, ReportOut

router = APIRouter(prefix="/api/questions", tags=["questions"])


@router.post("", status_code=202)
def ask(body: QuestionIn, db: Db, user: CurrentUser) -> QuestionOut:
    try:
        return QuestionOut.model_validate(runner.ask(db, user, body.text.strip()))
    except runner.TooMany as error:
        raise HTTPException(429, str(error)) from error


@router.get("")
def list_questions(db: Db, user: CurrentUser) -> list[QuestionOut]:
    query = select(Question).where(Question.user_id == user.id)
    newest = db.scalars(query.order_by(Question.created_at.desc()).limit(30))
    return [QuestionOut.model_validate(question) for question in newest]


@router.get("/{question_id}")
def get_question(question_id: str, db: Db, user: CurrentUser) -> QuestionDetail:
    question = db.get(Question, question_id)
    if question is None or question.user_id != user.id:
        raise HTTPException(404, "No such question")
    # Access can change after an answer was given, so it is checked again on every look.
    withheld = not may_read_all(db, user, question.sources)
    return QuestionDetail(
        **QuestionOut.model_validate(question).model_dump(),
        steps=question.steps,
        answer=[] if withheld else question.answer,
        error=question.error,
        model=question.model,
        withheld=withheld,
        sources={} if withheld else views.sources(db, user, views.cited(question.answer)),
        requests=[views.summary(request, user) for request in question.requests],
        report=ReportOut.model_validate(question.reports[0]) if question.reports else None,
    )
