"""DeepSeek, through the OpenAI client that its documentation recommends.

The history of a run is kept in one format for every provider. `to_chat` turns it into DeepSeek's.
DeepSeek wants its own reasoning back on later turns, so that is kept in the history as well.

DeepSeek has no citations of its own. Each passage therefore gets a short name and each sentence a
number, the model writes them behind its statements like [P2:4], and `pieces` turns these marks into
the citations the rest of the application knows. Whether a cited sentence exists is checked later,
in the graph, in the same way for every provider.
"""

import json
import re

import openai

from app.agent.planner import SYSTEM, PlannerUnavailable, ToolCall, Turn

CITING = """

How to cite: search results are passages called P1, P2 and so on, and their sentences are \
numbered. Right behind each statement, put the passage and the sentence it comes from in square \
brackets, like [P1:3]. Write [P1:3-5] for several sentences in a row and [P1:3, P2:1] for several \
places. Use only passages and numbers you were given. Do not cite records, such as trips or \
requests, and do not list the sources again at the end."""

# USD per million tokens: input, input read from the cache, output. These are the peak prices.
# Outside peak hours DeepSeek charges half, so the real bill is never higher than what we count.
PRICES = {
    "deepseek-flash": (0.30, 0.006, 1.20),
    "deepseek-v4-pro": (1.32, 0.044, 3.96),
}
PROBLEMS = {
    401: "DeepSeek does not accept the API key",
    402: "The DeepSeek account has no credit left",
    429: "DeepSeek gets too many requests at the moment",
}

_PLACE = r"\d+(?:\s*[-\u2013]\s*\d+)?"
_MARK = rf"\[P\d+:\s*{_PLACE}(?:\s*[,;]\s*(?:P\d+:\s*)?{_PLACE})*\]"
# One or more marks in a row, with the punctuation that belongs to the statement before them.
_MARKS = re.compile(rf"[ \t]*({_MARK}(?:[ \t]*{_MARK})*)([.,;:!?]*)")
_START = re.compile(r"(?<=[.!?:])\s+|\n+")


def cost(model: str, usage) -> float:
    fresh, cached, written = PRICES.get(model, PRICES["deepseek-v4-pro"])
    hits = getattr(usage, "prompt_cache_hit_tokens", None) or 0
    total = (usage.prompt_tokens - hits) * fresh + hits * cached
    return (total + usage.completion_tokens * written) / 1_000_000


def _text(blocks: list[dict]) -> str:
    return "\n".join(block["text"] for block in blocks if block["type"] == "text")


def passages_in(messages: list[dict]) -> dict[str, str]:
    """A short name for every passage found so far. The names never change, as the history only
    grows, and a passage found twice keeps its first one."""
    found = dict.fromkeys(
        block["source"]
        for message in messages
        if message["role"] == "user" and isinstance(message["content"], list)
        for result in message["content"]
        for block in result["content"]
        if block["type"] == "search_result"
    )
    return {passage: f"P{number}" for number, passage in enumerate(found, 1)}


def _result(blocks: list[dict], names: dict[str, str]) -> str:
    parts = []
    for block in blocks:
        if block["type"] == "text":
            parts.append(block["text"])
        else:
            sentences = [f"{n}. {unit['text']}" for n, unit in enumerate(block["content"], 1)]
            parts.append("\n".join([f"{names[block['source']]} ({block['title']})", *sentences]))
    return "\n\n".join(parts)


def to_chat(messages: list[dict]) -> list[dict]:
    names = passages_in(messages)
    chat = [{"role": "system", "content": SYSTEM + CITING}]
    for message in messages:
        if message["role"] == "assistant":
            turn = {"role": "assistant", "content": _text(message["content"])}
            thought = [b["text"] for b in message["content"] if b["type"] == "reasoning"]
            calls = [b for b in message["content"] if b["type"] == "tool_use"]
            if thought:
                turn["reasoning_content"] = thought[0]
            if calls:
                turn["tool_calls"] = [
                    {
                        "id": call["id"],
                        "type": "function",
                        "function": {"name": call["name"], "arguments": json.dumps(call["input"])},
                    }
                    for call in calls
                ]
            chat.append(turn)
        elif isinstance(message["content"], str):
            chat.append({"role": "user", "content": message["content"]})
        else:
            for result in message["content"]:
                failed = "Error: " if result.get("is_error") else ""
                chat.append(
                    {
                        "role": "tool",
                        "tool_call_id": result["tool_use_id"],
                        "content": failed + _result(result["content"], names),
                    }
                )
    return chat


