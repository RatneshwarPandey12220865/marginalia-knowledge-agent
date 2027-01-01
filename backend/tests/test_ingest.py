import io

import docx
import pytest

from app.ingest.parse import Block, Unreadable, parse
from app.ingest.passages import MAX_WORDS, cut, sentences, units
from app.seed import SAMPLES


def read(name):
    path = SAMPLES / name
    return cut(parse(path.read_bytes(), path.suffix[1:]))


def test_pdf_headings_pages_and_tables_are_found_again():
    title, drafts = read("travel-policy.pdf")
    assert title == "Travel and expense policy"
    assert [draft.headings for draft in drafts][1:4] == [
        ["Before you travel"],
        ["Flights and trains"],
        ["Hotels"],
    ]
    hotels = drafts[3]
    assert [block["kind"] for block in hotels.blocks] == ["paragraph", "table", "paragraph"]
    assert hotels.blocks[1]["units"][1] == (
        "City class: B, Cities: All other cities in India, Limit per night: INR 5,000"
    )
    assert (hotels.page, drafts[-1].page) == (1, 2)


@pytest.mark.parametrize("name", ["travel-policy.pdf", "quarterly-results.pdf"])
def test_headers_and_footers_are_not_content(name):
    title, drafts = read(name)
    everything = " ".join(unit for draft in drafts for unit in units(draft.blocks))
    assert f"{title}, page" not in everything
    assert "Fernhill Instruments" not in everything.replace("employees of Fernhill Instruments", "")


def test_word_and_markdown_give_the_same_structure():
    title, drafts = read("leave-policy.docx")
    assert title == "Leave policy"
    assert drafts[3].headings == ["Parental leave"]
    assert drafts[3].blocks[0]["units"][0] == "Who: Birth mother, Paid leave: 26 weeks"

    title, drafts = read("on-call-guide.md")
    assert title == "On-call guide for the device cloud"
    steps = next(draft for draft in drafts if draft.headings == ["First steps in an incident"])
    assert [block["kind"] for block in steps.blocks] == ["item"] * 4


def test_long_sections_are_cut_between_paragraphs():
    paragraphs = [Block("paragraph", f"Paragraph {n}. " + "word " * 80) for n in range(6)]
    _, drafts = cut([Block("heading", "Long", level=2), *paragraphs])
    assert len(drafts) == 3
    for draft in drafts:
        assert draft.headings == ["Long"]
        assert len(" ".join(units(draft.blocks)).split()) <= MAX_WORDS
    assert sum(len(draft.blocks) for draft in drafts) == 6  # nothing lost, nothing twice


def test_nested_headings_keep_their_path():
    source = (
        b"# Guide\n\n## Network\n\n### VPN\n\nOpen Fernlink.\n\n## Printing\n\nHold your card.\n"
    )
    _, drafts = cut(parse(source, "md"))
    assert [draft.headings for draft in drafts] == [["Network", "VPN"], ["Printing"]]


def test_sentences_survive_abbreviations_and_numbers():
    text = "Ask Dr. Rao. It costs INR 1,500.50 per day, e.g. Monday. Is that all? Yes."
    assert sentences(text) == [
        "Ask Dr. Rao.",
        "It costs INR 1,500.50 per day, e.g. Monday.",
        "Is that all?",
        "Yes.",
    ]


def empty_word_file():
    data = io.BytesIO()
    docx.Document().save(data)
    return data.getvalue()


@pytest.mark.parametrize(
    ("data", "kind"),
    [
        (b"%PDF-1.4 broken", "pdf"),
        (b"not a zip file", "docx"),
        (empty_word_file(), "docx"),
        (b"\xff\xfe\x00", "md"),
        (b"# Only a title", "md"),
    ],
)
def test_unusable_files_are_refused_with_a_reason(data, kind):
    with pytest.raises(Unreadable):
        parse(data, kind)
