"use client";

import { Check, CircleAlert, Clock, X } from "lucide-react";
import Link from "next/link";
import { use, useState } from "react";
import { useSWRConfig } from "swr";
import { Button, field, Loading, Problem, Status, textLink } from "@/components/ui";
import { api, ApiError, useApi } from "@/lib/api";
import { ago, CATEGORY, count, day, link, money, shortDay } from "@/lib/format";
import type { Approval, Line, RequestDetail, Sources, TripDetails } from "@/lib/types";

function Reason({ line, sources }: { line: Line; sources: Sources }) {
  if (!line.reason) return null;
  const source = line.source && sources[line.source.passage];
  return (
    <span className="block text-[0.95rem] text-soft">
      {line.reason}.{" "}
      {source && (
        <Link
          href={link(source.document.id, source.id, line.source!.unit, line.source!.unit + 1)}
          className={textLink}
        >
          See the rule
        </Link>
      )}
    </span>
  );
}

function Trip({ details, sources }: { details: TripDetails; sources: Sources }) {
  return (
    <>
      <p className="mt-3 text-lg text-soft">
        {day(details.from)} to {day(details.to)}
      </p>
      {details.late_days > 0 && (
        <p className="mt-5 flex gap-2 rounded-md bg-wait-wash px-4 py-3 text-wait">
          <CircleAlert size={19} className="mt-0.5 shrink-0" aria-hidden />
          {count(details.late_days, "day")} after the deadline of {day(details.deadline)}, so
          Finance has to agree as well.
        </p>
      )}
      {details.policy_changed && (
        <p className="mt-5 flex gap-2 rounded-md bg-wait-wash px-4 py-3 text-wait">
          <CircleAlert size={19} className="mt-0.5 shrink-0" aria-hidden />
          The policy has been changed since this calculation was written, so a rule could not be
          found in it. Check the amounts against the current policy.
        </p>
      )}
      <table className="mt-6 w-full border-collapse text-left">
        <thead>
          <tr className="border-b-2 border-ink align-bottom">
            <th className="py-2 font-semibold">Expense</th>
            <th className="w-24 py-2 text-right font-semibold sm:w-32">Paid</th>
            <th className="w-24 py-2 text-right font-semibold sm:w-32">Paid back</th>
          </tr>
        </thead>
        <tbody>
          {details.lines.map((line) => (
            <tr key={line.expense} className="border-b border-rule align-top">
              <td className="py-3 pr-4">
                {line.description}
                <span className="text-soft"> {shortDay(line.date)}</span>
                <Reason line={line} sources={sources} />
              </td>
              <td className="py-3 text-right tabular-nums">{line.paid.toLocaleString("en-IN")}</td>
              <td
                className={`py-3 text-right tabular-nums ${line.refunded < line.paid ? "font-semibold" : ""}`}
              >
                {line.refunded.toLocaleString("en-IN")}
              </td>
            </tr>
          ))}
        </tbody>
        <tfoot>
          <tr className="text-lg font-semibold">
            <td className="py-3">Total in INR</td>
            <td className="py-3 text-right tabular-nums">{details.paid.toLocaleString("en-IN")}</td>
            <td className="py-3 text-right tabular-nums">
              {details.refunded.toLocaleString("en-IN")}
            </td>
          </tr>
        </tfoot>
      </table>
    </>
  );
}

function Approvals({ approvals, draft }: { approvals: Approval[]; draft: boolean }) {
  if (!approvals.length) return null;
  return (
    <section>
      <h2 className="text-2xl">{draft ? "Who will have to agree" : "Who has to agree"}</h2>
      <ol className="mt-3 space-y-4">
        {approvals.map((approval, index) => (
          <li key={index} className="flex gap-3">
            {approval.decision === "approved" ? (
              <Check size={20} className="mt-0.5 shrink-0 text-good" aria-hidden />
            ) : approval.decision === "declined" ? (
              <X size={20} className="mt-0.5 shrink-0 text-bad" aria-hidden />
            ) : (
              <Clock size={20} className="mt-0.5 shrink-0 text-soft" aria-hidden />
            )}
            <div className="leading-snug">
              <p className="font-semibold">{approval.who}</p>
              <p className="text-soft">{approval.reason}</p>
              {approval.decision && (
                <p>
                  {approval.decision === "approved" ? "Approved" : "Declined"} by{" "}
                  {approval.decided_by}, {ago(approval.decided_at!).toLowerCase()}
                </p>
              )}
              {approval.note && <p className="mt-1 font-text text-lg">“{approval.note}”</p>}
            </div>
          </li>
        ))}
      </ol>
    </section>
  );
}

