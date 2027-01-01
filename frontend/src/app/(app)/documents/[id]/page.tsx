"use client";

import { Download } from "lucide-react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { use, useEffect, useState } from "react";
import { PassageText } from "@/components/passage";
import { useMe } from "@/components/shell";
import { Button, Loading, Problem, textLink } from "@/components/ui";
import { GroupChoice, UploadForm } from "@/components/upload";
import { api, ApiError, useApi } from "@/lib/api";
import { ago, day, KIND } from "@/lib/format";
import type { DocumentDetail, Passage } from "@/lib/types";

const HOW: Record<string, string> = {
  opened: "opened it",
  downloaded: "downloaded it",
  answer: "got an answer from it",
};

/** Headings are shown where they change, not above every passage. */
function newHeadings(passage: Passage, previous?: Passage): [text: string, level: number][] {
  const before = previous?.headings ?? [];
  const same = passage.headings.findIndex((heading, index) => heading !== before[index]);
  return same < 0
    ? []
    : passage.headings.slice(same).map((heading, index) => [heading, same + index]);
}

function Librarian({
  document,
  groups,
  onChanged,
}: {
  document: DocumentDetail;
  groups: Record<string, string>;
  onChanged: () => void;
}) {
  const [open, setOpen] = useState<"access" | "version" | null>(null);
  const [chosen, setChosen] = useState(document.groups);
  const [problem, setProblem] = useState("");
  const { data: readers } = useApi<{ name: string; how: string; at: string }[]>(
    `/documents/${document.id}/readers`,
  );

  async function save() {
    try {
      await api(`/documents/${document.id}/access`, "PUT", { groups: chosen });
      setOpen(null);
      onChanged();
    } catch (error) {
      setProblem((error as ApiError).message);
    }
  }

  if (open === "version")
    return <UploadForm groups={groups} replaces={document} onClose={() => setOpen(null)} />;
  return (
    <div className="space-y-6">
      {open === "access" ? (
        <div className="space-y-4">
          <GroupChoice groups={groups} chosen={chosen} onChange={setChosen} />
          <p className="text-soft">This takes effect at once, also for answers given earlier.</p>
          <Problem>{problem}</Problem>
          <div className="flex gap-3">
            <Button tone="primary" onClick={save} disabled={chosen.length === 0}>
              Save
            </Button>
            <Button onClick={() => setOpen(null)}>Cancel</Button>
          </div>
        </div>
      ) : (
        <div className="flex flex-wrap gap-3">
          <Button onClick={() => setOpen("access")}>Change who may read it</Button>
          <Button onClick={() => setOpen("version")}>Add a new version</Button>
        </div>
      )}
      <div>
        <h3>Last readers</h3>
        <ul className="mt-2 space-y-1.5">
          {readers?.slice(0, 8).map((reader, index) => (
            <li key={index} className="leading-snug">
              {reader.name} {HOW[reader.how] ?? reader.how}{" "}
              <span className="text-soft">{ago(reader.at).toLowerCase()}</span>
            </li>
          ))}
        </ul>
      </div>
    </div>
  );
}

export default function DocumentPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params);
  const me = useMe();
  const query = useSearchParams();
  const { data, error, mutate } = useApi<DocumentDetail>(`/documents/${id}`, {
    revalidateOnFocus: false, // every look is written to the access log
  });
  const { data: groups } = useApi<Record<string, string>>("/documents/groups");
  const cited = query.get("passage");

  useEffect(() => {
    if (!data || !cited) return;
    const passage = document.getElementById(cited);
    (passage?.querySelector("[data-marked]") ?? passage)?.scrollIntoView({ block: "center" });
  }, [data, cited]);

  if (!data || !groups) return error ? <Problem>{error.message}</Problem> : <Loading />;
  const newest = data.versions.find((version) => version.current);
  const sections = data.passages.flatMap((passage, index) =>
    newHeadings(passage, data.passages[index - 1])
      .filter(([, level]) => level === 0)
      .map(([heading]) => ({ heading, id: passage.id })),
  );

  return (
    <>
      <h1 className="text-4xl sm:text-5xl">{data.title}</h1>
      <div className="mt-6 grid gap-x-16 gap-y-10 lg:grid-cols-[minmax(0,1fr)_19rem]">
        <article className="min-w-0 max-w-[43rem]">
          {!data.current && (
            <p className="mb-6 rounded-md bg-wait-wash px-4 py-3 text-wait">
              This is version {data.version}, which is no longer in force.{" "}
              {newest && (
                <Link href={`/documents/${newest.id}`} className="font-semibold underline">
                  Read the current version
                </Link>
              )}
            </p>
          )}
          <div className="font-text text-[1.2rem] *:first:*:first:mt-0 leading-relaxed">
            {data.passages.map((passage, index) => (
              <section key={passage.id} id={passage.id} className="scroll-mt-6">
                {newHeadings(passage, data.passages[index - 1]).map(([heading, level]) =>
                  level === 0 ? (
                    <h2 key={heading} className="mt-10 mb-2 text-3xl">
                      {heading}
                    </h2>
                  ) : (
                    <h3 key={heading} className="mt-7 mb-1 font-sans text-xl">
                      {heading}
                    </h3>
                  ),
                )}
                {passage.id === cited ? (
                  <PassageText
                    blocks={passage.blocks}
                    start={Number(query.get("start"))}
                    end={Number(query.get("end"))}
                  />
                ) : (
                  <PassageText blocks={passage.blocks} />
                )}
              </section>
            ))}
          </div>
        </article>
        <aside className="space-y-8 self-start max-lg:-order-1 lg:sticky lg:top-8 lg:max-h-[calc(100dvh-4rem)] lg:overflow-y-auto">
          <div>
            <p>
              {KIND[data.kind]}, version {data.version}
              <span className="block text-soft">
                Added by {data.uploaded_by}, {day(data.created_at)}
              </span>
            </p>
            <p className="mt-3">
              <span className="text-soft">May be read by</span>{" "}
              {data.groups.map((group) => groups[group]).join(", ")}
            </p>
            <a
              href={`/api/documents/${data.id}/file`}
              className={`mt-2 inline-flex min-h-11 items-center gap-2 ${textLink}`}
            >
              <Download size={18} aria-hidden /> Download original
            </a>
          </div>
          {sections.length > 1 && (
            <nav aria-label="Sections" className="max-lg:hidden">
              <h3>In this document</h3>
              <ul className="mt-2 space-y-1.5">
                {sections.map((section) => (
                  <li key={section.id}>
                    <a href={`#${section.id}`} className="text-soft hover:text-ink">
                      {section.heading}
                    </a>
                  </li>
                ))}
              </ul>
            </nav>
          )}
          {data.versions.length > 1 && (
            <div>
              <h3>Versions</h3>
              <ul className="mt-2 space-y-1.5">
                {data.versions.map((version) => (
                  <li key={version.id}>
                    {version.id === data.id ? (
                      <span className="font-semibold">Version {version.version}, shown here</span>
                    ) : (
                      <Link href={`/documents/${version.id}`} className={textLink}>
                        Version {version.version}
                        {version.current ? ", in force" : ""}
                      </Link>
                    )}
                  </li>
                ))}
              </ul>
            </div>
          )}
          {me.librarian && (
            <Librarian
              key={data.groups.join()}
              document={data}
              groups={groups}
              onChanged={() => mutate()}
            />
          )}
        </aside>
      </div>
    </>
  );
}
