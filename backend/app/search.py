"""Finds passages, and only those the person may read.

The access rule is part of the database query that loads candidates, not a filter on the results.
Nothing later in the chain, including the language model, ever holds a passage the person has no
right to, so nothing can leak it.

    words (BM25) ----+
                     +-- merge by rank -- reranker -- best passages
    meaning (vector) +
"""

import math
from collections import Counter
from dataclasses import dataclass

import numpy as np
from sqlalchemy import ColumnElement, Select, func, select, text
from sqlalchemy.orm import Session, contains_eager

from app.models import Document, DocumentAccess, Passage, User
from app.retrieval_models import get_models, stems

CANDIDATES = 20  # from each method
RERANKED = 12


@dataclass(frozen=True)
class Hit:
    passage: Passage
    score: float  # how likely the passage answers the question, 0 to 1


def readable(user: User) -> ColumnElement[bool]:
    """The one access rule: the document is open to a group this person belongs to."""
    allowed = select(DocumentAccess.document_id).where(DocumentAccess.group.in_(user.groups))
    return Document.id.in_(allowed)


def _candidates(user: User) -> Select:
    return (
        select(Passage)
        .join(Passage.document)
        .where(readable(user), Document.current.is_(True))
        .options(contains_eager(Passage.document))
    )


def _bm25(passages: list[Passage], query: str) -> list[Passage]:
    words = [Counter(stems(passage.text)) for passage in passages]
    lengths = [sum(counts.values()) for counts in words]
    average = sum(lengths) / max(1, len(lengths))
    scores = [0.0] * len(passages)
    for stem in set(stems(query)):
        found = sum(stem in counts for counts in words)
        weight = math.log(1 + (len(passages) - found + 0.5) / (found + 0.5))
        for index, counts in enumerate(words):
            if often := counts[stem]:
                scores[index] += (
                    weight * often * 2.2 / (often + 1.2 * (0.25 + 0.75 * lengths[index] / average))
                )
    order = sorted(range(len(passages)), key=lambda index: -scores[index])
    return [passages[index] for index in order[:CANDIDATES] if scores[index] > 0]


def by_words(db: Session, user: User, query: str) -> list[Passage]:
    if db.get_bind().dialect.name != "postgresql":
        return _bm25(list(db.scalars(_candidates(user))), query)
    # Any of the words may match. The ranking prefers passages that have several of them.
    words = " | ".join(f"'{stem}'" for stem in dict.fromkeys(_plain_words(query)))
    if not words:
        return []
    document = func.to_tsvector(text("'english'"), Passage.text)
    wanted = func.to_tsquery(text("'english'"), words)
    return list(
        db.scalars(
            _candidates(user)
            .where(document.op("@@")(wanted))
            .order_by(func.ts_rank_cd(document, wanted, 1).desc())
            .limit(CANDIDATES)
        )
    )


def _plain_words(query: str) -> list[str]:
    return ["".join(c for c in word if c.isalnum() or c == "-") for word in query.split()]


def by_meaning(db: Session, user: User, query: str) -> list[Passage]:
    vector = get_models().embed_query(query)
    if db.get_bind().dialect.name == "postgresql":
        # The index looks at neighbours first and applies the access rule after that. Without this
        # setting, a person who may read little would get too few results.
        db.execute(text("SET LOCAL hnsw.iterative_scan = strict_order"))
        distance = Passage.embedding.op("<=>", return_type=None)(vector)
        return list(db.scalars(_candidates(user).order_by(distance).limit(CANDIDATES)))
    passages = list(db.scalars(_candidates(user)))
    if not passages:
        return []
    similar = np.stack([passage.embedding for passage in passages]) @ vector
    return [passages[index] for index in np.argsort(-similar)[:CANDIDATES]]


def merge(*rankings: list[Passage]) -> list[Passage]:
    """Reciprocal rank fusion: a good place in several rankings beats one first place."""
    scores: Counter[str] = Counter()
    found = {}
    for ranking in rankings:
        for place, passage in enumerate(ranking, start=1):
            scores[passage.id] += 1 / (60 + place)
            found[passage.id] = passage
    return [found[key] for key, _ in scores.most_common()]


def rerank(query: str, passages: list[Passage]) -> list[Hit]:
    rated = get_models().rate(query, [passage.text for passage in passages]) if passages else []
    hits = [Hit(passage, score) for passage, score in zip(passages, rated, strict=True)]
    return sorted(hits, key=lambda hit: -hit.score)


def search(db: Session, user: User, query: str, limit: int = 5) -> list[Hit]:
    """The best passages for a question. Empty when nothing readable answers it."""
    merged = merge(by_words(db, user, query), by_meaning(db, user, query))
    hits = rerank(query, merged[:RERANKED])
    return [hit for hit in hits if hit.score >= get_models().threshold][:limit]
