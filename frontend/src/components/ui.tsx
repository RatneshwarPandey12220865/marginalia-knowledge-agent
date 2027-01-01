"use client";

import { CircleAlert } from "lucide-react";
import type { ButtonHTMLAttributes, ReactNode } from "react";
import { STATUS } from "@/lib/format";
import type { RequestStatus } from "@/lib/types";

const BUTTON = {
  primary: "bg-ink text-white hover:bg-plum",
  plain: "border border-ink/35 hover:border-ink",
};

export function Button({
  tone = "plain",
  className = "",
  ...props
}: ButtonHTMLAttributes<HTMLButtonElement> & { tone?: keyof typeof BUTTON }) {
  return (
    <button
      type="button"
      className={`inline-flex min-h-11 items-center justify-center gap-2 rounded-md px-5 font-semibold disabled:opacity-50 ${BUTTON[tone]} ${className}`}
      {...props}
    />
  );
}

export const field =
  "w-full rounded-md border border-ink/35 bg-white px-3 py-2.5 placeholder:text-soft focus:border-ink";

export function Field({ name, children }: { name: string; children: ReactNode }) {
  return (
    <label className="block">
      <span className="mb-1 block font-semibold">{name}</span>
      {children}
    </label>
  );
}

export function Problem({ children }: { children?: ReactNode }) {
  if (!children) return null;
  return (
    <p role="alert" className="flex gap-2 rounded-md bg-bad-wash px-3 py-2.5 text-bad">
      <CircleAlert size={19} className="mt-0.5 shrink-0" aria-hidden />
      <span>{children}</span>
    </p>
  );
}

export function Loading() {
  return (
    <p role="status" className="py-16 text-soft">
      Loading
    </p>
  );
}

const TONE: Record<RequestStatus, string> = {
  draft: "bg-tint text-ink",
  waiting: "bg-wait-wash text-wait",
  approved: "bg-good-wash text-good",
  open: "bg-good-wash text-good",
  declined: "bg-bad-wash text-bad",
  withdrawn: "bg-tint text-soft",
};

export function Status({ value }: { value: RequestStatus }) {
  return (
    <span
      className={`inline-block rounded px-2 py-0.5 text-sm font-semibold whitespace-nowrap ${TONE[value]}`}
    >
      {STATUS[value]}
    </span>
  );
}

export const textLink = "text-plum underline underline-offset-3 hover:text-ink";

export function Title({ children, aside }: { children: ReactNode; aside?: ReactNode }) {
  return (
    <div className="flex flex-wrap items-end justify-between gap-x-8 gap-y-4">
      <h1 className="text-4xl sm:text-5xl">{children}</h1>
      {aside}
    </div>
  );
}
