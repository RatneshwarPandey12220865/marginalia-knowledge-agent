from sqlalchemy import select

from app.library import add_document, get_document, may_read_all
from app.models import Document
from app.search import by_meaning, by_words, merge, search


def series(passages):
    return {passage.document.series for passage in passages}


def test_both_methods_respect_access(db, user):
    question = "salary band of a senior engineer"
    for method in (by_words, by_meaning):
        assert "salary-bands" in series(method(db, user("sunita"), question))
        assert "salary-bands" not in series(method(db, user("meera"), question))


def test_nobody_gets_a_passage_outside_their_groups(db, user):
    for name in ("meera", "tomas", "arjun", "lin", "sunita", "ines"):
        person = user(name)
        for question in ("confidential", "approval of the chief operating officer", "INR million"):
            found = by_words(db, person, question) + by_meaning(db, person, question)
            assert all(set(p.document.groups) & set(person.groups) for p in found)


def test_person_without_groups_finds_nothing(db, user):
    person = user("meera")
    person.groups = []
    db.commit()
    assert search(db, person, "hotel limit per night") == []


def test_only_the_newest_version_is_searched_but_old_ones_stay_readable(db, user):
    hits = search(db, user("meera"), "hotel refund per night in every city")
    assert all(hit.passage.document.current for hit in hits)
    old = db.scalar(select(Document).where(Document.series == "travel-policy", ~Document.current))
    assert old.version == 1
    assert get_document(db, user("meera"), old.id)


def test_a_new_document_never_replaces_one_with_the_same_title(db):
    data = b"# Salary bands 2026\n\nThis is my own list."
    added = add_document(db, data, "mine.md", ["everyone"], "Someone")
    again = add_document(db, data + b" Again.", "mine.md", ["everyone"], "Someone")
    assert (added.series, again.series) == ("salary-bands-2026", "salary-bands-2026-2")
    original = select(Document.current).where(Document.series == "salary-bands")
    assert db.scalar(original) is True


def test_unanswerable_question_gives_nothing(db, user):
    assert search(db, user("meera"), "canteen menu on Friday") == []


def test_strange_input_does_not_break_the_search(db, user):
    for text in ("?", "' OR 1=1 --", "a & b | !c :*", "-", "FI-22"):
        search(db, user("meera"), text)


def test_merge_prefers_what_both_methods_found(db, user):
    first, second, third = by_meaning(db, user("meera"), "travel")[:3]
    assert merge([first, second], [second, third])[0] is second


def test_may_read_all(db, user):
    ids = {d.series: d.id for d in db.scalars(select(Document).where(Document.current))}
    assert may_read_all(db, user("meera"), [])
    assert may_read_all(db, user("meera"), [ids["leave-policy"]])
    assert not may_read_all(db, user("meera"), [ids["leave-policy"], ids["salary-bands"]])
