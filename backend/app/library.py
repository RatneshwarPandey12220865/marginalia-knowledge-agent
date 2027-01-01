"""Adds documents, keeps their versions, and checks access to single ones."""

import hashlib
import re
from itertools import chain, count
from pathlib import Path

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.ingest.parse import Unreadable, parse
from app.ingest.passages import cut, units
from app.models import (
    AccessLog,
    Document,
    DocumentAccess,
    DocumentFile,
    Passage,
    User,
    now,
)
from app.retrieval_models import get_models
from app.search import readable

KINDS = {".pdf": "pdf", ".docx": "docx", ".md": "md"}
GROUPS = {
    "everyone": "All employees",
    "managers": "Managers",
    "hr": "HR team",
    "finance": "Finance team",
    "engineering": "Engineering",
    "it": "IT and security team",
    "leadership": "Leadership",
}


def slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:80]


def _new_series(db: Session, title: str) -> str:
    """A name that is not taken. A new document must never replace one that happens to have the
    same title, which the person uploading may not even be allowed to see."""
    base = slug(title) or "document"
    taken = set(db.scalars(select(Document.series).where(Document.series.startswith(base))))
    names = chain([base], (f"{base}-{number}" for number in count(2)))
    return next(name for name in names if name not in taken)


def add_document(
    db: Session,
    data: bytes,
    filename: str,
    groups: list[str],
    uploaded_by: str,
    series: str | None = None,
) -> Document:
    """Read a file and make it searchable. With the `series` of an existing document it becomes
    the new version of that document."""
    kind = KINDS.get(Path(filename).suffix.lower())
    if kind is None:
        raise Unreadable("Use a PDF, Word (.docx) or Markdown (.md) file")
    digest = hashlib.sha256(data).hexdigest()
    title, drafts = cut(parse(data, kind))
    title = (title or Path(filename).stem.replace("-", " ").replace("_", " ").capitalize())[:200]
    series = series or _new_series(db, title)

    newest = db.scalar(select(func.max(Document.version)).where(Document.series == series)) or 0
    same = select(Document.id).where(Document.series == series, Document.sha256 == digest)
    if db.scalar(same):
        raise Unreadable("This file is already in the library")
    db.execute(update(Document).where(Document.series == series).values(current=False))
    document = Document(
        series=series,
        version=newest + 1,
        title=title,
        filename=Path(filename).name[:200],
        kind=kind,
        sha256=digest,
        uploaded_by=uploaded_by,
        access=[DocumentAccess(group=group) for group in sorted(set(groups))],
    )
    texts = [
        "\n".join([" > ".join([title, *draft.headings]), *units(draft.blocks)]) for draft in drafts
    ]
    for position, (draft, text, vector) in enumerate(
        zip(drafts, texts, get_models().embed(texts), strict=True)
    ):
        document.passages.append(
            Passage(
                position=position,
                headings=draft.headings,
                page=draft.page,
                blocks=draft.blocks,
                text=text,
                embedding=vector,
            )
        )
    db.add(document)
    db.flush()
    db.add(DocumentFile(document_id=document.id, data=data))
    return document


def get_document(db: Session, user: User, document_id: str) -> Document | None:
    """None when it does not exist or is not for this person. The two look the same on purpose."""
    return db.scalar(select(Document).where(Document.id == document_id, readable(user)))


def may_read_all(db: Session, user: User, document_ids: list[str]) -> bool:
    """Whether this person may still read every one of these documents."""
    wanted = set(document_ids)
    query = select(func.count(Document.id)).where(Document.id.in_(wanted), readable(user))
    return not wanted or db.scalar(query) == len(wanted)


def log_access(db: Session, user: User, document_ids: list[str], how: str) -> None:
    for document_id in dict.fromkeys(document_ids):
        db.add(AccessLog(document_id=document_id, user_id=user.id, how=how, at=now()))
