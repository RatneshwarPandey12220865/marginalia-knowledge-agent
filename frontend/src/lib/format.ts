import type { Document, Passage, RequestStatus } from "./types";

export function ago(iso: string, now = Date.now()): string {
  const minutes = Math.max(0, Math.round((now - new Date(iso).getTime()) / 60_000));
  if (minutes < 1) return "Just now";
  if (minutes < 60) return `${minutes} min ago`;
  const hours = Math.round(minutes / 60);
  if (hours < 24) return `${hours} h ago`;
  return day(iso);
}

export const day = (iso: string) =>
  new Date(iso).toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" });

export const shortDay = (iso: string) =>
  new Date(iso).toLocaleDateString("en-GB", { day: "numeric", month: "short" });

/** "INR 27,510", and with decimals only when there are any. */
export function money(amount: number): string {
  const digits = Number.isInteger(amount) ? 0 : 2;
  return `INR ${amount.toLocaleString("en-IN", { minimumFractionDigits: digits, maximumFractionDigits: digits })}`;
}

export const count = (n: number, one: string, many = `${one}s`) => `${n} ${n === 1 ? one : many}`;

export const percent = (share: number) => `${Math.round(share * 100)}%`;

export const KIND: Record<Document["kind"], string> = { pdf: "PDF", docx: "Word", md: "Markdown" };

export const STATUS: Record<RequestStatus, string> = {
  draft: "Draft",
  waiting: "Waiting for approval",
  approved: "Approved",
  declined: "Declined",
  open: "With the team",
  withdrawn: "Withdrawn",
};

/** "Hotels, page 1" */
export function place(passage: Passage): string {
  return [passage.headings.join(", ") || "Introduction", passage.page && `page ${passage.page}`]
    .filter(Boolean)
    .join(", ");
}

export const link = (document: string, passage: string, start: number, end: number) =>
  `/documents/${document}?passage=${passage}&start=${start}&end=${end}`;

export const CATEGORY: Record<string, string> = {
  it: "For the IT service desk",
  facilities: "For building and office",
  hr: "For the HR team",
  access: "Access to systems or data",
};
