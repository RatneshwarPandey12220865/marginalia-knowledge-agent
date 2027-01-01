import os

# Settings are read once, so the environment has to be ready before the app is imported.
os.environ.setdefault("MARGINALIA_DATABASE_URL", "sqlite:///./test.db")
os.environ.update(
    MARGINALIA_ENVIRONMENT="test",
    MARGINALIA_LLM_PROVIDER="offline",
    MARGINALIA_RETRIEVAL_MODELS="hashing",
)

from functools import lru_cache

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app import library, seed
from app.agent import runner
from app.db import Base, get_engine, session
from app.ingest.parse import parse
from app.main import app
from app.models import Question, User

# Every test starts with the whole sample company, so its files are read only once.
library.parse = lru_cache(parse)
seed.hash_password = lru_cache(seed.hash_password)


@pytest.fixture(autouse=True)
def database():
    engine = get_engine()
    if engine.dialect.name == "postgresql":
        with engine.begin() as connection:
            connection.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    with session() as db:
        seed.add_people(db)
        seed.add_documents(db)
        seed.add_trips(db)
        db.commit()
    yield
    engine.dispose()


@pytest.fixture
def db(database):
    with session() as db:
        yield db


@pytest.fixture
def user(db):
    return lambda name: db.get(User, name)


@pytest.fixture(autouse=True)
def no_threads(monkeypatch):
    """Questions are answered at once, in the test's own thread."""

    class Now:
        def submit(self, work, *arguments):
            work(*arguments)

    monkeypatch.setattr(runner, "_threads", Now())


@pytest.fixture
def ask(db, user):
    def ask(name, words) -> Question:
        question = runner.ask(db, user(name), words)
        db.expire_all()
        return question

    return ask


@pytest.fixture
def signed_in():
    clients = []

    def sign_in(name) -> TestClient:
        client = TestClient(app)
        clients.append(client)
        person = {"email": f"{name}@fernhill.example", "password": seed.PASSWORD}
        assert client.post("/api/auth/login", json=person).status_code == 200
        return client

    yield sign_in
    for client in clients:
        client.close()
