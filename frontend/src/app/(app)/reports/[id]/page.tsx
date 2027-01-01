"use client";

import { Download } from "lucide-react";
import { use, useMemo } from "react";
import { Annotated, Withheld } from "@/components/annotated";
import { Loading, Problem, Title } from "@/components/ui";
import { useApi } from "@/lib/api";
import { day } from "@/lib/format";
import type { ReportDetail } from "@/lib/types";

export default function ReportPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params);
  const { data, error } = useApi<ReportDetail>(`/reports/${id}`);
  // A report with one section often has the title of the report as its heading.
  const sections = useMemo(
    () =>
      data?.sections.map(({ heading, content }) => ({
        heading: heading === data.title ? undefined : heading,
        content,
      })) ?? [],
    [data],
  );
  if (!data) return error ? <Problem>{error.message}</Problem> : <Loading />;
  return (
    <article>
      <Title
        aside={
          !data.withheld && (
            <a
              href={`/api/reports/${id}/file`}
              className="inline-flex min-h-11 items-center gap-2 rounded-md border border-ink/35 px-5 font-semibold hover:border-ink"
            >
              <Download size={18} aria-hidden /> Download for Word
            </a>
          )
        }
      >
        {data.title}
      </Title>
      <p className="mt-3 text-soft">{day(data.created_at)}</p>
      <div className="mt-9">
        {data.withheld ? <Withheld /> : <Annotated sections={sections} sources={data.sources} />}
      </div>
    </article>
  );
}
