"use client";

import Link from "next/link";
import { Loading, Problem, Title } from "@/components/ui";
import { useApi } from "@/lib/api";
import { ago } from "@/lib/format";
import type { Report } from "@/lib/types";

export default function Reports() {
  const { data, error } = useApi<Report[]>("/reports");
  if (!data) return error ? <Problem>{error.message}</Problem> : <Loading />;
  return (
    <>
      <Title>Reports</Title>
      {data.length === 0 ? (
        <p className="mt-4 max-w-prose text-lg text-soft">
          You have no reports. Ask for one on the{" "}
          <Link href="/" className="underline">
            first page
          </Link>
          , for example “Write a report on how we protect customer data”. Every statement in it
          carries its source.
        </p>
      ) : (
        <ul className="mt-7 divide-y divide-rule border-y border-rule">
          {data.map((report) => (
            <li key={report.id}>
              <Link
                href={`/reports/${report.id}`}
                className="flex flex-wrap items-baseline justify-between gap-x-8 px-1 py-4 hover:bg-tint"
              >
                <span className="font-text text-[1.4rem] leading-snug">{report.title}</span>
                <span className="text-soft">{ago(report.created_at)}</span>
              </Link>
            </li>
          ))}
        </ul>
      )}
    </>
  );
}
