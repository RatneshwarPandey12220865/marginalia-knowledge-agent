"use client";

import { ArrowUp } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState, type FormEvent } from "react";
import { useMe } from "@/components/shell";
import { Problem } from "@/components/ui";
import { api, ApiError, useApi } from "@/lib/api";
import { ago, count } from "@/lib/format";
import type { Document, Question } from "@/lib/types";

const TRIP =
  "Find our employee travel reimbursement policy and prepare a reimbursement request for my latest trip.";
const EXAMPLES: [group: string, text: string][] = [
  ["leadership", "Are we buying Lindqvist?"],
  ["hr", "What does a senior engineer earn?"],
  ["finance", "Why did the operating margin fall?"],
  ["engineering", "The queue has three million messages"],
  ["managers", "How large a pay increase can I give someone in my team?"],
  ["everyone", "Can I carry unused vacation over to next year?"],
  ["everyone", "Somebody stole my phone, what now?"],
  ["everyone", "Open an IT ticket, my docking station no longer charges the laptop."],
  ["everyone", "Write a report on how we protect customer data."],
];

export default function Ask() {
  const me = useMe();
  const router = useRouter();
  const { data: questions } = useApi<Question[]>("/questions");
  const { data: documents } = useApi<Document[]>("/documents");
  const [text, setText] = useState("");
  const [problem, setProblem] = useState("");
  const [busy, setBusy] = useState(false);
  const examples = [
    TRIP,
    ...EXAMPLES.filter(([group]) => me.groups.includes(group))
      .map(([, example]) => example)
      .slice(0, 5),
  ];

  async function ask(question: string) {
    setBusy(true);
    setProblem("");
    try {
      const { id } = await api<Question>("/questions", "POST", { text: question });
      router.push(`/questions/${id}`);
    } catch (error) {
      setProblem((error as ApiError).message);
      setBusy(false);
    }
  }

  return (
    <div className="grid gap-x-16 gap-y-14 lg:grid-cols-[minmax(0,1fr)_19rem]">
      <div>
        <h1 className="text-4xl sm:text-5xl">What do you need to know, or to get done?</h1>
        <form
          onSubmit={(event: FormEvent) => {
            event.preventDefault();
            void ask(text);
          }}
          className="relative mt-7"
        >
          <textarea
            aria-label="Your question"
            rows={3}
            required
            minLength={3}
            maxLength={2000}
            value={text}
            onChange={(event) => setText(event.target.value)}
            onKeyDown={(event) => {
              if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) {
                event.preventDefault();
                event.currentTarget.form!.requestSubmit();
              }
            }}
            placeholder="Ask in your own words"
            className="block w-full resize-none rounded-lg border-2 border-ink bg-white p-4 pr-18 font-text text-[1.4rem] leading-snug placeholder:text-soft"
          />
          <button
            type="submit"
            disabled={busy || text.trim().length < 3}
            aria-label="Ask"
            title="Ask"
            className="absolute right-3 bottom-3 grid size-11 place-items-center rounded-md bg-ink text-white hover:bg-plum disabled:opacity-40"
          >
            <ArrowUp size={22} />
          </button>
        </form>
        <p className="mt-2.5 text-soft">
          {documents &&
            `Searches the ${count(documents.length, "document")} that you may read. Requests are prepared as drafts for you to send.`}
        </p>
        <div className="mt-3">
          <Problem>{problem}</Problem>
        </div>
        <h2 className="mt-9 text-2xl">Try one of these</h2>
        <ul className="mt-2 divide-y divide-rule border-y border-rule">
          {examples.map((example) => (
            <li key={example}>
              <button
                type="button"
                disabled={busy}
                onClick={() => ask(example)}
                className="w-full px-1 py-3 text-left font-text text-xl leading-snug hover:bg-marker-pale"
              >
                {example}
              </button>
            </li>
          ))}
        </ul>
      </div>
      <aside>
        <h2 className="text-2xl">Your questions</h2>
        {questions?.length === 0 && (
          <p className="mt-3 text-soft">
            Nothing yet. What you ask is kept here, and only you can see it.
          </p>
        )}
        <ul className="mt-3 space-y-4">
          {questions?.slice(0, 12).map((question) => (
            <li key={question.id} className="border-l-4 border-rule pl-4 hover:border-marker">
              <Link href={`/questions/${question.id}`} className="block leading-snug">
                <span className="line-clamp-2">{question.text}</span>
                <span className="text-sm text-soft">
                  {question.status === "running"
                    ? "Working on it"
                    : question.status === "failed"
                      ? `Not answered, ${ago(question.created_at)}`
                      : ago(question.created_at)}
                </span>
              </Link>
            </li>
          ))}
        </ul>
      </aside>
    </div>
  );
}
