"use client";

import { LogOut } from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { createContext, useContext, type ReactNode } from "react";
import { api, useApi } from "@/lib/api";
import type { Me, Request } from "@/lib/types";
import { Loading, Problem } from "./ui";

const PAGES = [
  ["/", "Ask"],
  ["/documents", "Documents"],
  ["/requests", "Requests"],
  ["/reports", "Reports"],
  ["/quality", "Quality"],
] as const;

const MeContext = createContext<Me | null>(null);

export function useMe(): Me {
  const me = useContext(MeContext);
  if (!me) throw new Error("useMe needs Shell above it");
  return me;
}

async function signOut() {
  await api("/auth/logout", "POST");
  window.location.replace("/login");
}

export function Shell({ children }: { children: ReactNode }) {
  const path = usePathname();
  const { data: me, error } = useApi<Me>("/auth/me");
  const { data: requests } = useApi<Request[]>(me ? "/requests" : null, {
    refreshInterval: 30_000,
  });
  if (!me)
    return <div className="p-8">{error ? <Problem>{error.message}</Problem> : <Loading />}</div>;
  const here = (href: string) =>
    href === "/" ? path === "/" || path.startsWith("/questions") : path.startsWith(href);
  const toDecide = requests?.filter((request) => request.may_decide).length ?? 0;

  return (
    <MeContext value={me}>
      <header className="mx-auto flex max-w-[76rem] flex-wrap items-center gap-x-9 px-5 pt-3 sm:px-8 sm:pt-5">
        <Link href="/" className="py-2 font-text text-3xl font-medium tracking-tight">
          <span className="marked">Marginalia</span>
        </Link>
        <nav
          aria-label="Main"
          className="order-last -mx-5 w-screen overflow-x-auto md:order-none md:mx-0 md:w-auto"
        >
          <ul className="flex px-2.5 md:px-0">
            {PAGES.map(([href, name]) => (
              <li key={href}>
                <Link
                  href={href}
                  aria-current={here(href) ? "page" : undefined}
                  className="flex min-h-11 items-center px-2.5 font-medium text-soft hover:text-ink group aria-[current]:text-ink"
                >
                  <span className="decoration-2 underline-offset-8 group-aria-[current]:underline">
                    {name}
                  </span>
                  {href === "/requests" && toDecide > 0 && (
                    <span
                      className="ml-1.5 rounded bg-wait-wash px-1.5 text-sm font-semibold text-wait"
                      title={`${toDecide} waiting for your decision`}
                    >
                      {toDecide}
                    </span>
                  )}
                </Link>
              </li>
            ))}
          </ul>
        </nav>
        <div className="ml-auto flex items-center gap-1">
          <p className="text-right leading-tight">
            <span className="font-semibold">{me.name}</span>
            <span className="block text-sm text-soft">{me.title}</span>
          </p>
          <button
            type="button"
            onClick={signOut}
            aria-label="Sign out"
            title="Sign out"
            className="-mr-3 grid size-11 place-items-center text-soft hover:text-ink"
          >
            <LogOut size={19} />
          </button>
        </div>
      </header>
      <main className="mx-auto max-w-[76rem] px-5 pt-8 pb-20 sm:px-8 sm:pt-14">{children}</main>
    </MeContext>
  );
}
