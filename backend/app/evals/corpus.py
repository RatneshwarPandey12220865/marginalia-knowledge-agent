"""A throw-away database in memory with the sample company, for the evaluations."""

import json
from contextlib import contextmanager
from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.db import Base
from app.library import GROUPS
from app.models import Passage, User
from app.seed import add_documents, add_people

HERE = Path(__file__).parent


@contextmanager
def sample_company():
    engine = create_engine(
        "sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False}
    )
    Base.metadata.create_all(engine)
    with Session(engine, expire_on_commit=False) as db:
        add_people(db)
        add_documents(db)
        db.commit()
        yield db


def questions() -> list[dict]:
    return json.loads((HERE / "questions.json").read_text(encoding="utf-8"))


def reads_everything() -> User:
    """Not a real account. Retrieval is measured over the whole library."""
    return User(id="everything", groups=list(GROUPS))


def place(passage: Passage) -> str:
    return f"{passage.document.series}/{' > '.join(passage.headings)}"


def save(name: str, result: dict) -> None:
    folder = HERE / "results"
    folder.mkdir(exist_ok=True)
    text = json.dumps(result, indent=2, ensure_ascii=False) + "\n"
    (folder / f"{name}.json").write_text(text, encoding="utf-8", newline="\n")
