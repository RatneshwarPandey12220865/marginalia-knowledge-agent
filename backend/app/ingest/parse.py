"""Turns a PDF, Word or Markdown file into a flat list of headings, paragraphs, items and tables.

PDF knows nothing about headings or paragraphs, only about letters at positions. They are found
again from the letter size, the weight and the gaps between lines.
"""

import io
import re
from collections import Counter
from dataclasses import dataclass, field
from itertools import chain

import docx
import pdfplumber
from docx.table import Table
from pdfplumber.utils.exceptions import PdfminerException

BULLET = re.compile(r"^\s*(?:[•●▪◦\-*]|\d{1,2}[.)])\s+")


class Unreadable(ValueError):
    """The file cannot be used. The message is for the person who uploaded it."""


@dataclass
class Block:
    kind: str  # heading, paragraph, item or table
    text: str = ""
    level: int = 0  # of a heading, 1 is the outermost
    page: int | None = None
    rows: list[list[str]] = field(default_factory=list)  # of a table, the first row is its head


def clean(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def parse(data: bytes, kind: str) -> list[Block]:
    blocks = {"pdf": _pdf, "docx": _docx, "md": _markdown}[kind](data)
    if not any(block.kind != "heading" for block in blocks):
        raise Unreadable("No text was found. A scanned document needs text recognition first")
    return blocks


def _markdown(data: bytes) -> list[Block]:
    try:
        lines = data.decode("utf-8").splitlines()
    except UnicodeDecodeError as error:
        raise Unreadable("The file is not UTF-8 text") from error
    blocks: list[Block] = []
    paragraph: list[str] = []

    def end_paragraph():
        if paragraph:
            blocks.append(Block("paragraph", clean(" ".join(paragraph))))
            paragraph.clear()

    for line in [*lines, ""]:
        heading = re.match(r"^(#{1,6})\s+(.*)", line)
        if heading:
            end_paragraph()
            blocks.append(Block("heading", clean(heading[2]), level=len(heading[1])))
        elif line.startswith("|"):
            end_paragraph()
            cells = [clean(cell) for cell in line.strip().strip("|").split("|")]
            if all(re.fullmatch(r":?-+:?", cell) for cell in cells):
                continue
            if blocks and blocks[-1].kind == "table":
                blocks[-1].rows.append(cells)
            else:
                blocks.append(Block("table", rows=[cells]))
        elif BULLET.match(line):
            end_paragraph()
            blocks.append(Block("item", clean(BULLET.sub("", line))))
        elif not line.strip():
            end_paragraph()
        elif line.startswith("  ") and blocks and blocks[-1].kind == "item" and not paragraph:
            blocks[-1].text += " " + clean(line)
        else:
            paragraph.append(line)
    return blocks


def _docx(data: bytes) -> list[Block]:
    try:
        document = docx.Document(io.BytesIO(data))
    except Exception as error:
        raise Unreadable("This is not a readable Word document") from error
    blocks = []
    for part in document.iter_inner_content():
        if isinstance(part, Table):
            rows = [[clean(cell.text) for cell in row.cells] for row in part.rows]
            blocks.append(Block("table", rows=[row for row in rows if any(row)]))
            continue
        text, style = clean(part.text), part.style.name if part.style else ""
        if not text:
            continue
        if style == "Title":
            blocks.append(Block("heading", text, level=1))
        elif level := re.fullmatch(r"Heading (\d)", style):
            # The title is the first level, so the first heading below it is the second.
            blocks.append(Block("heading", text, level=int(level[1]) + 1))
        else:
            kind = "item" if style.startswith("List") else "paragraph"
            blocks.append(Block(kind, BULLET.sub("", text) if kind == "item" else text))
    return blocks


@dataclass
class _Line:
    text: str
    top: float
    bottom: float
    size: float
    bold: bool
    page: int


def _pdf_page(page, number: int) -> list[_Line | Block]:
    """Lines and tables of a page, from top to bottom."""
    tables = page.find_tables()
    parts: list[tuple[float, _Line | Block]] = []
    for table in tables:
        rows = [[clean(cell or "") for cell in row] for row in table.extract()]
        parts.append((table.bbox[1], Block("table", rows=rows, page=number)))

    def outside(thing) -> bool:
        middle = (thing["top"] + thing["bottom"]) / 2
        return not any(t.bbox[1] <= middle <= t.bbox[3] for t in tables)

    for line in page.filter(outside).extract_text_lines(return_chars=True):
        letters = [char for char in line["chars"] if char["text"].strip()]
        if letters:
            size = Counter(round(char["size"], 1) for char in letters).most_common(1)[0][0]
            bold = sum("Bold" in char["fontname"] for char in letters) > len(letters) / 2
            found = _Line(clean(line["text"]), line["top"], line["bottom"], size, bold, number)
            parts.append((line["top"], found))
    return [part for _, part in sorted(parts, key=lambda part: part[0])]


def _without_margins(pages: list[list[_Line | Block]], body: float) -> list[_Line | Block]:
    """Drops headers and footers: the first or last line of a page when it is in small print, or
    returns on most pages apart from its numbers."""

    def shape(line: _Line) -> str:
        return re.sub(r"\d+", "#", line.text)

    edges = Counter()
    for parts in pages:
        lines = [part for part in parts if isinstance(part, _Line)]
        edges.update({shape(line) for line in lines[:1] + lines[-1:]})
    repeated = {text for text, count in edges.items() if count >= max(2, len(pages) * 0.6)}
    kept = []
    for parts in pages:
        lines = [part for part in parts if isinstance(part, _Line)]
        margins = [
            line
            for line in lines[:1] + lines[-1:]
            if shape(line) in repeated or line.size < body * 0.85
        ]
        kept += [part for part in parts if not any(part is line for line in margins)]
    return kept


def _pdf(data: bytes) -> list[Block]:
    try:
        with pdfplumber.open(io.BytesIO(data)) as pdf:
            pages = [_pdf_page(page, number) for number, page in enumerate(pdf.pages, start=1)]
    except PdfminerException as error:
        raise Unreadable("This PDF is damaged or protected with a password") from error

    weight = Counter()
    for part in chain.from_iterable(pages):
        if isinstance(part, _Line):
            weight[part.size] += len(part.text)
    if not weight:
        return []
    body = weight.most_common(1)[0][0]  # the size most letters have
    parts = _without_margins(pages, body)
    lines = [part for part in parts if isinstance(part, _Line)]

    def is_heading(line: _Line) -> bool:
        larger = line.size >= body * 1.12
        return len(line.text) < 120 and (larger or (line.bold and not line.text.endswith(".")))

    sizes = sorted({line.size for line in lines if is_heading(line)}, reverse=True)
    blocks: list[Block] = []
    previous: _Line | None = None
    for part in parts:
        if isinstance(part, Block):
            blocks.append(part)
            previous = None
            continue
        heading, last = is_heading(part), blocks[-1] if blocks else None
        # A line belongs to the block above it if it follows closely in the same style.
        close = previous is not None and (
            previous.page == part.page
            and part.top - previous.bottom < part.size * 0.75
            and previous.size == part.size
        )
        if heading:
            if close and last and last.kind == "heading":
                last.text += " " + part.text
            else:
                level = sizes.index(part.size) + 1
                blocks.append(Block("heading", part.text, level=level, page=part.page))
        elif BULLET.match(part.text):
            blocks.append(Block("item", BULLET.sub("", part.text), page=part.page))
        elif (
            last and last.kind in ("paragraph", "item") and _continues(last, previous, part, close)
        ):
            last.text += " " + part.text
        else:
            blocks.append(Block("paragraph", part.text, page=part.page))
        previous = part
    return blocks


def _continues(last: Block, previous: _Line | None, line: _Line, close: bool) -> bool:
    if close:
        return True
    # A paragraph that goes on at the top of the next page.
    new_page = previous is not None and previous.page != line.page
    return new_page and last.text[-1] not in ".:!?" and line.text[:1].islower()
