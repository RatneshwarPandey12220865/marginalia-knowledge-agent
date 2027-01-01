"""Answers without a language model, for demos, tests and machines without a credential.

It recognises a few kinds of request by their words, uses the same tools as a language
model, and answers with sentences taken word for word from the passages it found.
"""

import re

from app.agent.planner import ToolCall, Turn
from app.retrieval_models import get_models

NOTHING = (
    "I found nothing about this in the documents you can read. Try other words, or ask the team "
    "that should know."
)
_SUBMIT, _CHECK = "The person has to submit it.", "Please check it and send it."
_WANTS = r"\b(prepare|submit|file|create|request|claim|open|raise|make|start|fill)\b"
_ACCESS = r"\b(need|request|get|give|grant|want|ask for)\b.*\baccess\b"


def _result_blocks(messages: list[dict]) -> list[list[dict]]:
    """The content of every tool result so far."""
    return [
        block["content"]
        for message in messages
        if message["role"] == "user" and isinstance(message["content"], list)
        for block in message["content"]
        if block["type"] == "tool_result"
    ]


def _used(messages: list[dict]) -> list[str]:
    return [
        block["name"]
        for message in messages
        if message["role"] == "assistant"
        for block in message["content"]
        if block["type"] == "tool_use"
    ]


def _text(blocks: list[dict]) -> str:
    return " ".join(block["text"] for block in blocks if block["type"] == "text")


def _sentence(text: str) -> str:
    return text if text[-1:] in ".!?" else text + "."


def _quotes(question: str, passages: list[dict], limit: int) -> list[dict]:
    """The sentences that answer best, in the order of the document, each with its citation."""
    units = [
        (passage, number, block["text"])
        for passage in passages
        for number, block in enumerate(passage["content"])
    ]
    if not units:
        return []
    # A sentence says more with its heading: "Limit per night: INR 7,500" needs "Hotels".
    rated = get_models().rate(
        question, [f"{passage['title'].split(' > ')[-1]}: {text}" for passage, _, text in units]
    )
    best = sorted(range(len(units)), key=lambda index: -rated[index])[:limit]
    best = [index for index in best if rated[index] >= rated[best[0]] * 0.15]
    return [
        {
            "text": _sentence(units[index][2]) + " ",
            "citations": [
                {
                    "passage": units[index][0]["source"],
                    "start": units[index][1],
                    "end": units[index][1] + 1,
                }
            ],
        }
        for index in sorted(best)
    ]


