from types import SimpleNamespace

import anthropic
import httpx
import pytest
from sqlalchemy import select

from app.agent import graph, planner, runner
from app.agent.planner import ClaudePlanner, PlannerUnavailable, ToolCall, Turn
from app.agent.tools import TOOLS, Toolbox
from app.ingest.passages import units
from app.models import AccessLog, Passage, Question, Request

BRIEF = (
    "Find our employee travel reimbursement policy and prepare a reimbursement request for my "
    "latest trip."
)


def text_of(question):
    return "".join(piece["text"] for piece in question.answer)


def quotes(db, question):
    return [
        " ".join(units(db.get(Passage, c["passage"]).blocks)[c["start"] : c["end"]])
        for piece in question.answer
        for c in piece["citations"]
    ]


def test_question_from_the_brief(db, ask):
    question = ask("meera", BRIEF)
    assert question.status == "done", question.error
    assert [step["tool"] for step in question.steps] == [
        "search_documents",
        "my_trips",
        "prepare_reimbursement",
    ]
    [request] = question.requests
    assert (request.trip_id, request.status, request.amount) == ("T-1067", "draft", 27_510)
    assert "INR 27,510" in text_of(question)
    assert any("within 30 days" in quote for quote in quotes(db, question))


def test_reimbursement_without_a_trip(ask):
    question = ask("sunita", "Prepare a reimbursement request for my latest trip.")
    assert question.status == "done" and question.requests == []
    assert "You have no finished trip" in text_of(question)


def test_answers_quote_the_document_word_for_word(db, ask):
    question = ask("meera", "How much may a hotel cost per night in Delhi?")
    assert any("INR 7,500" in quote for quote in quotes(db, question))
    for piece in question.answer:
        for c in piece["citations"]:
            quote = " ".join(units(db.get(Passage, c["passage"]).blocks)[c["start"] : c["end"]])
            assert piece["text"].strip().rstrip(".") == quote.rstrip(".")


def test_a_hidden_document_is_not_hinted_at(ask):
    hidden = ask("meera", "What is the salary band for a senior engineer?")
    missing = ask("meera", "What is on the canteen menu on Friday?")
    assert text_of(hidden) == text_of(missing)
    assert [s["detail"] for s in hidden.steps] == [s["detail"] for s in missing.steps]
    assert "1,350,000" in text_of(ask("sunita", "What is the salary band for a senior engineer?"))


def test_access_request_becomes_a_ticket_that_needs_approval(ask):
    question = ask("meera", "I need access to the customer data of the gas analyser project")
    [request] = question.requests
    assert request.details["category"] == "access"
    assert "Arjun Rao and the IT and security team" in text_of(question)


@pytest.mark.parametrize(
    ("text", "title"),
    [
        ("Open an IT ticket, my screen flickers.", "My screen flickers"),
        ("Please create a ticket for a broken chair", "A broken chair"),
        ("Raise a ticket: items are missing in my payslip", "Items are missing in my payslip"),
    ],
)
def test_ticket_titles_keep_only_the_problem(ask, text, title):
    assert ask("meera", text).requests[0].title == title


def test_report(ask):
    question = ask("meera", "Write a report about sick leave and working from home")
    [report] = question.reports
    assert [section["heading"] for section in report.sections] == [
        "Sick leave",
        "Working from home",
    ]
    assert all(
        any(piece["citations"] for piece in section["content"]) for section in report.sections
    )


def test_reading_through_an_answer_is_logged(db, ask):
    question = ask("meera", "How much may a hotel cost per night in Delhi?")
    entries = db.scalars(select(AccessLog)).all()
    assert {(e.user_id, e.document_id, e.how) for e in entries} == {
        ("meera", source, "answer") for source in question.sources
    }


def test_no_tool_submits_anything():
    assert {tool["name"] for tool in TOOLS} == {
        "search_documents",
        "my_trips",
        "prepare_reimbursement",
        "prepare_ticket",
        "start_report",
    }


class Script:
    """A planner that says what a test tells it to."""

    def __init__(self, *turns):
        self.turns, self.seen = list(turns), []

    def next(self, messages, tools):
        self.seen.append(messages)
        turn = self.turns.pop(0)
        return turn(messages) if callable(turn) else turn


def call(name, **arguments):
    block = {"type": "tool_use", "id": "1", "name": name, "input": arguments}
    return Turn(content=[block], calls=[ToolCall("1", name, arguments)], model="script")


def say(text, *citations):
    content = [{"type": "text", "text": text}]
    return Turn(
        content=content, answer=[{"text": text, "citations": list(citations)}], model="script"
    )


@pytest.fixture
def toolbox(db, user):
    return Toolbox(db, user("meera"), Question(user_id="meera", text="?", steps=[], answer=[]))


def run(script, toolbox):
    return graph.run("question", script, toolbox, lambda *_: None)


def test_an_answer_without_citation_is_sent_back_once(toolbox):
    def cite(messages):
        found = messages[2]["content"][0]["content"][0]["source"]
        return say("Up to the limit.", {"passage": found, "start": 0, "end": 1})

    script = Script(call("search_documents", query="hotel limit"), say("Trust me."), cite)
    assert run(script, toolbox)["answer"][0]["text"] == "Up to the limit."
    assert "has no citation" in script.seen[-1][-1]["content"]

    script = Script(call("search_documents", query="hotel limit"), say("Trust me."), say("Really."))
    with pytest.raises(PlannerUnavailable):
        run(script, toolbox)


