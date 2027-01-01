from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, HTTPException, Response, UploadFile
from sqlalchemy import select

from app.config import get_settings
from app.deps import CurrentUser, Db, Librarian
from app.ingest.parse import Unreadable
from app.library import GROUPS, add_document, get_document, log_access
from app.models import AccessLog, Document, DocumentAccess, DocumentFile
from app.schemas import AccessIn, DocumentDetail, DocumentOut, PassageOut, ReaderOut
from app.search import readable

router = APIRouter(prefix="/api/documents", tags=["documents"])
MEDIA = {
    "pdf": "application/pdf",
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "md": "text/markdown; charset=utf-8",
}


def _find(document_id: str, db: Db, user: CurrentUser) -> Document:
    document = get_document(db, user, document_id)
    if document is None:
        raise HTTPException(404, "No such document")
    return document


Found = Annotated[Document, Depends(_find)]


def _known(groups: list[str]) -> list[str]:
    if not groups or set(groups) - set(GROUPS):
        raise HTTPException(422, "Choose at least one group that may read this")
    return groups


@router.get("")
def list_documents(db: Db, user: CurrentUser) -> list[DocumentOut]:
    query = select(Document).where(readable(user), Document.current.is_(True))
    return [DocumentOut.model_validate(d) for d in db.scalars(query.order_by(Document.title))]


@router.get("/groups")
def list_groups(_: CurrentUser) -> dict[str, str]:
    return GROUPS


@router.post("", status_code=201)
def upload(
    db: Db,
    user: Librarian,
    file: Annotated[UploadFile, File()],
    groups: Annotated[list[str], Form()],
    replaces: Annotated[str | None, Form()] = None,
) -> DocumentOut:
    limit = get_settings().max_upload_mb
    data = file.file.read(limit * 1024 * 1024 + 1)
    if len(data) > limit * 1024 * 1024:
        raise HTTPException(413, f"The file is larger than {limit} MB")
    series = None
    if replaces:
        old = get_document(db, user, replaces)
        if old is None:
            raise HTTPException(404, "No such document")
        series = old.series
    try:
        document = add_document(
            db, data, file.filename or "document", _known(groups), user.name, series
        )
    except Unreadable as error:
        raise HTTPException(422, str(error)) from error
    db.commit()
    return DocumentOut.model_validate(document)


@router.get("/{document_id}")
def get_one(document: Found, db: Db, user: CurrentUser) -> DocumentDetail:
    log_access(db, user, [document.id], "opened")
    db.commit()
    versions = db.scalars(
        select(Document)
        .where(Document.series == document.series, readable(user))
        .order_by(Document.version.desc())
    )
    return DocumentDetail(
        **DocumentOut.model_validate(document).model_dump(),
        passages=[PassageOut.model_validate(passage) for passage in document.passages],
        versions=[DocumentOut.model_validate(version) for version in versions],
    )


@router.get("/{document_id}/file")
def download(document: Found, db: Db, user: CurrentUser) -> Response:
    data = db.get(DocumentFile, document.id).data
    log_access(db, user, [document.id], "downloaded")
    db.commit()
    name = document.filename.encode("ascii", "ignore").decode().replace('"', "")
    headers = {"Content-Disposition": f'attachment; filename="{name}"'}
    return Response(data, media_type=MEDIA[document.kind], headers=headers)


@router.put("/{document_id}/access")
def set_access(document: Found, body: AccessIn, db: Db, _: Librarian) -> DocumentOut:
    groups = set(_known(body.groups))
    document.access = [entry for entry in document.access if entry.group in groups]
    missing = groups - set(document.groups)
    document.access += [DocumentAccess(group=group) for group in sorted(missing)]
    db.commit()
    return DocumentOut.model_validate(document)


@router.get("/{document_id}/readers")
def list_readers(document: Found, db: Db, _: Librarian) -> list[ReaderOut]:
    log = db.scalars(
        select(AccessLog)
        .where(AccessLog.document_id == document.id)
        .order_by(AccessLog.at.desc())
        .limit(50)
    )
    return [ReaderOut(name=entry.user.name, how=entry.how, at=entry.at) for entry in log]
