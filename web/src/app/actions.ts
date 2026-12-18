"use server";

import { refresh } from "next/cache";
import { redirect } from "next/navigation";

import { api, ApiError, type EditorPause } from "@/lib/api";
import { currentUserId } from "@/lib/auth";

async function signedIn(): Promise<number> {
  const uid = await currentUserId();
  if (!uid) throw new Error("Sign in first.");
  return uid;
}

function message(err: unknown): string {
  if (err instanceof ApiError || err instanceof Error) return err.message;
  return "Something went wrong.";
}

export type FormState = { error: string | null };

export async function publishPiece(_prev: FormState, form: FormData): Promise<FormState> {
  const yesNo = (name: string) => {
    const v = form.get(name);
    if (v !== "yes" && v !== "no") throw new Error("Answer all three disclosure questions.");
    return v === "yes";
  };
  const text = (name: string) => {
    const v = String(form.get(name) ?? "").trim();
    return v === "" ? null : v;
  };
  let id: number;
  try {
    const uid = await signedIn();
    const kind = String(form.get("kind"));
    const piece = await api<{ id: number }>("/pieces", {
      method: "POST",
      userId: uid,
      body: {
        appid: Number(form.get("appid")),
        kind,
        title: text("title") ?? "",
        body: String(form.get("body") ?? ""),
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
      },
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

export async function votePiece(pieceId: number, value: -1 | 0 | 1): Promise<number> {
  const uid = await signedIn();
  if (!Number.isSafeInteger(pieceId) || pieceId < 1) throw new Error("No such piece.");
  const out = await api<{ score: number }>(`/pieces/${pieceId}/vote`, {
    method: "POST",
    userId: uid,
    body: { value },
  });
  refresh();
  return out.score;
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