def test_a_citation_has_to_exist_and_come_from_this_search(db, toolbox):
    secret = db.scalar(select(Passage).where(Passage.text.contains("Lindqvist Sensorik")))
    answer = [{"text": "x", "citations": [{"passage": secret.id, "start": 0, "end": 1}]}]
    assert "not found in this search" in graph.objection_to(answer, toolbox)

    toolbox.run("search_documents", {"query": "hotel limit per night"})
    passage = next(iter(toolbox.shown.values()))
    for start, end in ((0, 99), (2, 2), (-1, 1)):
        answer[0]["citations"] = [{"passage": passage.id, "start": start, "end": end}]
        assert "does not exist" in graph.objection_to(answer, toolbox)


def test_wrong_tool_calls_are_explained_to_the_model(toolbox):
    for name, arguments in (
        ("submit_request", {}),
        ("search_documents", {"words": "x"}),
        ("prepare_reimbursement", {"trip_id": "T-1070"}),  # somebody else's
    ):
        assert toolbox.run(name, arguments).failed


def test_endless_runs_are_stopped(toolbox):
    script = Script(*[call("my_trips") for _ in range(50)])
    with pytest.raises(PlannerUnavailable, match="more steps"):
        run(script, toolbox)


def test_failed_run_keeps_no_half_finished_request(db, ask, monkeypatch):
    def fail(_messages):
        raise RuntimeError("boom")

    script = Script(call("prepare_reimbursement", trip_id="T-1067"), fail)
    monkeypatch.setattr(runner, "get_planner", lambda: script)
    question = ask("meera", "Prepare it")
    assert question.status == "failed"
    assert "boom" not in question.error
    # The draft was finished before the failure. It is complete and nothing was submitted.
    assert [r.status for r in db.scalars(select(Request))] == ["draft"]


class Block(SimpleNamespace):
    def to_dict(self):
        return dict(vars(self))


def response(*content, stop_reason="end_turn"):
    usage = SimpleNamespace(
        input_tokens=1_000,
        output_tokens=100,
        cache_read_input_tokens=10_000,
        cache_creation_input_tokens=0,
    )
    return SimpleNamespace(
        content=list(content), stop_reason=stop_reason, model="claude-opus-5-6", usage=usage
    )


@pytest.fixture
def claude(monkeypatch):
    """The Claude planner with a stand-in for the API."""
    monkeypatch.setenv("ANTHROPIC_API_KEY", "not-a-real-key")
    answers, sent = [], []

    def create(**request):
        sent.append(request)
        answer = answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer(request) if callable(answer) else answer

    made = ClaudePlanner("claude-opus-5-6", "medium")
    made._client = SimpleNamespace(beta=SimpleNamespace(messages=SimpleNamespace(create=create)))
    return SimpleNamespace(planner=made, answers=answers, sent=sent)


def test_claude_citations_become_ours(claude, toolbox):
    def cite(request):
        source = request["messages"][2]["content"][0]["content"][0]
        assert source["type"] == "search_result"
        assert source["citations"] == {"enabled": True}
        location = SimpleNamespace(
            type="search_result_location",
            source=source["source"],
            start_block_index=0,
            end_block_index=2,
        )
        return response(
            Block(type="text", text="In short: ", citations=None),
            Block(type="text", text="up to the limit.", citations=[location]),
        )

    claude.answers += [
        response(
            Block(type="tool_use", id="a", name="search_documents", input={"query": "hotel limit"}),
            stop_reason="tool_use",
        ),
        cite,
    ]
    state = run(claude.planner, toolbox)
    passage = next(iter(toolbox.shown))
    assert state["answer"] == [
        {"text": "In short: ", "citations": []},
        {"text": "up to the limit.", "citations": [{"passage": passage, "start": 0, "end": 2}]},
    ]
    # Twice 1,000 new, 10,000 cached and 100 written tokens.
    assert state["cost"] == pytest.approx(2 * (0.004 + 0.002 + 0.002))
    assert claude.sent[0]["fallbacks"] == "default"


@pytest.mark.parametrize("reason", ["refusal", "max_tokens", "schema_enforcement_failed"])
def test_unfinished_claude_answers_are_not_used(claude, reason):
    half = Block(type="text", text="The limit is", citations=None)
    claude.answers.append(response(half, stop_reason=reason))
    with pytest.raises(PlannerUnavailable, match=reason):
        claude.planner.next([{"role": "user", "content": "?"}], TOOLS)


def test_network_problems_are_reported_in_plain_words(claude, ask, monkeypatch):
    request = httpx.Request("POST", "https://api.anthropic.com")
    claude.answers.append(anthropic.APIConnectionError(request=request))
    monkeypatch.setattr(runner, "get_planner", lambda: claude.planner)
    question = ask("meera", "Anything")
    assert (question.status, question.error) == ("failed", "The model could not be reached")


def test_provider_choice(monkeypatch):
    planner.get_planner.cache_clear()
    assert planner.planner_name() == "offline"
    planner.get_planner.cache_clear()