export default function RequestPage({ params }: { params: Promise<{ number: string }> }) {
  const { number } = use(params);
  const path = `/requests/${number}`;
  const { data, error, mutate } = useApi<RequestDetail>(path);
  const { mutate: refresh } = useSWRConfig();
  const [note, setNote] = useState("");
  const [problem, setProblem] = useState("");
  const [busy, setBusy] = useState(false);
  if (!data) return error ? <Problem>{error.message}</Problem> : <Loading />;

  async function act(action: "submit" | "withdraw" | "decide", body?: unknown) {
    setBusy(true);
    setProblem("");
    try {
      await mutate(await api<RequestDetail>(`${path}/${action}`, "POST", body), {
        revalidate: false,
      });
      void refresh("/requests");
    } catch (failure) {
      setProblem((failure as ApiError).message);
      void mutate();
    } finally {
      setBusy(false);
    }
  }

  const draft = data.status === "draft";
  return (
    <div className="grid gap-x-16 gap-y-12 lg:grid-cols-[minmax(0,1fr)_21rem]">
      <article className="min-w-0">
        <p className="flex flex-wrap items-center gap-3 text-soft">
          Request {data.number}
          {!data.mine && ` from ${data.person}`}
          <Status value={data.status} />
        </p>
        <h1 className="mt-2 text-4xl sm:text-5xl">{data.title}</h1>
        {"lines" in data.details ? (
          <Trip details={data.details} sources={data.sources} />
        ) : (
          <>
            <p className="mt-3 text-lg text-soft">
              {CATEGORY[data.details.category] ?? data.details.category}
            </p>
            <p className="mt-5 max-w-prose font-text text-[1.3rem] leading-relaxed whitespace-pre-line">
              {data.details.text}
            </p>
          </>
        )}
        {data.question_id && (
          <p className="mt-7">
            <Link href={`/questions/${data.question_id}`} className={textLink}>
              The question this came from
            </Link>
          </p>
        )}
      </article>
      <aside className="space-y-9 lg:pt-2">
        {draft && data.mine && (
          <section className="space-y-4 rounded-lg border-2 border-ink p-5">
            <p>Nothing has been sent yet. Check the details, then send it in your name.</p>
            <Problem>{problem}</Problem>
            <div className="flex flex-wrap gap-3">
              <Button tone="primary" disabled={busy} onClick={() => act("submit")}>
                Send request
              </Button>
              <Button disabled={busy} onClick={() => act("withdraw")}>
                Discard
              </Button>
            </div>
          </section>
        )}
        {data.may_decide && (
          <section className="space-y-4 rounded-lg border-2 border-ink p-5">
            <h2 className="text-2xl">Your decision</h2>
            {data.amount !== null && (
              <p>
                {data.person} asks for {money(data.amount)}.
              </p>
            )}
            <label className="block">
              <span className="mb-1 block font-semibold">Note, needed when you decline</span>
              <textarea
                rows={3}
                maxLength={1000}
                className={field}
                value={note}
                onChange={(event) => setNote(event.target.value)}
              />
            </label>
            <Problem>{problem}</Problem>
            <div className="flex flex-wrap gap-3">
              <Button
                tone="primary"
                disabled={busy}
                onClick={() => act("decide", { approve: true, note })}
              >
                Approve
              </Button>
              <Button
                disabled={busy || !note.trim()}
                onClick={() => act("decide", { approve: false, note })}
              >
                Decline
              </Button>
            </div>
          </section>
        )}
        <Approvals approvals={data.approvals} draft={draft} />
        {data.mine && data.status === "waiting" && (
          <div className="space-y-4">
            <Problem>{problem}</Problem>
            <Button disabled={busy} onClick={() => act("withdraw")}>
              Withdraw request
            </Button>
          </div>
        )}
      </aside>
    </div>
  );
}
