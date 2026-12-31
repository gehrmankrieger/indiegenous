"use client";

import { signOut } from "next-auth/react";
import { useState, useTransition } from "react";

import { deleteAccount } from "@/app/actions";

const CONFIRM = "delete";

/** Delete my account: typed confirmation, then the account goes and the browser signs out. */
export function DeleteAccount() {
  const [typed, setTyped] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, start] = useTransition();
  return (
    <section className="rounded-[0.875rem] border border-skip/30 bg-skip/5 p-6">
      <h2 className="kicker mb-2 text-skip">Delete my account</h2>
      <p className="mb-4 text-sm leading-relaxed text-muted">
        This removes your account, your pieces with their fact notes and votes, your votes on
        other pieces, and any drafts waiting in the AI editor. It can&apos;t be undone. You can
        sign in again later, as a new writer. For a day, a scrambled form of your Steam ID is
        kept so that daily limits still count if you do.
      </p>
      <form
        onSubmit={(event) => {
          event.preventDefault();
          if (typed.trim().toLowerCase() !== CONFIRM) return;
          start(async () => {
            const out = await deleteAccount();
            if (out.error) setError(out.error);
            else await signOut({ callbackUrl: "/" });
          });
        }}
      >
        <label className="mb-3 block max-w-xs text-sm">
          Type <strong>{CONFIRM}</strong> to confirm
          <input
            value={typed}
            onChange={(event) => setTyped(event.target.value)}
            className="field"
            autoComplete="off"
          />
        </label>
        <button
          type="submit"
          disabled={busy || typed.trim().toLowerCase() !== CONFIRM}
          className="btn btn-danger"
        >
          {busy ? "Deleting…" : "Delete my account"}
        </button>
        {error && <p className="mt-2 text-sm text-skip">{error}</p>}
      </form>
    </section>
  );
}
