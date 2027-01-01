import io

import docx
import pytest
from sqlalchemy import select

from app.models import Document, DocumentAccess, User
from app.seed import SAMPLES


def document_id(db, series):
    return db.scalar(select(Document.id).where(Document.series == series, Document.current))


def close_to_everyone(db, series):
    """Take a document away from people who could read it until now."""
    entry = db.get(DocumentAccess, (document_id(db, series), "everyone"))
    db.delete(entry)
    db.add(DocumentAccess(document_id=entry.document_id, group="hr"))
    db.commit()


def test_sign_in(signed_in):
    client = signed_in("meera")
    assert client.get("/api/auth/me").json()["groups"] == ["everyone"]
    client.cookies.clear()
    for path in ("auth/me", "questions", "documents", "requests", "reports", "quality"):
        assert client.get(f"/api/{path}").status_code == 401
    wrong = {"email": "meera@fernhill.example", "password": "wrong"}
    assert client.post("/api/auth/login", json=wrong).status_code == 401


def test_a_deactivated_person_is_out_at_once(signed_in, db):
    client = signed_in("meera")
    db.get(User, "meera").active = False
    db.commit()
    assert client.get("/api/documents").status_code == 401


def test_documents_of_other_groups_look_like_missing_ones(signed_in, db):
    client = signed_in("meera")
    titles = {document["title"] for document in client.get("/api/documents").json()}
    assert "Leave policy" in titles
    assert not titles & {"Salary bands 2026", "Project Osprey", "Handbook for managers"}
    for path in (document_id(db, "project-osprey"), "does-not-exist"):
        for part in ("", "/file"):
            answer = client.get(f"/api/documents/{path}{part}")
            assert (answer.status_code, answer.json()) == (404, {"detail": "No such document"})


def test_read_and_download(signed_in, db):
    client = signed_in("meera")
    path = f"/api/documents/{document_id(db, 'travel-policy')}"
    document = client.get(path).json()
    assert [version["version"] for version in document["versions"]] == [2, 1]
    assert document["passages"][3]["headings"] == ["Hotels"]
    file = client.get(f"{path}/file")
    assert file.content == (SAMPLES / "travel-policy.pdf").read_bytes()
    assert "attachment" in file.headers["content-disposition"]


def test_question_to_approved_request(signed_in):
    meera, arjun, tomas = signed_in("meera"), signed_in("arjun"), signed_in("tomas")
    text = "Find the travel policy and prepare a reimbursement request for my latest trip"
    asked = meera.post("/api/questions", json={"text": text}).json()
    question = meera.get(f"/api/questions/{asked['id']}").json()
    assert question["status"] == "done"
    for piece in question["answer"]:
        for citation in piece["citations"]:
            assert question["sources"][citation["passage"]]["document"]["current"]

    path = f"/api/requests/{question['requests'][0]['number']}"
    draft = meera.get(path).json()
    assert [(a["who"], a["decision"]) for a in draft["approvals"]] == [("Arjun Rao", None)]
    assert arjun.get(path).status_code == 404  # a draft is nobody else's business
    assert meera.post(f"{path}/submit").json()["status"] == "waiting"

    assert tomas.get(path).status_code == 404
    assert arjun.post(f"{path}/withdraw").status_code == 403
    assert meera.post(f"{path}/decide", json={"approve": True}).status_code == 409
    seen = arjun.get(path).json()
    assert seen["may_decide"] and seen["question_id"] is None
    assert arjun.get(f"/api/questions/{asked['id']}").status_code == 404
    assert arjun.post(f"{path}/decide", json={"approve": False}).status_code == 409
    done = arjun.post(f"{path}/decide", json={"approve": True}).json()
    assert done["status"] == "approved"
    assert done["approvals"][0]["decided_by"] == "Arjun Rao"