def _citations(marks: str, passages: dict[str, str]) -> list[dict]:
    citations, name = [], ""
    for passage, first, last in re.findall(r"(?:(P\d+):\s*)?(\d+)(?:\s*[-\u2013]\s*(\d+))?", marks):
        name = passage or name
        # A name that was never given out stays as it is, and the check in the graph objects.
        source = passages.get(name, name)
        citations.append({"passage": source, "start": int(first) - 1, "end": int(last or first)})
    return citations


def pieces(text: str, names: dict[str, str]) -> list[dict]:
    """Cuts an answer at its marks. A mark covers the sentence before it, not everything since the
    last mark, so a sentence without a source is shown as one."""
    passages = {name: passage for passage, name in names.items()}
    found, position = [], 0
    for match in _MARKS.finditer(text):
        before = text[position : match.start()] + match.group(2)
        position = match.end()
        starts = [m.end() for m in _START.finditer(before) if before[m.end() :].strip()]
        cut = starts[-1] if starts else len(before) - len(before.lstrip())
        if before[:cut]:
            found.append({"text": before[:cut], "citations": []})
        found.append({"text": before[cut:], "citations": _citations(match.group(1), passages)})
    if text[position:]:
        found.append({"text": text[position:], "citations": []})
    return found


def _arguments(call) -> dict:
    try:
        arguments = json.loads(call.function.arguments or "{}")
    except ValueError:
        arguments = None
    if not isinstance(arguments, dict):
        raise PlannerUnavailable("The model made a tool call that cannot be read")
    return arguments


class DeepSeekPlanner:
    def __init__(self, key: str, model: str, effort: str) -> None:
        if not key:  # the client would look for an OpenAI key instead and send that
            raise RuntimeError("Set DEEPSEEK_API_KEY to use DeepSeek")
        self._model, self._effort = model, effort
        self._client = openai.OpenAI(
            api_key=key, base_url="https://api.deepseek.com", timeout=180.0
        )

    def next(self, messages: list[dict], tools: list[dict]) -> Turn:
        definitions = [
            {
                "type": "function",
                "function": {
                    "name": tool["name"],
                    "description": tool["description"],
                    "parameters": tool["input_schema"],
                },
            }
            for tool in tools
        ]
        try:
            response = self._client.chat.completions.create(
                model=self._model,
                max_tokens=32_000,
                messages=to_chat(messages),
                tools=definitions,
                reasoning_effort=self._effort,
            )
        except openai.APIStatusError as error:
            reason = PROBLEMS.get(
                error.status_code, f"The model refused the request: {error.message}"
            )
            raise PlannerUnavailable(reason) from error
        except openai.APIConnectionError as error:
            raise PlannerUnavailable("The model could not be reached") from error

        [choice] = response.choices
        # Tool calls count only when the model stopped to make them; anything else is unfinished.
        if choice.finish_reason not in ("stop", "tool_calls"):
            raise PlannerUnavailable(f"The model stopped early ({choice.finish_reason})")
        text = (choice.message.content or "").strip()
        calls = [
            ToolCall(call.id, call.function.name, _arguments(call))
            for call in choice.message.tool_calls or []
        ]
        content = [{"type": "text", "text": text}] if text else []
        if thought := getattr(choice.message, "reasoning_content", None):
            content.insert(0, {"type": "reasoning", "text": thought})
        content += [
            {"type": "tool_use", "id": c.id, "name": c.name, "input": c.arguments} for c in calls
        ]
        return Turn(
            content=content,
            answer=[] if calls else pieces(text, passages_in(messages)),
            calls=calls,
            model=self._model,
            cost_usd=cost(self._model, response.usage),
        )
