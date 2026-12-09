import createClient from "openapi-fetch";
import type { components, paths } from "./api-types";

// Every type below is generated from the backend's Pydantic models
// (webapp/backend/schemas.py -> OpenAPI -> src/api-types.ts; `npm run gen:api`).
// A backend change that breaks the UI fails `tsc`, not the user.
type Schemas = components["schemas"];
export type RoleSummary = Schemas["RoleSummary"];
export type RoleDetail = Schemas["RoleDetail"];
export type Salary = Schemas["Salary"];
export type CompanyView = Schemas["CompanyView"];
export type RunChange = Schemas["RunChange"];
export type ChangeKind = RunChange["change"];
export type SearchProfile = Schemas["SearchProfile"];
export type ProfileView = Schemas["ProfileView"];
export type ProfileUpdate = Schemas["ProfileUpdate"];
export type JobUpdate = Schemas["JobUpdate"];
export type JobsQuery = NonNullable<paths["/api/jobs"]["get"]["parameters"]["query"]>;

const client = createClient<paths>();

// openapi-fetch's result: `data` on 2xx, `error` (parsed body) otherwise.
interface Result<T> { data?: T; error?: unknown; response: Response }

// FastAPI errors carry `detail`: a message string (HTTPException) or a list of
// field errors (request validation). Surface the string; fall back to the status.
function errorMessage(error: unknown, response: Response): string {
  if (typeof error === "object" && error !== null && "detail" in error) {
    const { detail } = error;
    if (typeof detail === "string") return detail;
  }
  return `HTTP ${response.status}`;
}

/** Resolve to the response body, or throw (react-query treats a throw as an error). */
async function call<T>(request: Promise<Result<T>>): Promise<T> {
  const { data, error, response } = await request;
  if (data === undefined) throw new Error(errorMessage(error, response));
  return data;
}

export const api = {
  stats: () => call(client.GET("/api/stats")),
  jobs: (query: JobsQuery) => call(client.GET("/api/jobs", { params: { query } })),
  job: (job_id: string) =>
    call(client.GET("/api/jobs/{job_id}", { params: { path: { job_id } } })),
  updateJob: (job_id: string, body: JobUpdate) =>
    call(client.PATCH("/api/jobs/{job_id}", { params: { path: { job_id } }, body })),
  profile: () => call(client.GET("/api/profile")),
  saveProfile: (body: ProfileUpdate) => call(client.PUT("/api/profile", { body })),
  companies: () => call(client.GET("/api/companies")),
  company: (slug: string) =>
    call(client.GET("/api/companies/{slug}", { params: { path: { slug } } })),
  follow: (query: string) => call(client.POST("/api/companies", { body: { query } })),
  setActive: (slug: string, active: boolean) =>
    call(client.PATCH("/api/companies/{slug}", { params: { path: { slug } }, body: { active } })),
  seekStatus: () => call(client.GET("/api/seek")),
  startSeek: () => call(client.POST("/api/seek")),
  runs: (q?: string) => call(client.GET("/api/runs", { params: { query: q ? { q } : {} } })),
  run: (ts: string) => call(client.GET("/api/runs/{ts}", { params: { path: { ts } } })),
};

export const RANK_LABEL: Record<number, string> = {
  9: "CPO", 8: "VP", 7: "Director", 6: "Head", 5: "Principal", 4: "Group", 3: "Senior", 2: "Mid",
};

// Run-dir names: "2026-06-30T120000Z"
const RUN_TS = /^(\d{4}-\d{2}-\d{2})T(\d{2})(\d{2})(\d{2})Z$/;

// "2026-06-30T120000Z" -> "2026-06-30 12:00 UTC" (unparseable -> unchanged)
export function fmtRunTs(ts: string): string {
  return ts.replace(RUN_TS, "$1 $2:$3 UTC");
}

// "2026-06-30T120000Z" (run-dir name) -> Date, or null if unparseable
function parseRunTs(ts: string): Date | null {
  return RUN_TS.test(ts) ? new Date(ts.replace(RUN_TS, "$1T$2:$3:$4Z")) : null;
}

// Friendly age for a run timestamp: "just now", "35 minutes ago", "23 hours ago",
// "yesterday", "5 days ago"; older than a week falls back to the date ("12 Jul",
// plus the year when it isn't the current one). Pair with fmtRunTs in a title
// tooltip so the exact time stays one hover away.
export function fmtRunAge(ts: string): string {
  const d = parseRunTs(ts);
  if (!d) return ts;
  const mins = Math.floor((Date.now() - d.getTime()) / 60000);
  if (mins < 1) return "just now";
  if (mins < 60) return mins === 1 ? "1 minute ago" : `${mins} minutes ago`;
  const hours = Math.round(mins / 60);
  if (hours < 24) return hours === 1 ? "1 hour ago" : `${hours} hours ago`;
  const days = Math.round(hours / 24);
  if (days === 1) return "yesterday";
  if (days < 7) return `${days} days ago`;
  const opts: Intl.DateTimeFormatOptions = { day: "numeric", month: "short" };
  if (d.getFullYear() !== new Date().getFullYear()) opts.year = "numeric";
  return d.toLocaleDateString(undefined, opts);
}

export function fmtSalary(s: Salary | undefined): string {
  if (s?.min == null) return "";
  const cur = s.currency ?? "";
  const n = (x: number) => x.toLocaleString();
  const range = s.min === s.max || s.max == null ? n(s.min) : `${n(s.min)}–${n(s.max)}`;
  return `${cur} ${range}`.trim();
}
