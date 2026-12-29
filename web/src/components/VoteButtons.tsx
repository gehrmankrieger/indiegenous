"use client";

import { useState, useTransition } from "react";

import { votePiece } from "@/app/actions";

export function VoteButtons(props: {
  pieceId: number;
  score: number;
  myVote: number | null;
  signedIn: boolean;
}) {
  const [score, setScore] = useState(props.score);
  const [mine, setMine] = useState(props.myVote ?? 0);
  const [pending, start] = useTransition();
  const [error, setError] = useState<string | null>(null);

  const cast = (value: -1 | 1) => {
    const next = mine === value ? 0 : value;
    start(async () => {
      try {
        const out = await votePiece(props.pieceId, next as -1 | 0 | 1);
        if (!out.ok) return setError(`Vote not saved. ${out.error}`);
        setScore(out.score);
        setMine(next);
        setError(null);
      } catch {
        setError("Vote not saved.");
      }
    });
  };

  if (!props.signedIn) {
    return (
      <span className="text-sm text-muted">
        <span className="font-display text-xl font-bold text-fg">▲ {score}</span> · sign in to vote
      </span>
    );
  }
  const button = (value: -1 | 1, label: string, on: string) => (
    <button
      type="button"
      disabled={pending}
      onClick={() => cast(value)}
      aria-pressed={mine === value}
      className={`rounded-md px-3 py-1.5 text-sm font-semibold transition-colors ${mine === value ? on : "text-muted hover:bg-raised hover:text-fg"}`}
    >
      {label}
    </button>
  );
  return (
    <span className="flex items-center gap-3">
      <span className="flex items-center rounded-lg border border-line bg-surface p-1">
        {button(1, "▲ Up", "bg-buy/15 text-buy")}
        <span className="min-w-10 text-center font-display text-xl font-bold">{score}</span>
        {button(-1, "▼ Down", "bg-skip/15 text-skip")}
      </span>
      {error && <span className="text-sm text-skip">{error}</span>}
    </span>
  );
}
