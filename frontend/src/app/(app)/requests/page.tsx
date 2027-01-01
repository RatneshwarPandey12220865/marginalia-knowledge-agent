"use client";

import Link from "next/link";
import { Loading, Problem, Status, Title } from "@/components/ui";
import { useApi } from "@/lib/api";
import { ago, money } from "@/lib/format";
import type { Request } from "@/lib/types";

function List({ name, requests, who }: { name: string; requests: Request[]; who: boolean }) {
  if (!requests.length) return null;
  return (
    <section className="mt-10">
      <h2 className="text-2xl">{name}</h2>
      <ul className="mt-2 divide-y divide-rule border-y border-rule">
        {requests.map((request) => (
          <li key={request.number}>
            <Link
              href={`/requests/${request.number}`}
              className="grid grid-cols-[1fr_auto] items-center gap-x-8 gap-y-1 px-1 py-3.5 hover:bg-tint md:grid-cols-[3.5rem_minmax(0,1fr)_9rem_13rem]"
            >
              <span className="text-soft tabular-nums max-md:hidden">{request.number}</span>
              <span className="leading-snug max-md:col-span-2">
                <span className="font-text text-xl">{request.title}</span>
                <span className="block text-soft">
                  {who && `${request.person}, `}
                  {request.submitted_at
                    ? `sent ${ago(request.submitted_at).toLowerCase()}`
                    : `prepared ${ago(request.created_at).toLowerCase()}`}
                </span>
              </span>
              <span className="tabular-nums md:text-right">
                {request.amount !== null && money(request.amount)}
              </span>
              <span className="text-right md:text-left">
                <Status value={request.status} />
              </span>
            </Link>
          </li>
        ))}
      </ul>
    </section>
  );
}

export default function Requests() {
  const { data, error } = useApi<Request[]>("/requests");
  if (!data) return error ? <Problem>{error.message}</Problem> : <Loading />;
  return (
    <>
      <Title>Requests</Title>
      {data.length === 0 && (
        <p className="mt-4 max-w-prose text-lg text-soft">
          You have no requests. Ask for one in your own words, for example “Prepare a reimbursement
          for my latest trip” or “Open an IT ticket, my monitor is broken”, on the{" "}
          <Link href="/" className="underline">
            first page
          </Link>
          .
        </p>
      )}
      <List who name="Waiting for your decision" requests={data.filter((r) => r.may_decide)} />
      <List who={false} name="Yours" requests={data.filter((r) => r.mine)} />
      <List
        who
        name="Other requests you can see"
        requests={data.filter((r) => !r.mine && !r.may_decide)}
      />
    </>
  );
}
