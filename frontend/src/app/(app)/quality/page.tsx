"use client";

import { Loading, Problem, Title } from "@/components/ui";
import { useApi } from "@/lib/api";
import { count, percent } from "@/lib/format";
import type { Quality } from "@/lib/types";

const METHODS = ["words", "meaning", "merged", "reranked"] as const;
const SHORT = { words: "Words", meaning: "Meaning", merged: "Both", reranked: "Reranked" };

function Retrieval({ data }: { data: NonNullable<Quality["retrieval"]> }) {
  return (
    <section>
      <h2 className="text-3xl">Does search find the right passage?</h2>
      <p className="mt-2 max-w-prose text-lg text-soft">
        {data.questions} questions with a known answer were put to each method. The application uses
        the last one.
      </p>
      <p className="mt-6 flex flex-wrap gap-x-7 gap-y-1">
        <span className="flex items-center gap-2">
          <span className="size-3 rounded-full bg-plum" aria-hidden /> Right passage is first
        </span>
        <span className="flex items-center gap-2">
          <span className="size-3 rounded-full border-2 border-plum bg-white" aria-hidden /> Right
          passage is among the first five
        </span>
      </p>
      <table className="mt-4 w-full border-collapse text-left">
        <thead>
          <tr className="border-b-2 border-ink align-bottom">
            <th className="py-2 font-semibold">Method</th>
            <th className="hidden w-[45%] py-2 font-normal text-soft md:table-cell">
              <span className="flex justify-between">
                <span>0%</span>
                <span>50%</span>
                <span>100%</span>
              </span>
            </th>
            <th className="w-20 py-2 text-right font-semibold sm:w-28">First</th>
            <th className="w-20 py-2 text-right font-semibold sm:w-28">First five</th>
          </tr>
        </thead>
        <tbody>
          {data.methods.map((method) => (
            <tr key={method.key} className="border-b border-rule">
              <th className="py-3.5 pr-4 font-normal">{method.name}</th>
              <td
                className="hidden md:table-cell"
                title={`${method.name}: first ${percent(method.top_1)}, among five ${percent(method.top_5)}`}
              >
                <span className="relative block h-6" aria-hidden>
                  <span className="absolute inset-x-0 top-1/2 h-px bg-rule" />
                  <span className="absolute inset-y-0 left-1/2 w-px bg-rule" />
                  <span
                    className="absolute top-1/2 h-0.5 -translate-y-1/2 bg-plum"
                    style={{
                      left: percent(method.top_1),
                      width: percent(method.top_5 - method.top_1),
                    }}
                  />
                  <span
                    className="absolute top-1/2 size-3 -translate-1/2 rounded-full border-2 border-plum bg-white"
                    style={{ left: percent(method.top_5) }}
                  />
                  <span
                    className="absolute top-1/2 size-3 -translate-1/2 rounded-full bg-plum ring-2 ring-white"
                    style={{ left: percent(method.top_1) }}
                  />
                </span>
              </td>
              <td className="py-3.5 text-right tabular-nums">{percent(method.top_1)}</td>
              <td className="py-3.5 text-right tabular-nums">{percent(method.top_5)}</td>
            </tr>
          ))}
        </tbody>
      </table>

      <h3 className="mt-10 text-lg">How often it is first, by the way the question is asked</h3>
      <div className="mt-2 overflow-x-auto">
        <table className="w-full min-w-[34rem] border-collapse text-left">
          <thead>
            <tr className="border-b-2 border-ink">
              <th className="py-2 font-semibold">The question uses</th>
              {METHODS.map((method) => (
                <th key={method} className="py-2 pl-4 text-right font-semibold">
                  {SHORT[method]}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {data.styles.map((style) => (
              <tr key={style.name} className="border-b border-rule">
                <th className="py-3 pr-4 font-normal">
                  {style.name}{" "}
                  <span className="text-soft">({count(style.questions, "question")})</span>
                </th>
                {METHODS.map((method) => (
                  <td key={method} className="py-3 text-right tabular-nums">
                    {percent(style[method])}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="mt-5 max-w-prose">
        {count(data.unanswerable, "more question")} had no answer in the documents. For{" "}
        {Math.round(data.silent * data.unanswerable)} of them search correctly found nothing. For{" "}
        {percent(data.answered)} of the others the right passage was rated good enough to use.
      </p>
    </section>
  );
}

function Access({ data }: { data: NonNullable<Quality["access"]> }) {
  return (
    <section>
      <h2 className="text-3xl">Does anybody see what they may not read?</h2>
      <p className="mt-2 max-w-prose text-lg text-soft">
        Every question was asked as every person, and everything that reached the answer was
        checked.
      </p>
      <p className="mt-6 max-w-prose font-text text-2xl leading-snug">
        {data.asked} questions, {data.leaks === 0 ? "no leaks" : count(data.leaks, "leak")}.
      </p>
      <p className="mt-2 max-w-prose">
        Of {data.allowed} questions whose answer the person may read, {data.answered} were answered
        from the right passage.
      </p>
      <table className="mt-6 w-full max-w-2xl border-collapse text-left">
        <thead>
          <tr className="border-b-2 border-ink">
            <th className="py-2 font-semibold">Person</th>
            <th className="py-2 text-right font-semibold">Questions they may have answered</th>
          </tr>
        </thead>
        <tbody>
          {data.people.map((person) => (
            <tr key={person.name} className="border-b border-rule">
              <th className="py-2.5 pr-4 font-normal">
                {person.name} <span className="text-soft">{person.title}</span>
              </th>
              <td className="py-2.5 text-right tabular-nums">{person.may_find}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </section>
  );
}

export default function QualityPage() {
  const { data, error } = useApi<Quality>("/quality");
  if (!data) return error ? <Problem>{error.message}</Problem> : <Loading />;
  return (
    <>
      <Title>How good are the answers?</Title>
      <div className="mt-10 max-w-4xl space-y-16">
        {data.retrieval && <Retrieval data={data.retrieval} />}
        {data.access && <Access data={data.access} />}
        {!data.retrieval && !data.access && (
          <p className="max-w-prose text-lg text-soft">
            There are no results yet. Run the evaluations in the backend with --save to see them
            here.
          </p>
        )}
      </div>
    </>
  );
}
