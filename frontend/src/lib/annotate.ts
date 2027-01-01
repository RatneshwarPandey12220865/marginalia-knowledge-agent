import type { Citation, Piece } from "./types";

export interface Note extends Citation {
  number: number;
}

export interface Span {
  text: string;
  notes: Note[];
}

/**
 * Turns the pieces of an answer into paragraphs of spans, and numbers the cited places in the order
 * in which they appear. Sentences that follow each other in the document share one note, and a place
 * that is cited twice keeps its number.
 */
export function annotate(
  pieces: Piece[],
  before: Note[] = [],
): { paragraphs: Span[][]; notes: Note[] } {
  const notes = [...before];
  const noteFor = ({ passage, start, end }: Citation): Note => {
    const known = notes.find(
      (note) => note.passage === passage && note.start <= start && end <= note.end,
    );
    if (known) return known;
    const last = notes.at(-1);
    if (last?.passage === passage && last.end === start) {
      last.end = end;
      return last;
    }
    const note = { passage, start, end, number: notes.length + 1 };
    notes.push(note);
    return note;
  };
  const paragraphs: Span[][] = [[]];
  for (const piece of pieces) {
    const own = [...new Set(piece.citations.map(noteFor))];
    const parts = piece.text.split(/\n{2,}/);
    parts.forEach((text, index) => {
      if (index > 0) paragraphs.push([]);
      // The note belongs to the last part that has text in it.
      const last = parts.slice(index + 1).every((rest) => !rest.trim());
      if (text.trim()) paragraphs.at(-1)!.push({ text, notes: last ? own : [] });
    });
  }
  return { paragraphs: paragraphs.filter((spans) => spans.length), notes };
}

/** Moves notes down until none covers the one above it. `wanted` and `heights` are in pixels. */
export function stack(wanted: number[], heights: number[], gap = 20): number[] {
  let free = 0;
  return wanted.map((top, index) => {
    const place = Math.max(top, free);
    free = place + heights[index]! + gap;
    return place;
  });
}
