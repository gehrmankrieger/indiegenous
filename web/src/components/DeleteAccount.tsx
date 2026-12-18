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
    <section className="mt-10 border-t border-black/10 pt-6 dark:border-white/15">
      <h2 className="mb-2 text-lg font-semibold">Delete my account</h2>
      <p className="mb-3 text-sm opacity-80">
        This removes your account, your pieces with their fact notes and votes, your votes on
        other pieces, and any drafts waiting in the AI editor. It can&apos;t be undone. You can
        sign in again later, as a new writer.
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
        <label className="mb-2 block text-sm">
          Type <strong>{CONFIRM}</strong> to confirm
          <input
            value={typed}
            onChange={(event) => setTyped(event.target.value)}
            className="ml-2 rounded border border-black/20 px-2 py-1 dark:border-white/25"
            autoComplete="off"
          />
        </label>
        <button
          type="submit"
          disabled={busy || typed.trim().toLowerCase() !== CONFIRM}
          className="rounded border border-red-600 px-3 py-1 text-red-600 disabled:opacity-40"
        >
          {busy ? "Deleting…" : "Delete my account"}
        </button>
        {error && <p className="mt-2 text-sm text-red-600">{error}</p>}
      </form>
    </section>
  );
}
