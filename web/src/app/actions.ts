"use server";

import { refresh } from "next/cache";
import { redirect } from "next/navigation";

import { api, ApiError, type EditorPause, type PieceSummary } from "@/lib/api";
import { currentUserId } from "@/lib/auth";
import { PIECES_PER_PAGE } from "@/lib/site";

async function signedIn(): Promise<number> {
  const uid = await currentUserId();
  if (!uid) throw new Error("You are signed out. Reload the page and sign in again.");
  return uid;
}

function message(err: unknown): string {
  if (err instanceof ApiError || err instanceof Error) return err.message;
  return "Something went wrong.";
}

export type FormState = { error: string | null };

/** The write form as the API takes it. */
function pieceBody(form: FormData) {
  const yesNo = (name: string) => {
    const v = form.get(name);
    if (v !== "yes" && v !== "no") throw new Error("Answer all three disclosure questions.");
    return v === "yes";
  };
  const text = (name: string) => {
    const v = String(form.get(name) ?? "").trim();
    return v === "" ? null : v;
  };
  const kind = String(form.get("kind"));
  return {
    appid: Number(form.get("appid")),
    kind,
    title: text("title") ?? "",
    // Forms send line breaks as CRLF; stored as LF, an unchanged text compares equal.
    body: String(form.get("body") ?? "").replace(/\r\n/g, "\n"),
    verdict: kind === "review" ? text("verdict") : null,
    platform: kind === "review" ? text("platform") : null,
    version_played: kind === "review" ? text("version_played") : null,
    patch_url: kind === "patch" ? text("patch_url") : null,
    source_urls:
      kind === "news"
        ? String(form.get("source_urls") ?? "")
            .split(/\s+/)
            .filter(Boolean)
        : [],
    rumor: kind === "news" && form.get("rumor") === "on",
    ai_drafted: form.get("ai_drafted") === "on",
    got_free: yesNo("got_free"),
    sponsored: yesNo("sponsored"),
    affiliate: yesNo("affiliate"),
  };
}

export async function publishPiece(_prev: FormState, form: FormData): Promise<FormState> {
  let id: number;
  try {
    const uid = await signedIn();
    const piece = await api<{ id: number }>("/pieces", {
      method: "POST",
      userId: uid,
      body: pieceBody(form),
    });
    id = piece.id;
  } catch (err) {
    return { error: message(err) };
  }
  redirect(`/pieces/${id}`);
}

// Server actions can be called with any arguments, so values that go into an API path are
// checked here first.
const EDITOR_SESSION = /^\d+-[0-9a-f]{32}$/;

function checkId(id: number, what: string): void {
  if (!Number.isSafeInteger(id) || id < 1) throw new Error(`No such ${what}.`);
}

/** Which list of pieces: the feed, one game's or one writer's. */
export type FeedQuery = { sort: "new" | "top"; appid?: number; author?: number };

/** The next pieces of a list. Public, like the pages that show it. */
export async function morePieces(
  query: FeedQuery,
  offset: number,
): Promise<{ ok: true; pieces: PieceSummary[]; more: boolean } | { ok: false; error: string }> {
  try {
    if (!Number.isSafeInteger(offset) || offset < 0) throw new Error("No such page.");
    const params = new URLSearchParams({
      sort: query.sort === "top" ? "top" : "new",
      limit: String(PIECES_PER_PAGE + 1), // one over: is there more?
      offset: String(offset),
    });
    if (query.appid !== undefined) params.set("appid", String(Number(query.appid)));
    if (query.author !== undefined) params.set("author_id", String(Number(query.author)));
    const found = await api<PieceSummary[]>(`/feed?${params}`);
    return {
      ok: true,
      pieces: found.slice(0, PIECES_PER_PAGE),
      more: found.length > PIECES_PER_PAGE,
    };
  } catch (err) {
    return { ok: false, error: message(err) };
  }
}

