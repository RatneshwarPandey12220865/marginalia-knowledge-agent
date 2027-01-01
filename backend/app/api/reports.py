from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy import select

from app.api import views
from app.api.documents import MEDIA
from app.deps import CurrentUser, Db
from app.library import may_read_all, slug
from app.models import Report
from app.reports import to_word
from app.schemas import ReportDetail, ReportOut

router = APIRouter(prefix="/api/reports", tags=["reports"])


def _find(report_id: str, db: Db, user: CurrentUser) -> Report:
    report = db.get(Report, report_id)
    if report is None or report.user_id != user.id:
        raise HTTPException(404, "No such report")
    return report


Found = Annotated[Report, Depends(_find)]


@router.get("")
def list_reports(db: Db, user: CurrentUser) -> list[ReportOut]:
    query = select(Report).where(Report.user_id == user.id).order_by(Report.created_at.desc())
    return [ReportOut.model_validate(report) for report in db.scalars(query)]


@router.get("/{report_id}")
def get_report(report: Found, db: Db, user: CurrentUser) -> ReportDetail:
    withheld = not may_read_all(db, user, report.sources)
    pieces = [piece for section in report.sections for piece in section["content"]]
    return ReportDetail(
        **ReportOut.model_validate(report).model_dump(),
        sections=[] if withheld else report.sections,
        withheld=withheld,
        sources={} if withheld else views.sources(db, user, views.cited(pieces)),
    )


@router.get("/{report_id}/file")
def download(report: Found, db: Db, user: CurrentUser) -> Response:
    if not may_read_all(db, user, report.sources):
        raise HTTPException(403, "You can no longer read a document this report is based on")
    name = f"{slug(report.title) or 'report'}.docx"
    headers = {"Content-Disposition": f'attachment; filename="{name}"'}
    return Response(to_word(db, report, user.name), media_type=MEDIA["docx"], headers=headers)
