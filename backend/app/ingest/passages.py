"""Cuts a document into passages along its own structure.

A passage is one section with its heading, because that is what a person would cite. Long sections
are cut between paragraphs. Inside a passage every sentence and every table row is a numbered unit.
A citation names units by number, so it can point at the wrong sentence but never at an invented
one.
"""

import re
from dataclasses import dataclass

from app.ingest.parse import Block

MAX_WORDS = 220
SMALL = 25  # words; a remainder this short stays with the passage before it
_END = re.compile(r"(?<=[.!?])\s+(?=[A-Z0-9\"“(])")
_ABBREVIATION = re.compile(r"\b(?:Mr|Ms|Dr|No|St|vs|approx|e\.g|i\.e)\.$")


@dataclass
class Draft:
    headings: list[str]
    page: int | None
    blocks: list[dict]


def sentences(text: str) -> list[str]:
    result: list[str] = []
    for part in _END.split(text):
        if result and _ABBREVIATION.search(result[-1]):
            result[-1] += " " + part
        else:
            result.append(part)
    return result


def row_text(head: list[str], row: list[str]) -> str:
    """A table row that can be understood without its table."""
    if len(head) != len(row):
        return ", ".join(cell for cell in row if cell)
    pairs = [(name, cell) for name, cell in zip(head, row, strict=True) if cell]
    return ", ".join(f"{name}: {cell}" if name else cell for name, cell in pairs)


def _as_dict(block: Block) -> dict:
    if block.kind != "table":
        return {"kind": block.kind, "units": sentences(block.text)}
    head, *rows = block.rows
    return {
        "kind": "table",
        "head": head,
        "rows": rows,
        "units": [row_text(head, row) for row in rows],
    }


def units(blocks: list[dict]) -> list[str]:
    return [unit for block in blocks for unit in block["units"]]


def cut(blocks: list[Block]) -> tuple[str | None, list[Draft]]:
    """Returns the title, if the document has one, and its passages."""
    title = next((b.text for b in blocks if b.kind == "heading" and b.level == 1), None)
    drafts: list[Draft] = []
    path: list[tuple[int, str]] = []
    section: list[Block] = []

    def end_section():
        if not section:
            return
        headings = [text for _, text in path if text != title]
        groups: list[list[Block]] = [[]]
        size = 0
        for block in section:
            words = len(" ".join(_as_dict(block)["units"]).split())
            if groups[-1] and size + words > MAX_WORDS:
                groups.append([])
                size = 0
            groups[-1].append(block)
            size += words
        if len(groups) > 1 and size < SMALL:
            groups[-2:] = [groups[-2] + groups[-1]]
        drafts.extend(
            Draft(headings, group[0].page, [_as_dict(block) for block in group]) for group in groups
        )
        section.clear()

    for block in blocks:
        if block.kind == "heading":
            end_section()
            path = [entry for entry in path if entry[0] < block.level]
            path.append((block.level, block.text))
        else:
            section.append(block)
    end_section()
    return title, drafts
