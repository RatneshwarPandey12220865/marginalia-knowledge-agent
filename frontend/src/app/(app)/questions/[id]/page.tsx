"use client";

import { Check, FileText, LoaderCircle, X } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { use, useMemo, useState } from "react";
import { Annotated, Withheld } from "@/components/annotated";
import { Button, Loading, Problem, Status, textLink } from "@/components/ui";
import { api, ApiError, useApi } from "@/lib/api";
import { count, money } from "@/lib/format";
import type { Question, QuestionDetail, Request, Step } from "@/lib/types";

function Steps({ steps, running }: { steps: Step[]; running: boolean }) {
  return (
    <ol className="space-y-2" aria-live="polite">
      {steps.map((step, index) => (
        <li key={index} className="flex gap-2.5">
          {step.failed ? (
            <X size={18} className="mt-1 shrink-0 text-bad" aria-label="Failed" />
          ) : (
            <Check size={18} className="mt-1 shrink-0 text-good" aria-label="Done" />
          )}
          <span>
            {step.label}
            {step.detail && <span className="block text-soft">{step.detail}</span>}
          </span>
        </li>
      ))}
      {running && (
        <li className="flex gap-2.5 text-soft">
          <LoaderCircle size={18} className="mt-1 shrink-0 motion-safe:animate-spin" aria-hidden />
          {steps.length ? "Reading and writing the answer" : "Looking for the right documents"}
        </li>
      )}
    </ol>
  );
}

/** What was prepared is shown as the slip of paper that it stands for. */
function Slip({ request }: { request: Request }) {
  return (
    <section className="flex max-w-[40rem] flex-wrap items-center justify-between gap-x-8 gap-y-4 rounded-lg border-2 border-ink p-5">
      <div>
        <p className="text-soft">Request {request.number}</p>
        <h2 className="text-2xl">{request.title}</h2>
        <p className="mt-2 flex flex-wrap items-center gap-3">
          <Status value={request.status} />
          {request.amount !== null && <span>{money(request.amount)} to be paid back</span>}
        </p>
      </div>
      <Link
        href={`/requests/${request.number}`}
        className="inline-flex min-h-11 items-center rounded-md bg-ink px-5 font-semibold text-white hover:bg-plum"
      >
        {request.status === "draft" ? "Check and send" : "Open request"}
      </Link>
    </section>
  );
}

export default function QuestionPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params);
  const router = useRouter();
  const [problem, setProblem] = useState("");
  const { data, error } = useApi<QuestionDetail>(`/questions/${id}`, {
    refreshInterval: (latest) => (latest?.status === "running" ? 700 : 0),
  });
  const sections = useMemo(() => [{ content: data?.answer ?? [] }], [data?.answer]);
  if (!data) return error ? <Problem>{error.message}</Problem> : <Loading />;
  const running = data.status === "running";

  async function again() {
    try {
      const next = await api<Question>("/questions", "POST", { text: data!.text });
      router.push(`/questions/${next.id}`);
    } catch (failure) {
      setProblem((failure as ApiError).message);
    }
  }

  return (
    <article>
      <h1 className="max-w-4xl text-3xl sm:text-[2.6rem]">{data.text}</h1>
      <div className="mt-7 max-w-[40rem]">
        {running ? (
          <Steps steps={data.steps} running />
        ) : (
          data.steps.length > 0 && (
            <details>
              <summary className="text-soft hover:text-ink">
                How this was answered, in {count(data.steps.length, "step")}
              </summary>
              <div className="mt-3">
                <Steps steps={data.steps} running={false} />
                <p className="mt-3 text-soft">
                  {data.model === "offline"
                    ? "Written by the built-in rules, without a language model."
                    : data.model && `Written by ${data.model}.`}
                </p>
              </div>
            </details>
          )
        )}
      </div>
      {data.status === "failed" && (
        <div className="mt-6 max-w-[40rem] space-y-4">
          <Problem>{data.error}</Problem>
          <Button onClick={again}>Ask again</Button>
        </div>
      )}
      {data.status === "done" && (
        <div className="mt-8 space-y-9">
          {data.withheld ? (
            <>
              <Withheld />
              <Button onClick={again}>Ask again</Button>
            </>
          ) : (
            <Annotated sections={sections} sources={data.sources} />
          )}
          {data.requests.map((request) => (
            <Slip key={request.number} request={request} />
          ))}
          {data.report && (
            <p className="flex items-center gap-2.5 text-lg">
              <FileText size={21} aria-hidden />
              <Link href={`/reports/${data.report.id}`} className={textLink}>
                {data.report.title}
              </Link>
            </p>
          )}
        </div>
      )}
      <div className="mt-6">
        <Problem>{problem}</Problem>
      </div>
      {!running && (
        <p className="mt-10">
          <Link href="/" className={textLink}>
            Ask something else
          </Link>
        </p>
      )}
    </article>
  );
}
