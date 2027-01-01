"use client";

import { Plus } from "lucide-react";
import Link from "next/link";
import { useState } from "react";
import { useMe } from "@/components/shell";
import { Button, field, Loading, Problem, Title } from "@/components/ui";
import { UploadForm } from "@/components/upload";
import { useApi } from "@/lib/api";
import { count, day, KIND } from "@/lib/format";
import type { Document } from "@/lib/types";

export default function Documents() {
  const me = useMe();
  const { data, error } = useApi<Document[]>("/documents");
  const { data: groups } = useApi<Record<string, string>>("/documents/groups");
  const [filter, setFilter] = useState("");
  const [adding, setAdding] = useState(false);
  if (!data || !groups) return error ? <Problem>{error.message}</Problem> : <Loading />;
  const found = data.filter((document) =>
    document.title.toLowerCase().includes(filter.trim().toLowerCase()),
  );

  return (
    <>
      <Title
        aside={
          me.librarian &&
          !adding && (
            <Button tone="primary" onClick={() => setAdding(true)}>
              <Plus size={19} /> Add document
            </Button>
          )
        }
      >
        Documents
      </Title>
      <p className="mt-3 max-w-prose text-lg text-soft">
        These {count(data.length, "document")} are the ones that you may read, and the only ones
        that are searched when you ask something.
      </p>
      {adding && (
        <div className="mt-7 max-w-2xl rounded-lg border-2 border-ink p-5 sm:p-6">
          <UploadForm groups={groups} onClose={() => setAdding(false)} />
        </div>
      )}
      <input
        type="search"
        aria-label="Find by title"
        placeholder="Find by title"
        value={filter}
        onChange={(event) => setFilter(event.target.value)}
        className={`${field} mt-7 max-w-sm`}
      />
      <ul className="mt-5 divide-y divide-rule border-y border-rule">
        {found.map((document) => (
          <li
            key={document.id}
            className="grid gap-x-8 gap-y-1 py-4 md:grid-cols-[minmax(0,1fr)_14rem_14rem] md:items-baseline"
          >
            <Link
              href={`/documents/${document.id}`}
              className="font-text text-[1.4rem] leading-snug underline-offset-4 hover:underline"
            >
              {document.title}
            </Link>
            <p className="text-soft">{document.groups.map((group) => groups[group]).join(", ")}</p>
            <p className="text-soft">
              {KIND[document.kind]}, {day(document.created_at)}
              {document.version > 1 && `, version ${document.version}`}
            </p>
          </li>
        ))}
      </ul>
      {found.length === 0 && (
        <p className="mt-6 text-soft">
          No title contains “{filter}”. To search inside the documents,{" "}
          <Link href="/" className="underline">
            ask a question
          </Link>
          .
        </p>
      )}
    </>
  );
}
