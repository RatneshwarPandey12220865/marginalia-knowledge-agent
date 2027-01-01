"""Saves an answer as a report and writes it as a Word document."""

import io
import re

import docx
from docx.shared import Pt
from sqlalchemy.orm import Session

from app.ingest.passages import units
from app.models import Passage, Question, Report

_HEADING = re.compile(r"^#{1,4} +(.+)$", re.MULTILINE)


def split_sections(answer: list[dict]) -> list[dict]:
    """Cuts the pieces of an answer at its "## " lines and keeps each piece's citations."""
    sections: list[dict] = [{"heading": "", "content": []}]
    for piece in answer:
        # With one group in the pattern, every second part is a heading.
        for index, part in enumerate(_HEADING.split(piece["text"])):
            if index % 2:
                sections.append({"heading": part.strip(), "content": []})
            elif part.strip():
                sections[-1]["content"].append({"text": part, "citations": piece["citations"]})
    return [section for section in sections if section["content"]]


def save_report(
    db: Session, question: Question, title: str, answer: list[dict], sources: list[str]
) -> Report:
    report = Report(
        user_id=question.user_id,
        question_id=question.id,
        title=title,
        sections=split_sections(answer),
        sources=sources,
    )
    db.add(report)
    return report


def to_word(db: Session, report: Report, author: str) -> bytes:
    document = docx.Document()
    document.styles["Normal"].font.name = "Calibri"
    document.styles["Normal"].font.size = Pt(11)
    document.core_properties.author, document.core_properties.title = author, report.title
    document.add_heading(report.title, level=0)
    document.add_paragraph(f"{author}, {report.created_at:%d %B %Y}")

    notes: dict[tuple, int] = {}  # one number per cited place, in order of appearance
    for section in report.sections:
        if section["heading"]:
            document.add_heading(section["heading"], level=1)
        paragraph = document.add_paragraph()
        for piece in section["content"]:
            for index, text in enumerate(re.split(r"\n{2,}", piece["text"])):
                if index:
                    paragraph = document.add_paragraph()
                paragraph.add_run(text if index else text.lstrip("\n"))
            for citation in piece["citations"]:
                key = (citation["passage"], citation["start"], citation["end"])
                number = notes.setdefault(key, len(notes) + 1)
                paragraph.add_run(f"[{number}] ").font.superscript = True

    if notes:
        document.add_heading("Sources", level=1)
    for (passage_id, start, end), number in notes.items():
        passage = db.get(Passage, passage_id)
        source = passage.document
        place = ", ".join([f"{source.title} (version {source.version})", *passage.headings])
        page = f", page {passage.page}" if passage.page else ""
        quote = " ".join(units(passage.blocks)[start:end])
        document.add_paragraph(f"[{number}] {place}{page}: “{quote}”")
    data = io.BytesIO()
    document.save(data)
    return data.getvalue()