def test_old_answers_disappear_when_access_is_taken_away(signed_in, db):
    client = signed_in("meera")
    text = {"text": "Write a report about sick leave and working from home"}
    path = f"/api/questions/{client.post('/api/questions', json=text).json()['id']}"
    before = client.get(path).json()
    report = f"/api/reports/{before['report']['id']}"
    assert before["answer"] and not before["withheld"]
    assert client.get(report).json()["sections"]

    close_to_everyone(db, "leave-policy")
    after = client.get(path).json()
    assert after["withheld"] and after["answer"] == [] and after["sources"] == {}
    saved = client.get(report).json()
    assert saved["withheld"] and saved["sections"] == []
    assert client.get(f"{report}/file").status_code == 403


def test_report_as_word_file(signed_in):
    client = signed_in("meera")
    text = {"text": "Write a report about sick leave and working from home"}
    client.post("/api/questions", json=text)
    [report] = client.get("/api/reports").json()
    file = docx.Document(io.BytesIO(client.get(f"/api/reports/{report['id']}/file").content))
    lines = [paragraph.text for paragraph in file.paragraphs]
    assert {"Sick leave", "Working from home", "Sources"} <= set(lines)
    assert any(line.startswith("[1] Leave policy (version 1), Sick leave: “") for line in lines)
    assert signed_in("arjun").get(f"/api/reports/{report['id']}").status_code == 404


def upload(client, text, groups=("everyone",), name="canteen.md", **fields):
    files = {"file": (name, text.encode())}
    return client.post("/api/documents", files=files, data={"groups": list(groups), **fields})


def test_upload_makes_a_document_searchable(signed_in):
    librarian, reader = signed_in("sunita"), signed_in("meera")
    text = "# Canteen\n\n## Friday\n\nThe canteen menu on Friday is dal and rice."
    assert upload(reader, text).status_code == 403
    first = upload(librarian, text)
    assert first.status_code == 201, first.text
    asked = reader.post("/api/questions", json={"text": "canteen menu on Friday"}).json()
    answer = reader.get(f"/api/questions/{asked['id']}").json()["answer"]
    assert "dal and rice" in answer[0]["text"]

    newer = upload(librarian, text.replace("dal", "fish"), replaces=first.json()["id"]).json()
    assert (newer["series"], newer["version"]) == (first.json()["series"], 2)
    assert upload(librarian, text, replaces=newer["id"]).status_code == 422  # the same file again


@pytest.mark.parametrize(
    ("name", "groups", "status"),
    [("a.exe", ["everyone"], 422), ("a.pdf", ["everyone"], 422), ("a.md", ["nobody"], 422)],
)
def test_bad_uploads(signed_in, name, groups, status):
    assert upload(signed_in("sunita"), "hello", groups, name).status_code == status


def test_a_librarian_cannot_touch_what_they_cannot_read(signed_in, db):
    client = signed_in("sunita")
    hidden = document_id(db, "project-osprey")
    assert client.put(f"/api/documents/{hidden}/access", json={"groups": ["hr"]}).status_code == 404
    assert client.get(f"/api/documents/{hidden}/readers").status_code == 404
    assert upload(client, "# X\n\ntext", replaces=hidden).status_code == 404


def test_changing_access_and_reading_the_log(signed_in, db):
    librarian, reader = signed_in("sunita"), signed_in("meera")
    path = f"/api/documents/{document_id(db, 'remote-work')}"
    assert reader.get(path).status_code == 200
    log = librarian.get(f"{path}/readers").json()
    assert [(entry["name"], entry["how"]) for entry in log] == [("Meera Nair", "opened")]
    assert reader.get(f"{path}/readers").status_code == 403

    changed = librarian.put(f"{path}/access", json={"groups": ["hr", "managers"]}).json()
    assert changed["groups"] == ["hr", "managers"]
    assert reader.get(path).status_code == 404


def test_health_and_quality(signed_in):
    client = signed_in("meera")
    assert client.get("/api/health").json() == {"status": "ok", "model": "offline", "demo": True}
    assert set(client.get("/api/quality").json()) == {"retrieval", "access"}
