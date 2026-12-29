"use client";

import { useState, useTransition } from "react";

import { deletePiece } from "@/app/actions";

/** Delete a piece, in two clicks. */
export function DeletePiece({ pieceId }: { pieceId: number }) {
  const [asked, setAsked] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [busy, start] = useTransition();
  return (
    <section className="mt-12 rounded-[0.875rem] border border-skip/30 bg-skip/5 p-6">
      <h2 className="kicker mb-2 text-skip">Delete this piece</h2>
      <p className="mb-4 text-sm leading-relaxed text-muted">
        This removes the piece with its fact notes, your replies and its votes. It can&apos;t be
        undone.
      </p>
      {asked ? (
        <div className="flex gap-2">
          <button
            type="button"
            disabled={busy}
            onClick={() =>
              start(async () => {
                const out = await deletePiece(pieceId); // on success, moves to the profile
                if (out?.error) setError(out.error);
              })
            }
            className="btn btn-danger"
          >
            {busy ? "Deleting…" : "Yes, delete it"}
          </button>
          <button type="button" disabled={busy} onClick={() => setAsked(false)} className="btn btn-ghost">
            Keep it
          </button>
        </div>
      ) : (
        <button type="button" onClick={() => setAsked(true)} className="btn btn-danger">
          Delete this piece
        </button>
      )}
      {error && <p className="mt-2 text-sm text-skip">{error}</p>}
    </section>
  );
}