class OfflinePlanner:
    def next(self, messages: list[dict], tools: list[dict]) -> Turn:
        question = messages[0]["content"]
        used, results = _used(messages), _result_blocks(messages)
        words = question.lower()
        if re.search(r"\b(report|briefing|overview of)\b", words):
            return self._report(question, used, results)
        if re.search(r"reimburs|refund|expense", words) and re.search(_WANTS, words):
            return self._reimbursement(question, used, results)
        if re.search(_ACCESS, words):
            return self._ticket(question, "access", used, results)
        if re.search(r"\bticket\b", words) and re.search(_WANTS, words):
            return self._ticket(question, self._category(words), used, results)
        if re.search(r"\bmy\b.*\b(trips?|expenses)\b", words):
            return self._trips(used, results)
        if "search_documents" not in used:
            return self._call("search_documents", query=question)
        passages = [block for block in results[0] if block["type"] == "search_result"]
        return self._say(_quotes(question, passages[:3], 3) or [self._plain(NOTHING)])

    @staticmethod
    def _plain(text: str) -> dict:
        return {"text": text, "citations": []}

    @staticmethod
    def _call(name: str, **arguments) -> Turn:
        call = ToolCall(f"call-{name}", name, arguments)
        block = {"type": "tool_use", "id": call.id, "name": name, "input": arguments}
        return Turn(content=[block], calls=[call], model="offline")

    @staticmethod
    def _say(pieces: list[dict]) -> Turn:
        text = "".join(piece["text"] for piece in pieces)
        return Turn(content=[{"type": "text", "text": text}], answer=pieces, model="offline")

    def _reimbursement(self, question: str, used: list[str], results: list) -> Turn:
        about = "What are the rules and deadlines for a travel reimbursement request?"
        if "search_documents" not in used:
            return self._call("search_documents", query=about)
        if "my_trips" not in used:
            return self._call("my_trips")
        passages = [block for block in results[0] if block["type"] == "search_result"]
        rules = _quotes(about, passages[:3], 3)
        trips = [block["text"] for block in results[1] if ": " in block["text"]]
        named = [trip for trip in trips if trip.split(": ")[1].split(",")[0] in question]
        open_trips = [trip for trip in named or trips if "reimbursement not requested" in trip]
        drafts = [trip for trip in named or trips if "is draft" in trip]
        if "prepare_reimbursement" not in used:
            if not open_trips and not drafts:
                text = "You have no finished trip without a reimbursement request."
                return self._say([*rules, self._plain("\n\n" + text)])
            trip_id = (open_trips or drafts)[0].split(":")[0]
            return self._call("prepare_reimbursement", trip_id=trip_id)
        outcome = _text(results[2]).replace(_SUBMIT, _CHECK)
        return self._say([*rules, self._plain("\n\n" + outcome)])

    def _ticket(self, question: str, category: str, used: list[str], results: list) -> Turn:
        if "search_documents" not in used:
            return self._call("search_documents", query=question)
        if "prepare_ticket" not in used:
            title = re.sub(
                r"^(please|can you|could you)?\s*(open|create|raise|file|make|prepare)?\s*"
                r"(an?\b)?\s*((it|hr)\b)?\s*(ticket\b)?[\s:,]*((for|about|because|that|to)\b)?\s*",
                "",
                question.strip(),
                flags=re.IGNORECASE,
            ).rstrip(".?!")
            title = (title[:1].upper() + title[1:])[:90] or "Request"
            return self._call("prepare_ticket", category=category, title=title, text=question)
        passages = [block for block in results[0] if block["type"] == "search_result"]
        outcome = _text(results[1]).replace(_SUBMIT, _CHECK)
        return self._say([*_quotes(question, passages[:1], 2), self._plain("\n\n" + outcome)])

    @staticmethod
    def _category(words: str) -> str:
        if re.search(r"light|heating|chair|desk|door|air condition|toilet|window|office", words):
            return "facilities"
        if re.search(r"salary|leave|contract|insurance|payslip", words):
            return "hr"
        return "it"

    def _trips(self, used: list[str], results: list) -> Turn:
        if "my_trips" not in used:
            return self._call("my_trips")
        trips = [block["text"].split(": ", 1)[-1] for block in results[0]]
        return self._say([self._plain("\n\n".join(trips))])

    def _report(self, question: str, used: list[str], results: list) -> Turn:
        topic = re.sub(
            r"^.*?\b(report|briefing|overview)\b\s*(about|on|of|for|that covers)?\s*",
            "",
            question,
            flags=re.IGNORECASE | re.DOTALL,
        ).rstrip(".?! ")
        parts = [part.strip() for part in re.split(r",\s*(?:and\s+)?|\s+and\s+", topic)]
        parts = [part for part in parts if part][:5] or [question]
        searches = used.count("search_documents")
        if "start_report" not in used:
            return self._call("start_report", title=topic[:1].upper() + topic[1:] or "Report")
        if searches < len(parts):
            return self._call("search_documents", query=parts[searches])
        pieces = []
        for part, blocks in zip(parts, results[1:], strict=True):
            passages = [block for block in blocks if block["type"] == "search_result"]
            pieces.append(self._plain(f"\n\n## {part[:1].upper() + part[1:]}\n\n"))
            pieces += _quotes(part, passages[:2], 5) or [self._plain(NOTHING)]
        return self._say(pieces)
