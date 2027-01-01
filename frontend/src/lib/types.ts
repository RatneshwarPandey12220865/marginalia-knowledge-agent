export interface Me {
  id: string;
  name: string;
  email: string;
  title: string;
  groups: string[];
  librarian: boolean;
}

/** A place in a passage: the units from `start` up to, not including, `end`. */
export interface Citation {
  passage: string;
  start: number;
  end: number;
}

export interface Piece {
  text: string;
  citations: Citation[];
}

export type Block =
  | { kind: "paragraph" | "item"; units: string[] }
  | { kind: "table"; units: string[]; head: string[]; rows: string[][] };

export interface Passage {
  id: string;
  headings: string[];
  page: number | null;
  blocks: Block[];
}

export interface Document {
  id: string;
  series: string;
  version: number;
  title: string;
  filename: string;
  kind: "pdf" | "docx" | "md";
  current: boolean;
  groups: string[];
  uploaded_by: string;
  created_at: string;
}

export interface DocumentDetail extends Document {
  passages: Passage[];
  versions: Document[];
}

export interface Source extends Passage {
  document: Document;
}

export type Sources = Record<string, Source>;

export interface Question {
  id: string;
  text: string;
  status: "running" | "done" | "failed";
  created_at: string;
}

export interface Step {
  tool: string;
  label: string;
  detail: string;
  failed: boolean;
}

export interface QuestionDetail extends Question {
  steps: Step[];
  answer: Piece[];
  error: string | null;
  model: string | null;
  withheld: boolean;
  sources: Sources;
  requests: Request[];
  report: Report | null;
}

export type RequestStatus = "draft" | "waiting" | "approved" | "declined" | "open" | "withdrawn";

export interface Request {
  number: number;
  kind: "reimbursement" | "ticket";
  title: string;
  status: RequestStatus;
  amount: number | null;
  person: string;
  mine: boolean;
  may_decide: boolean;
  created_at: string;
  submitted_at: string | null;
}

export interface Line {
  expense: number;
  date: string;
  description: string;
  receipt: boolean;
  paid: number;
  refunded: number;
  reason: string;
  source: { passage: string; unit: number } | null;
}

export interface TripDetails {
  city: string;
  purpose: string;
  from: string;
  to: string;
  lines: Line[];
  paid: number;
  refunded: number;
  deadline: string;
  late_days: number;
  policy_changed: boolean;
}

export interface Approval {
  who: string;
  reason: string;
  decision: "approved" | "declined" | null;
  decided_by: string | null;
  decided_at: string | null;
  note: string | null;
}

export interface RequestDetail extends Request {
  details: TripDetails | { category: string; text: string };
  approvals: Approval[];
  sources: Sources;
  question_id: string | null;
}

export interface Report {
  id: string;
  title: string;
  created_at: string;
}

export interface ReportDetail extends Report {
  sections: { heading: string; content: Piece[] }[];
  withheld: boolean;
  sources: Sources;
}

type Method = "words" | "meaning" | "merged" | "reranked";

export interface Quality {
  retrieval: {
    questions: number;
    methods: { key: Method; name: string; top_1: number; top_5: number; mrr: number }[];
    styles: ({ name: string; questions: number } & Record<Method, number>)[];
    answered: number;
    unanswerable: number;
    silent: number;
  } | null;
  access: {
    asked: number;
    people: { name: string; title: string; may_find: number }[];
    leaks: number;
    allowed: number;
    answered: number;
  } | null;
}
