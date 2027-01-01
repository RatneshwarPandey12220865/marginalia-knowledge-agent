"use client";

import { useRouter } from "next/navigation";
import { useState, type FormEvent } from "react";
import { useSWRConfig } from "swr";
import { api, ApiError } from "@/lib/api";
import type { Document } from "@/lib/types";
import { Button, Problem } from "./ui";

export function GroupChoice({
  groups,
  chosen,
  onChange,
}: {
  groups: Record<string, string>;
  chosen: string[];
  onChange: (groups: string[]) => void;
}) {
  return (
    <fieldset>
      <legend className="mb-1 font-semibold">Who may read it</legend>
      <div className="grid gap-x-6 sm:grid-cols-2">
        {Object.entries(groups).map(([key, name]) => (
          <label key={key} className="flex min-h-10 cursor-pointer items-center gap-2.5">
            <input
              type="checkbox"
              className="size-5 accent-plum"
              checked={chosen.includes(key)}
              onChange={(event) =>
                onChange(
                  event.target.checked ? [...chosen, key] : chosen.filter((other) => other !== key),
                )
              }
            />
            {name}
          </label>
        ))}
      </div>
    </fieldset>
  );
}

/** Adds a document, or a new version of `replaces`. */
export function UploadForm({
  groups,
  replaces,
  onClose,
}: {
  groups: Record<string, string>;
  replaces?: Document;
  onClose: () => void;
}) {
  const router = useRouter();
  const { mutate } = useSWRConfig();
  const [file, setFile] = useState<File | null>(null);
  const [chosen, setChosen] = useState<string[]>(replaces?.groups ?? []);
  const [problem, setProblem] = useState("");
  const [busy, setBusy] = useState(false);

  async function save(event: FormEvent) {
    event.preventDefault();
    if (!file) return;
    setBusy(true);
    setProblem("");
    const form = new FormData();
    form.append("file", file);
    chosen.forEach((group) => form.append("groups", group));
    if (replaces) form.append("replaces", replaces.id);
    try {
      const added = await api<Document>("/documents", "POST", form);
      void mutate("/documents");
      onClose();
      router.push(`/documents/${added.id}`);
    } catch (error) {
      setProblem((error as ApiError).message);
      setBusy(false);
    }
  }

  return (
    <form onSubmit={save} className="space-y-5">
      <h2 className="text-2xl">{replaces ? "Add a new version" : "Add a document"}</h2>
      <label className="block">
        <span className="mb-1 block font-semibold">File</span>
        <input
          type="file"
          required
          accept=".pdf,.docx,.md"
          onChange={(event) => setFile(event.target.files?.[0] ?? null)}
          className="block w-full text-soft file:mr-4 file:min-h-11 file:cursor-pointer file:rounded-md file:border file:border-solid file:border-ink/35 file:bg-white file:px-4 file:font-semibold file:text-ink"
        />
        <span className="mt-1.5 block text-soft">PDF, Word or Markdown. Scans cannot be read.</span>
      </label>
      <GroupChoice groups={groups} chosen={chosen} onChange={setChosen} />
      <Problem>{problem}</Problem>
      <div className="flex gap-3">
        <Button tone="primary" type="submit" disabled={busy || !file || chosen.length === 0}>
          {busy ? "Adding" : replaces ? "Add version" : "Add document"}
        </Button>
        <Button onClick={onClose}>Cancel</Button>
      </div>
    </form>
  );
}
