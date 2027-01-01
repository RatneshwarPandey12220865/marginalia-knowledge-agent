"use client";

import { useRouter } from "next/navigation";
import { useState, type FormEvent } from "react";
import { useSWRConfig } from "swr";
import { Button, Field, field, Problem } from "@/components/ui";
import { api, ApiError, useApi } from "@/lib/api";

const DEMO = [
  ["Meera", "meera", "Sales engineer, just back from a trip"],
  ["Arjun", "arjun", "Head of sales, approves her requests"],
  ["Sunita", "sunita", "HR lead, looks after the documents"],
  ["Lin", "lin", "Finance controller"],
  ["Tomas", "tomas", "Platform engineer"],
  ["Ines", "ines", "Chief operating officer"],
] as const;

/** One cited sentence, as the product shows it. */
function Sample() {
  return (
    <figure className="mt-12 grid max-w-2xl gap-x-8 gap-y-5 sm:grid-cols-[1.25fr_1fr]">
      <p className="font-text text-[1.35rem] leading-relaxed">
        <span className="marked">Send your claim within 30 days after you are back.</span>
        <sup className="ml-1 font-sans text-[0.62em] font-semibold text-plum">1</sup> Your trip to
        Mumbai has not been claimed yet, so I have prepared the request for you to check.
      </p>
      <figcaption className="border-l-4 border-marker pl-4">
        <p className="leading-snug">
          <span className="font-semibold">1</span>{" "}
          <span className="font-semibold text-plum">Travel and expense policy</span>
          <span className="block text-sm text-soft">Submitting your expenses, page 2</span>
        </p>
        <p className="mt-1.5 font-text text-[1.03rem] leading-snug">
          <span className="marked marked-pale">
            Submit one reimbursement request per trip, within 30 days after your return.
          </span>
        </p>
      </figcaption>
    </figure>
  );
}

export default function Login() {
  const router = useRouter();
  const { mutate } = useSWRConfig();
  const { data: health } = useApi<{ demo: boolean }>("/health");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [problem, setProblem] = useState("");
  const [busy, setBusy] = useState(false);

  async function signIn(event?: FormEvent, demo?: string) {
    event?.preventDefault();
    setBusy(true);
    setProblem("");
    try {
      const body = demo
        ? { email: `${demo}@fernhill.example`, password: "marginalia-demo" }
        : { email, password };
      await api("/auth/login", "POST", body);
      await mutate(() => true, undefined, { revalidate: false }); // drop the last user's data
      router.push("/");
    } catch (error) {
      setProblem((error as ApiError).message);
      setBusy(false);
    }
  }

  return (
    <main className="mx-auto grid min-h-dvh max-w-[76rem] content-center gap-x-20 gap-y-14 px-5 py-10 sm:px-8 lg:grid-cols-[1.7fr_1fr]">
      <section>
        <p className="font-text text-3xl font-medium tracking-tight">
          <span className="marked">Marginalia</span>
        </p>
        <h1 className="mt-10 max-w-2xl text-[2.6rem] leading-[1.06] sm:text-6xl">
          Ask what the policy says, then have the form filled in.
        </h1>
        <p className="mt-6 max-w-xl text-xl text-soft">
          Marginalia answers from your company’s own documents and shows the sentence each answer
          rests on. It searches only what you are allowed to read, and it sends nothing without you.
        </p>
        <Sample />
      </section>
      <section className="lg:pt-16">
        <h2 className="text-3xl">Sign in</h2>
        <form onSubmit={signIn} className="mt-5 space-y-4">
          <Field name="Email">
            <input
              className={field}
              type="email"
              autoComplete="username"
              required
              value={email}
              onChange={(event) => setEmail(event.target.value)}
            />
          </Field>
          <Field name="Password">
            <input
              className={field}
              type="password"
              autoComplete="current-password"
              required
              value={password}
              onChange={(event) => setPassword(event.target.value)}
            />
          </Field>
          <Problem>{problem}</Problem>
          <Button tone="primary" type="submit" disabled={busy} className="w-full">
            Sign in
          </Button>
        </form>
        {health?.demo && (
          <>
            <h3 className="mt-9">Or look around as somebody at Fernhill Instruments</h3>
            <ul className="mt-2 divide-y divide-rule border-y border-rule">
              {DEMO.map(([name, user, role]) => (
                <li key={user}>
                  <button
                    type="button"
                    disabled={busy}
                    onClick={() => signIn(undefined, user)}
                    className="flex min-h-11 w-full items-center gap-3 px-1 py-1.5 text-left hover:bg-tint"
                  >
                    <span className="w-16 shrink-0 font-semibold">{name}</span>
                    <span className="text-soft">{role}</span>
                  </button>
                </li>
              ))}
            </ul>
          </>
        )}
      </section>
    </main>
  );
}
