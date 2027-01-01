"use client";

import Link from "next/link";
import { useLayoutEffect, useMemo, useRef, useState } from "react";
import { annotate, stack, type Note, type Span } from "@/lib/annotate";
import { link, place } from "@/lib/format";
import type { Piece, Source, Sources } from "@/lib/types";

/** The cited sentences with one sentence on each side, so that they can be judged in context. */
function Excerpt({ source, note }: { source: Source; note: Note }) {
  const units = source.blocks.flatMap((block) => block.units);
  const [before, after] = [units[note.start - 1], units[note.end]];
  return (
    <blockquote className="mt-1.5 font-text text-[1.03rem] leading-snug">
      {before && <span className="text-soft">{before} </span>}
      <mark className="marked marked-pale bg-transparent text-inherit">
        {units.slice(note.start, note.end).join(" ")}
      </mark>
      {after && <span className="text-soft"> {after}</span>}
    </blockquote>
  );
}

function MarginNote({
  note,
  source,
  active,
  onActive,
}: {
  note: Note;
  source: Source;
  active: boolean;
  onActive: (number: number | null) => void;
}) {
  return (
    <div
      onMouseEnter={() => onActive(note.number)}
      onMouseLeave={() => onActive(null)}
      className={`border-l-4 pl-4 ${active ? "border-marker" : "border-rule"}`}
    >
      <p className="leading-snug">
        <span className="font-semibold tabular-nums">{note.number}</span>{" "}
        <Link
          href={link(source.document.id, note.passage, note.start, note.end)}
          className="font-semibold text-plum underline-offset-3 hover:underline"
        >
          {source.document.title}
        </Link>
        <span className="block text-sm text-soft">
          {place(source)}
          {!source.document.current && ". A newer version exists"}
        </span>
      </p>
      <Excerpt source={source} note={note} />
    </div>
  );
}

/**
 * Text with its sources in the margin. On a wide screen each note sits beside the sentence it
 * belongs to. On a narrow one the notes follow the text.
 */
export function Annotated({
  sections,
  sources,
}: {
  sections: { heading?: string; content: Piece[] }[];
  sources: Sources;
}) {
  const { texts, notes } = useMemo(() => {
    const all: { heading?: string; paragraphs: Span[][] }[] = [];
    let found: Note[] = [];
    for (const section of sections) {
      const result = annotate(section.content, found);
      found = result.notes;
      all.push({ heading: section.heading, paragraphs: result.paragraphs });
    }
    return { texts: all, notes: found.filter((note) => sources[note.passage]) };
  }, [sections, sources]);

  const text = useRef<HTMLDivElement>(null);
  const margin = useRef<HTMLDivElement>(null);
  const [tops, setTops] = useState<number[]>([]);
  const [height, setHeight] = useState(0);
  const [active, setActive] = useState<number | null>(null);

  useLayoutEffect(() => {
    const arrange = () => {
      const [left, right] = [text.current!, margin.current!];
      const origin = left.getBoundingClientRect().top;
      const wanted = notes.map((note) => {
        const marker = left.querySelector(`[data-note="${note.number}"]`);
        return marker ? marker.getBoundingClientRect().top - origin : 0;
      });
      const heights = [...right.children].map((child) => (child as HTMLElement).offsetHeight);
      const places = stack(wanted, heights);
      setTops(places);
      setHeight(places.length ? places.at(-1)! + heights.at(-1)! : 0);
    };
    arrange();
    const watcher = new ResizeObserver(arrange);
    watcher.observe(text.current!);
    void document.fonts.ready.then(arrange);
    return () => watcher.disconnect();
  }, [notes]);

  return (
    <div className="grid gap-x-12 gap-y-8 lg:grid-cols-[minmax(0,1fr)_21rem]">
      <div ref={text} className="max-w-[40rem] font-text text-[1.3rem] leading-relaxed">
        {texts.map((section, index) => (
          <section key={index}>
            {section.heading && (
              <h2 className="mt-9 mb-3 text-3xl first:mt-0">{section.heading}</h2>
            )}
            {section.paragraphs.map((spans, number) => (
              <p key={number} className="mb-5 whitespace-pre-line">
                {spans.map((span, place) =>
                  span.notes.length ? (
                    <span
                      key={place}
                      data-note={span.notes[0]!.number}
                      onMouseEnter={() => setActive(span.notes[0]!.number)}
                      onMouseLeave={() => setActive(null)}
                    >
                      <span
                        className={`marked ${active === span.notes[0]!.number ? "" : "marked-pale"}`}
                      >
                        {span.text.trim()}
                      </span>
                      {span.notes
                        .filter((note) => !spans[place + 1]?.notes.includes(note))
                        .map((note) => (
                          <sup
                            key={note.number}
                            className="ml-1 font-sans text-[0.62em] font-semibold text-plum"
                          >
                            <a href={`#note-${note.number}`} aria-label={`Source ${note.number}`}>
                              {note.number}
                            </a>
                          </sup>
                        ))}{" "}
                    </span>
                  ) : (
                    <span key={place}>{span.text}</span>
                  ),
                )}
              </p>
            ))}
          </section>
        ))}
      </div>
      <aside aria-label="Sources">
        <div
          ref={margin}
          className="relative max-lg:space-y-6 max-lg:border-t max-lg:border-rule max-lg:pt-6"
          style={{ minHeight: height }}
        >
          {notes.map((note, index) => (
            <div
              key={note.number}
              id={`note-${note.number}`}
              className="inset-x-0 scroll-mt-6 lg:absolute"
              style={{ top: tops[index] ?? 0 }}
            >
              <MarginNote
                note={note}
                source={sources[note.passage]!}
                active={active === note.number}
                onActive={setActive}
              />
            </div>
          ))}
        </div>
      </aside>
    </div>
  );
}

export function Withheld() {
  return (
    <p className="max-w-prose rounded-md bg-tint px-5 py-4 text-lg">
      This text was based on a document that you can no longer read, so it is hidden. Ask the
      question again to get an answer from the documents you can read today.
    </p>
  );
}