export async function editPiece(
  pieceId: number,
  _prev: FormState,
  form: FormData,
): Promise<FormState> {
  try {
    const uid = await signedIn();
    checkId(pieceId, "piece");
    await api(`/pieces/${pieceId}`, { method: "PUT", userId: uid, body: pieceBody(form) });
  } catch (err) {
    return { error: message(err) };
  }
  redirect(`/pieces/${pieceId}`);
}

export async function deletePiece(pieceId: number): Promise<FormState> {
  let uid: number;
  try {
    uid = await signedIn();
    checkId(pieceId, "piece");
    await api(`/pieces/${pieceId}`, { method: "DELETE", userId: uid });
  } catch (err) {
    return { error: message(err) };
  }
  redirect(`/writers/${uid}`);
}

/** Save the writer's reply under a fact note. */
export async function replyToNote(
  noteId: number,
  _prev: FormState,
  form: FormData,
): Promise<FormState> {
  try {
    const uid = await signedIn();
    checkId(noteId, "note");
    await api(`/notes/${noteId}/reply`, {
      method: "PUT",
      userId: uid,
      body: {
        text: String(form.get("text") ?? ""),
        url: String(form.get("url") ?? "").trim() || null,
      },
    });
  } catch (err) {
    return { error: message(err) };
  }
  refresh();
  return { error: null };
}

export async function deleteReply(noteId: number): Promise<FormState> {
  try {
    const uid = await signedIn();
    checkId(noteId, "note");
    await api(`/notes/${noteId}/reply`, { method: "DELETE", userId: uid });
  } catch (err) {
    return { error: message(err) };
  }
  refresh();
  return { error: null };
}

export async function votePiece(
  pieceId: number,
  value: -1 | 0 | 1,
): Promise<{ ok: true; score: number } | { ok: false; error: string }> {
  try {
    const uid = await signedIn();
    checkId(pieceId, "piece");
    const out = await api<{ score: number }>(`/pieces/${pieceId}/vote`, {
      method: "POST",
      userId: uid,
      body: { value },
    });
    refresh();
    return { ok: true, score: out.score };
  } catch (err) {
    return { ok: false, error: message(err) };
  }
}

export async function startEditor(
  appid: number,
  body: string,
): Promise<{ ok: true; pause: EditorPause } | { ok: false; error: string }> {
  try {
    const uid = await signedIn();
    const pause = await api<EditorPause>("/editor", {
      method: "POST",
      userId: uid,
      body: { appid, body },
    });
    return { ok: true, pause };
  } catch (err) {
    return { ok: false, error: message(err) };
  }
}

export async function finishEditor(
  session: string,
  accepted: string[],
): Promise<{ ok: true; revised: string; applied: string[] } | { ok: false; error: string }> {
  try {
    const uid = await signedIn();
    if (!EDITOR_SESSION.test(session)) throw new Error("No such editor session.");
    const out = await api<{ revised: string; applied: string[] }>(`/editor/${session}/finish`, {
      method: "POST",
      userId: uid,
      body: { accepted },
    });
    return { ok: true, ...out };
  } catch (err) {
    return { ok: false, error: message(err) };
  }
}

/** Delete the signed-in writer's account and everything they made. The browser signs out
 *  afterwards (DeleteAccount). */
export async function deleteAccount(): Promise<FormState> {
  try {
    const uid = await signedIn();
    await api("/me", { method: "DELETE", userId: uid });
  } catch (err) {
    return { error: message(err) };
  }
  return { error: null };
}

export async function saveSettings(_prev: FormState, form: FormData): Promise<FormState> {
  try {
    const uid = await signedIn();
    const industry = String(form.get("industry") ?? "").trim();
    await api("/me", {
      method: "PATCH",
      userId: uid,
      body: {
        editor_on: form.get("editor_on") === "on",
        industry: industry || null,
        clear_industry: industry === "",
      },
    });
  } catch (err) {
    return { error: message(err) };
  }
  refresh();
  return { error: null };
}
