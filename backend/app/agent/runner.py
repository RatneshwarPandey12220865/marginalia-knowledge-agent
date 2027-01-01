"""Runs questions in background threads and writes their progress to the database."""

import logging
from concurrent.futures import ThreadPoolExecutor

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.agent.graph import run
from app.agent.planner import PlannerUnavailable, get_planner
from app.agent.tools import Result, Toolbox
from app.db import session
from app.library import log_access
from app.models import Question, User, now
from app.reports import save_report

log = logging.getLogger(__name__)
AT_ONCE = 2  # questions one person can have running

_threads = ThreadPoolExecutor(max_workers=4, thread_name_prefix="question")


class TooMany(RuntimeError):
    pass


def ask(db: Session, user: User, text: str) -> Question:
    running = select(func.count(Question.id)).where(
        Question.user_id == user.id, Question.status == "running"
    )
    if db.scalar(running) >= AT_ONCE:
        raise TooMany("Wait for your last questions to finish")
    question = Question(user_id=user.id, text=text, status="running", steps=[], answer=[])
    db.add(question)
    db.commit()
    _threads.submit(answer, question.id)
    return question


def answer(question_id: str) -> None:
    with session() as db:
        question = db.get(Question, question_id)
        toolbox = Toolbox(db, question.user, question)

        def report_step(tool: str, result: Result) -> None:
            step = {
                "tool": tool,
                "label": result.label,
                "detail": result.detail,
                "failed": result.failed,
            }
            question.steps = [*question.steps, step]
            db.commit()

        try:
            state = run(question.text, get_planner(), toolbox, report_step)
            pieces = state["answer"]
            cited = [c["passage"] for piece in pieces for c in piece["citations"]]
            sources = list(dict.fromkeys(toolbox.shown[key].document_id for key in cited))
            question.answer, question.sources = pieces, sources
            question.model, question.cost_usd = state["model"], state["cost"]
            question.status = "done"
            if toolbox.report_title:
                save_report(db, question, toolbox.report_title, pieces, sources)
            log_access(db, question.user, sources, "answer")
        except PlannerUnavailable as error:
            db.rollback()
            question.status, question.error = "failed", str(error)
        except Exception:
            log.exception("Question %s failed", question_id)
            db.rollback()
            question.status, question.error = "failed", "Something went wrong. Please ask again"
        question.finished_at = now()
        db.commit()


def close_interrupted() -> None:
    """A restart ends the threads, so questions that were running will never finish."""
    with session() as db:
        db.execute(
            update(Question)
            .where(Question.status == "running")
            .values(status="failed", error="Interrupted by a restart. Please ask again")
        )
        db.commit()
