"""Makes the sample company's PDF, Word and Markdown files from the texts in `source`.

    uv run python samples/build.py

The results are in the repository, so this only needs to run after a text has changed.
"""

import re
from pathlib import Path

import docx
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.platypus import Paragraph, SimpleDocTemplate, Table, TableStyle

HERE = Path(__file__).parent
BODY = ParagraphStyle("body", fontName="Helvetica", fontSize=10.5, leading=15, spaceAfter=9)
ITEM = ParagraphStyle("item", parent=BODY, leftIndent=14, spaceAfter=5)
HEADINGS = {
    1: ParagraphStyle("h1", fontName="Helvetica-Bold", fontSize=21, leading=26, spaceAfter=14),
    2: ParagraphStyle(
        "h2", fontName="Helvetica-Bold", fontSize=13, leading=17, spaceBefore=12, spaceAfter=6
    ),
}


def read(path: Path) -> tuple[dict[str, str], str]:
    _, head, body = path.read_text(encoding="utf-8").split("---\n", 2)
    return dict(line.split(": ", 1) for line in head.strip().splitlines()), body.lstrip()


def parts(body: str):
    """Yields (kind, content) for the few things the sample texts use."""
    for block in re.split(r"\n{2,}", body.strip()):
        if heading := re.match(r"(#+) (.*)", block):
            yield len(heading[1]), heading[2]
        elif block.startswith("|"):
            rows = [[c.strip() for c in line.strip("|").split("|")] for line in block.splitlines()]
            yield "table", [rows[0], *rows[2:]]
        else:
            yield "paragraph", block


def pdf(body: str, target: Path) -> None:
    title = body.splitlines()[0].removeprefix("# ")

    def margins(canvas, document):
        canvas.setFont("Helvetica", 8)
        canvas.drawString(60, 800, "Fernhill Instruments")
        canvas.drawRightString(535, 40, f"{title}, page {document.page}")

    flow = []
    for kind, content in parts(body):
        if kind == "table":
            cells = [[Paragraph(cell, BODY) for cell in row] for row in content]
            table = Table(cells, repeatRows=1, spaceBefore=4, spaceAfter=12)
            grid = [
                ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
                ("BACKGROUND", (0, 0), (-1, 0), colors.whitesmoke),
            ]
            table.setStyle(TableStyle(grid))
            flow.append(table)
        else:
            flow.append(Paragraph(content, HEADINGS.get(kind, BODY)))
    SimpleDocTemplate(
        str(target),
        pagesize=A4,
        leftMargin=60,
        rightMargin=60,
        topMargin=70,
        bottomMargin=70,
        title=title,
        invariant=True,
    ).build(flow, onFirstPage=margins, onLaterPages=margins)


def word(body: str, target: Path) -> None:
    document = docx.Document()
    for kind, content in parts(body):
        if kind == "table":
            table = document.add_table(rows=0, cols=len(content[0]), style="Table Grid")
            for row in content:
                for cell, text in zip(table.add_row().cells, row, strict=True):
                    cell.text = text
        elif kind == "paragraph":
            document.add_paragraph(content)
        else:
            document.add_heading(content, level=kind - 1)  # level 0 is Word's title
    document.save(target)


if __name__ == "__main__":
    for source in sorted((HERE / "source").glob("*.md")):
        about, body = read(source)
        target = HERE / f"{source.stem}.{about['format']}"
        if about["format"] == "md":
            target.write_text(body, encoding="utf-8", newline="\n")
        else:
            {"pdf": pdf, "docx": word}[about["format"]](body, target)
        print(target.name)
