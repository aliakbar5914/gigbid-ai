// Typed API client. Types come from schema.d.ts, which is GENERATED from FastAPI's OpenAPI
// schema (do not hand-edit it): `npm run gen:api` after changing the backend.
import type { components } from "./schema";

type S = components["schemas"];
export type User = S["UserOut"];
export type JobCard = S["JobCard"];
export type RunRow = S["RunRow"];
export type RunDetail = S["RunDetail"];
export type RunOut = S["RunOut"];
export type Health = S["Health"];
export type SettingsIn = S["SettingsIn"];
export type ApprovalIn = S["ApprovalIn"];
export type HistoryItem = S["HistoryItem"];

export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message);
  }
}

async function call<T>(method: string, path: string, body?: unknown): Promise<T> {
  const r = await fetch(path, {
    method,
    credentials: "same-origin",
    headers: body instanceof FormData || body === undefined ? {} : { "Content-Type": "application/json" },
    body: body instanceof FormData ? body : body === undefined ? undefined : JSON.stringify(body),
  });
  if (!r.ok) {
    let msg = r.statusText;
    try {
      const j = await r.json();
      msg = typeof j.detail === "string" ? j.detail : JSON.stringify(j.detail ?? j);
    } catch {
      /* not JSON */
    }
    throw new ApiError(r.status, msg);
  }
  return r.json() as Promise<T>;
}

export interface Pending {
  kind: "proposal_approval" | "message_approval";
  thread_id: string;
  draft?: { cover_letter: string; claims: { text: string; evidence_ids: string[] }[]; screening_answers: string[] };
  evidence?: Record<string, { title: string; snippet: string }>;
  verification?: { checks: { claim: string; verdict: string; evidence_ids: string[] }[] } | null;
  risk?: { score: number; flags: string[]; explanation: string; injection_detected: boolean };
  client_brief?: { summary: string; red_flags: string[]; talking_points: string[] } | null;
  price?: { type: string; amount: number; connects_cost: number; rationale: string };
  critiques?: { approve: boolean; issues: string[]; send_back: boolean }[];
  compliance?: { allowed: boolean; violations: string[] } | null;
  dry_run_preview?: { connects_cost: number; balance_before: number; balance_after: number; payload: Record<string, unknown> };
  route_reason?: string;
  // message approvals
  intent?: string;
  reply?: string;
  slots?: { start: string; end: string }[];
  last_client_message?: string;
}

export interface Analytics {
  jobs_analysed: number;
  decisions: Record<string, number>;
  categories: { category: string; sent: number; reply_rate: number; hire_rate: number }[];
  connects: { spent: number; proposals: number; replies: number; hires: number };
  latency_s: { p50: number | null; p95: number | null; n: number };
  cost_usd_per_proposal: { mean: number | null; n: number };
  tokens_per_job: number | null;
  top_rejection_reasons: [string, number][];
}

export interface Thread {
  thread_id: string;
  job_id?: string;
  messages: { from: string; text: string; ts: string }[];
  gigbid_thread: string | null;
  status: string | null;
}

export const api = {
  health: () => call<Health>("GET", "/api/health"),
  personas: () => call<{ id: string; name: string; title: string }[]>("GET", "/api/personas"),
  signup: (b: S["SignupIn"]) => call<User>("POST", "/api/auth/signup", b),
  login: (b: S["LoginIn"]) => call<User>("POST", "/api/auth/login", b),
  logout: () => call<{ ok: boolean }>("POST", "/api/auth/logout"),
  me: () => call<User>("GET", "/api/me"),
  saveSettings: (b: SettingsIn) => call<User>("PUT", "/api/settings", b),
  inbox: (q = "") => call<JobCard[]>("GET", `/api/jobs?q=${encodeURIComponent(q)}`),
  runJob: (jobId: string) => call<{ thread_id: string; events: string }>("POST", `/api/jobs/${jobId}/run`),
  runs: (kind?: string) => call<RunRow[]>("GET", `/api/runs${kind ? `?kind=${kind}` : ""}`),
  run: (tid: string) => call<RunDetail>("GET", `/api/runs/${encodeURIComponent(tid)}`),
  summary: (tid: string) => call<RunOut>("GET", `/api/runs/${encodeURIComponent(tid)}/summary`),
  history: (tid: string) => call<HistoryItem[]>("GET", `/api/runs/${encodeURIComponent(tid)}/history`),
  replay: (tid: string, cp: string) => call<{ thread_id: string }>("POST", `/api/runs/${encodeURIComponent(tid)}/replay/${cp}`),
  eventsUrl: (tid: string) => `/api/runs/${encodeURIComponent(tid)}/events`,
  pending: (tid: string) => call<Pending>("GET", `/api/approvals/${encodeURIComponent(tid)}`),
  decide: (tid: string, b: ApprovalIn) =>
    call<{ status: string; awaiting_approval: boolean; submission: Record<string, unknown> | null; compliance: unknown }>(
      "POST", `/api/approvals/${encodeURIComponent(tid)}`, b),
  regenerate: (tid: string, paragraph: number, instruction?: string) =>
    call<{ text: string; paragraphs: string[]; precheck: string[] }>(
      "POST", `/api/proposals/${encodeURIComponent(tid)}/regenerate`, { paragraph, instruction }),
  pipeline: () => call<{ lanes: string[]; board: Record<string, RunRow[]> }>("GET", "/api/pipeline"),
  syncPipeline: () => call<{ moved: number }>("POST", "/api/pipeline/sync"),
  threads: () => call<Thread[]>("GET", "/api/messages"),
  draftReply: (threadId: string) => call<{ thread_id: string }>("POST", `/api/messages/${threadId}/draft`),
  analytics: () => call<Analytics>("GET", "/api/analytics"),
  memory: () => call<{ style: { key: string; rule: string; support: number }[]; outcome: { key: string; n: number; reply_rate: number; hire_rate: number }[] }>("GET", "/api/memory"),
  forget: (ns: string, key: string) => call<{ deleted: string }>("DELETE", `/api/memory/${ns}/${key}`),
  portfolio: () => call<{ id: string; type: string; title: string; skills: string[] }[]>("GET", "/api/portfolio"),
  addCaseStudy: (b: S["CaseStudyIn"]) => call<{ id: string; embedded_new_chunks: number }>("POST", "/api/portfolio/case-studies", b),
  uploadCv: (f: File) => {
    const fd = new FormData();
    fd.append("file", f);
    return call<{ id: string }>("POST", "/api/portfolio/cv", fd);
  },
  upworkStatus: () => call<{ state: string; connected: boolean }>("GET", "/api/upwork/status"),
  upworkConnect: () => call<{ authorize_url: string }>("POST", "/api/upwork/connect"),
};
