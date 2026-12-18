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
        setScore(await votePiece(props.pieceId, next as -1 | 0 | 1));
        setMine(next);
        setError(null);
      } catch {
        setError("Vote not saved.");
      }
    });
  };

  if (!props.signedIn) return <span className="text-sm opacity-70">score {score} · sign in to vote</span>;
  const button = (value: -1 | 1, label: string) => (
    <button
      type="button"
      disabled={pending}
      onClick={() => cast(value)}
      aria-pressed={mine === value}
      className={`rounded border px-2 py-0.5 text-sm ${mine === value ? "border-current font-bold" : "border-black/20 dark:border-white/25"}`}
    >
      {label}
    </button>
  );
  return (
    <span className="flex items-center gap-2">
      {button(1, "▲ Up")}
      <span className="min-w-8 text-center text-sm">{score}</span>
      {button(-1, "▼ Down")}
      {error && <span className="text-sm text-red-600">{error}</span>}
    </span>
  );
}
