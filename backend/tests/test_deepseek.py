import json

import httpx2
import pytest

from app.agent import graph, planner
from app.agent.deepseek import DeepSeekPlanner, pieces
from app.agent.planner import PlannerUnavailable
from app.agent.tools import TOOLS, Toolbox
from app.config import Settings, get_settings
from app.models import Question


def completion(text="", calls=(), finish_reason=None):
    """`calls` holds pairs of a tool name and its arguments, as a dict or as raw text."""
    message = {"role": "assistant", "content": text, "reasoning_content": "Let me see."}
    if calls:
        message["tool_calls"] = [
            {
                "id": f"{name}-{number}",
                "type": "function",
                "function": {
                    "name": name,
                    "arguments": arguments if isinstance(arguments, str) else json.dumps(arguments),
                },
            }
            for number, (name, arguments) in enumerate(calls)
        ]
    reason = finish_reason or ("tool_calls" if calls else "stop")
    return {
        "id": "1",
        "object": "chat.completion",
        "created": 0,
        "model": "deepseek-flash",
        "choices": [{"index": 0, "finish_reason": reason, "message": message}],
        "usage": {
            "prompt_tokens": 3000,
            "completion_tokens": 500,
            "total_tokens": 3500,
            "prompt_cache_hit_tokens": 1000,
            "prompt_cache_miss_tokens": 2000,
        },
    }


@pytest.fixture
def server():
    """The real client, talking to a stand-in for DeepSeek. An answer can be a function of the
    request, a completion, or an HTTP status."""
    made, answers, sent = DeepSeekPlanner("not-a-key", "deepseek-flash", "high"), [], []

    def serve(request):
        assert request.url == "https://api.deepseek.com/chat/completions"
        assert request.headers["authorization"] == "Bearer not-a-key"
        sent.append(json.loads(request.content))
        answer = answers.pop(0)
        if isinstance(answer, int):
            return httpx2.Response(answer, json={"error": {"message": "no"}})
        return httpx2.Response(200, json=answer(sent[-1]) if callable(answer) else answer)

    made._client = made._client.with_options(
        max_retries=0, http_client=httpx2.Client(transport=httpx2.MockTransport(serve))
    )
    return made, answers, sent


@pytest.fixture
def toolbox(db, user):
    return Toolbox(db, user("meera"), Question(user_id="meera", text="?", steps=[], answer=[]))


def run(made, toolbox):
    return graph.run("How much may a hotel cost?", made, toolbox, lambda *_: None)


SEARCH = completion(calls=[("search_documents", {"query": "hotel limit per night"})])


def test_search_answer_and_citation(server, toolbox):
    made, answers, sent = server
    answers += [SEARCH, completion("In short. Up to the limit [P1:1-2].")]
    state = run(made, toolbox)
    passage = next(iter(toolbox.shown))
    assert state["answer"] == [
        {"text": "In short. ", "citations": []},
        {"text": "Up to the limit.", "citations": [{"passage": passage, "start": 0, "end": 2}]},
    ]
    assert state["cost"] == pytest.approx(2 * (0.0006 + 0.000006 + 0.0006))

    first, second = sent
    assert {tool["function"]["name"] for tool in first["tools"]} == {t["name"] for t in TOOLS}
    _, question, turn, result = second["messages"]
    assert question == {"role": "user", "content": "How much may a hotel cost?"}
    assert turn["reasoning_content"] == "Let me see."  # DeepSeek refuses the request without it
    assert turn["tool_calls"][0]["id"] == result["tool_call_id"]
    assert result["role"] == "tool"
    assert result["content"].startswith("P1 (") and "\n1. " in result["content"]
    assert passage not in result["content"]  # only the short name


def test_an_invented_source_is_sent_back_once(server, toolbox):
    made, answers, sent = server
    answers += [SEARCH, completion("Up to the limit [P99:1]."), completion("The limit [P1:1].")]
    assert run(made, toolbox)["answer"][0]["text"] == "The limit."
    assert "was not found in this search" in sent[-1]["messages"][-1]["content"]

    answers += [SEARCH, completion("The limit [P1:0]."), completion("The limit [P1:999].")]
    with pytest.raises(PlannerUnavailable, match="could not be backed"):
        run(made, toolbox)


def test_names_stay_the_same_over_several_searches(server, toolbox):
    made, answers, sent = server
    other = completion(calls=[("search_documents", {"query": "sick leave certificate"})])
    answers += [SEARCH, other, SEARCH, completion("The limit [P1:1].")]
    run(made, toolbox)
    results = [m["content"] for m in sent[-1]["messages"] if m["role"] == "tool"]
    assert results[0] == results[2]
    assert not results[1].startswith("P1 (")


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("No source here.", [("No source here.", [])]),
        ("A [P1:1][P2:4]!", [("A!", [("a", 0, 1), ("b", 3, 4)])]),
        ("A [P1:3, 5; P2:2].", [("A.", [("a", 2, 3), ("a", 4, 5), ("b", 1, 2)])]),
        ("A [P1:1\u20133].", [("A.", [("a", 0, 3)])]),
        ("First. Second [P1:1].", [("First. ", []), ("Second.", [("a", 0, 1)])]),
        ("## Head\nText. [P1:1]\n", [("## Head\n", []), ("Text.", [("a", 0, 1)]), ("\n", [])]),
        ("A [P1:1] and B [P2:1].", [("A", [("a", 0, 1)]), (" ", []), ("and B.", [("b", 0, 1)])]),
        ("See [1] and [P1].", [("See [1] and [P1].", [])]),
    ],
)
def test_marks(text, expected):
    found = [
        (p["text"], [(c["passage"], c["start"], c["end"]) for c in p["citations"]])
        for p in pieces(text, {"a": "P1", "b": "P2"})
    ]
    assert found == expected


@pytest.mark.parametrize(
    ("answer", "words"),
    [
        (completion("The limit is", finish_reason="length"), "length"),
        (completion("The limit is", finish_reason="content_filter"), "content_filter"),
        (completion(calls=[("search_documents", '{"query": ')]), "cannot be read"),
        (completion(calls=[("search_documents", "[1]")]), "cannot be read"),
        (401, "does not accept the API key"),
        (402, "no credit left"),
        (429, "too many requests"),
        (422, "refused the request"),
    ],
)
def test_unusable_answers(server, toolbox, answer, words):
    made, answers, _ = server
    answers.append(answer)
    with pytest.raises(PlannerUnavailable, match=words):
        run(made, toolbox)


def test_choice_of_provider(monkeypatch):
    for name in ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "MARGINALIA_LLM_PROVIDER"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("DEEPSEEK_API_KEY", "")
    assert Settings(_env_file=None).provider == "offline"
    monkeypatch.setenv("ANTHROPIC_API_KEY", "a")
    assert Settings(_env_file=None).provider == "claude"
    monkeypatch.setenv("DEEPSEEK_API_KEY", "sk-hidden")
    settings = Settings(_env_file=None)
    assert settings.provider == "deepseek"
    assert "sk-hidden" not in repr(settings)

    get_settings.cache_clear()
    planner.get_planner.cache_clear()
    assert isinstance(planner.get_planner(), DeepSeekPlanner)
    assert planner.planner_name() == "deepseek-flash"
    monkeypatch.undo()
    get_settings.cache_clear()
    planner.get_planner.cache_clear()


def test_an_openai_key_is_never_sent_to_deepseek(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "for-somebody-else")
    with pytest.raises(RuntimeError, match="DEEPSEEK_API_KEY"):
        DeepSeekPlanner("", "deepseek-flash", "high")
