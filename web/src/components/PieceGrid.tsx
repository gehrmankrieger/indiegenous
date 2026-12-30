"use client";

import { useState, useTransition } from "react";

import { morePieces, type FeedQuery } from "@/app/actions";
import { PieceCard } from "@/components/PieceCard";
import type { PieceSummary } from "@/lib/api";

/** Piece cards with a "Load more" button. ``start`` is how many pieces of the list the page
 *  already shows, a lead story included; ``more``: there may be others after them. */
export function PieceGrid({
  pieces,
  query,
  start,
  more,
}: {
  pieces: PieceSummary[];
  query: FeedQuery;
  start: number;
  more: boolean;
}) {
  const [extra, setExtra] = useState<PieceSummary[]>([]);
  const [offset, setOffset] = useState(start);
  const [left, setLeft] = useState(more);
  const [error, setError] = useState<string | null>(null);
  const [busy, load] = useTransition();

  // The list can move between two loads (a new piece, a vote): show each piece once.
  const shown = [...new Map([...pieces, ...extra].map((p) => [p.id, p])).values()];
  return (
    <>
      <div className="grid gap-6 sm:grid-cols-2">
        {shown.map((p) => (
          <PieceCard key={p.id} piece={p} />
        ))}
      </div>
      {left && (
        <div className="mt-8 text-center">
          <button
            type="button"
            disabled={busy}
            className="btn btn-ghost btn-lg"
            onClick={() =>
              load(async () => {
                const out = await morePieces(query, offset);
                if (!out.ok) return setError(out.error);
                setError(null);
                setExtra((old) => [...old, ...out.pieces]);
                setOffset(offset + out.pieces.length);
                setLeft(out.more);
              })
            }
          >
            {busy ? "Loading…" : "Load more"}
          </button>
          {error && <p className="mt-2 text-sm text-skip">{error}</p>}
        </div>
      )}
    </>
  );
}
