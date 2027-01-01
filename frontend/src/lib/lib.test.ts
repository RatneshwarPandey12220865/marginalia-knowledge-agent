import { expect, test } from "vitest";
import { annotate, stack } from "./annotate";
import { money, place } from "./format";

const cite = (passage: string, start = 0) => ({ passage, start, end: start + 1 });

test("places are numbered in order and keep their number", () => {
  const { notes, paragraphs } = annotate([
    { text: "First. ", citations: [cite("a")] },
    { text: "Second. ", citations: [cite("b")] },
    { text: "First again. ", citations: [cite("a")] },
    { text: "Other sentence.", citations: [cite("a", 3)] },
  ]);
  expect(notes.map((note) => [note.passage, note.start, note.number])).toEqual([
    ["a", 0, 1],
    ["b", 0, 2],
    ["a", 3, 3],
  ]);
  expect(paragraphs).toHaveLength(1);
  expect(paragraphs[0]!.map((span) => span.notes[0]!.number)).toEqual([1, 2, 1, 3]);
});

test("sentences that follow each other share a note", () => {
  const { notes, paragraphs } = annotate([
    { text: "One. ", citations: [cite("a", 2)] },
    { text: "Two. ", citations: [cite("a", 3)] },
    { text: "Elsewhere. ", citations: [cite("b")] },
    { text: "Two again.", citations: [cite("a", 3)] },
  ]);
  expect(notes).toEqual([
    { passage: "a", start: 2, end: 4, number: 1 },
    { passage: "b", start: 0, end: 1, number: 2 },
  ]);
  expect(paragraphs[0]!.map((span) => span.notes[0]!.number)).toEqual([1, 1, 2, 1]);
});

test("empty lines start a paragraph and the note stays at the end of its text", () => {
  const { paragraphs } = annotate([
    { text: "One.\n\nTwo.\n\n", citations: [cite("a")] },
    { text: "\n\nThree.", citations: [] },
  ]);
  expect(paragraphs.map((spans) => spans.map((span) => span.text))).toEqual([
    ["One."],
    ["Two."],
    ["Three."],
  ]);
  expect(paragraphs.map((spans) => spans[0]!.notes.length)).toEqual([0, 1, 0]);
});

test("numbers go on from one section to the next", () => {
  const first = annotate([{ text: "A", citations: [cite("a")] }]);
  const second = annotate(
    [
      { text: "B", citations: [cite("b")] },
      { text: "A", citations: [cite("a")] },
    ],
    first.notes,
  );
  expect(second.paragraphs[0]!.map((span) => span.notes[0]!.number)).toEqual([2, 1]);
});

test("notes never cover each other and stay beside their text when there is room", () => {
  expect(stack([0, 10, 400], [100, 50, 50], 20)).toEqual([0, 120, 400]);
});

test("amounts and places", () => {
  expect(money(27510)).toBe("INR 27,510");
  expect(money(99.5)).toBe("INR 99.50");
  const passage = { id: "x", headings: ["Network", "VPN"], page: 3, blocks: [] };
  expect(place(passage)).toBe("Network, VPN, page 3");
  expect(place({ ...passage, headings: [], page: null })).toBe("Introduction");
});
