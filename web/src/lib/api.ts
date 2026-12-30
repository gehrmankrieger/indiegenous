import "server-only";

// The Python API is called only from the server: the site key never reaches a browser.
// A trailing slash would make every path start with "//", which the API doesn't match.
const API_URL = (process.env.API_URL ?? "http://127.0.0.1:8000").trim().replace(/\/+$/, "");

export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
  ) {
    super(message);
  }
}

function detail(body: unknown, status: number): string {
  const d = (body as { detail?: unknown })?.detail;
  if (typeof d === "string") return d;
  if (Array.isArray(d)) {
    // FastAPI validation errors: [{loc, msg}, ...]
    return d
      .map((e: { msg?: string }) => (e.msg ?? "").replace(/^Value error, /, ""))
      .join("; ");
  }
  return `request failed (${status})`;
}

export async function api<T>(
  path: string,
  options: { method?: string; body?: unknown; userId?: number | null } = {},
): Promise<T> {
  const headers: Record<string, string> = {
    "X-Site-Key": process.env.SITE_API_KEY ?? "",
    "Content-Type": "application/json",
  };
  if (options.userId) headers["X-User-Id"] = String(options.userId);
  const res = await fetch(`${API_URL}${path}`, {
    method: options.method ?? "GET",
    headers,
    body: options.body === undefined ? undefined : JSON.stringify(options.body),
  });
  const body = await res.json().catch(() => null);
  if (!res.ok) throw new ApiError(res.status, detail(body, res.status));
  return body as T;
}

// Shapes returned by the API.

export type User = {
  id: number;
  name: string;
  avatar_url: string | null;
  industry: string | null;
  editor_on: boolean;
  created_at: string;
};

export type Me = User & {
  editor_runs_today: number;
  editor_runs_per_day: number;
  may_publish: boolean;
};

/** Where a game's pictures are, for those not at Steam's usual addresses. */
export type GameArt = { header?: string; capsule?: string; hero?: string };

export type PieceSummary = {
  id: number;
  appid: number;
  art?: GameArt | null;
  game: string;
  kind: "review" | "patch" | "news" | "opinion";
  title: string;
  excerpt: string;
  verdict: "buy" | "wait" | "skip" | null;
  rumor: boolean;
  ai_drafted: boolean;
  got_free: boolean;
  sponsored: boolean;
  affiliate: boolean;
  check_status: "pending" | "done" | "failed";
  published_at: string;
  edited_at: string | null;
  author_id: number;
  author: string;
  author_avatar: string | null;
  author_industry: string | null;
  score: number;
  notes: number;
};

export type Note = {
  id: number;
  claim: string;
  start: number;
  text: string;
  url: string | null;
  reply: string | null;
  reply_url: string | null;
  replied_at: string | null;
};

export type Piece = PieceSummary & {
  body: string;
  platform: string | null;
  version_played: string | null;
  patch_url: string | null;
  source_urls: string[];
  my_vote: number | null;
  notes_list: Note[];
  unchecked: number; // claims the fact check couldn't get to
};

export type GameSummary = {
  appid: number;
  name: string;
  pieces: number;
  review_score: string | null;
  /** "2026-07-09"; null if it isn't out yet */
  released?: string | null;
  /** the release date of a game that isn't out yet */
  coming?: string | null;
  /** on the front page as a new release or an upcoming one */
  section?: "new" | "upcoming" | null;
  /** its best-voted pieces, for games in a section */
  previews?: PieceSummary[];
  art?: GameArt | null;
};

export type DigestQuote = {
  text: string;
  review_id: string;
  url: string;
  recommended: boolean;
  hours: number;
};
export type DigestPoint = { point: string; quotes: DigestQuote[] };
export type Digest = {
  loves: DigestPoint[];
  hates: DigestPoint[];
  who_for: string;
  who_not_for: string;
  sample: { recommend: number; not_recommend: number };
};

export type Month = {
  month: string;
  up: number;
  down: number;
  patches: { title: string; url: string }[];
};

export type Game = {
  appid: number;
  art?: GameArt | null;
  name: string;
  store: Record<string, string>;
  store_url: string;
  store_as_of: string | null;
  requirements: string | null;
  review_score: Record<string, string>;
  patches: { title: string; url: string; published: string | null; version: string | null }[];
  digest: { body: Digest; model: string; created_at: string } | null;
  months: Month[];
  pieces: PieceSummary[];
};

export type SitePage = { slug: string; title: string; markdown: string; updated_at: string };

export type EditorEdit = {
  id: string;
  original: string;
  replacement: string;
  kind: "typo" | "clarity" | "structure" | "length";
  why: string;
  start: number;
};

export type EditorPause = {
  session: string;
  edits: EditorEdit[];
  headlines: string[];
  tags: string[];
  flags: { claim?: string; note?: string | null; url?: string | null; error?: string }[];
  disclosures: { topic: string; question: string; found: string }[];
  error: string | null;
};
