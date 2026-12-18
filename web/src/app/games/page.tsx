import type { Metadata } from "next";
import { Suspense } from "react";

import { GameCard } from "@/components/GameCard";
import { Loading } from "@/components/Loading";
import { api, type GameSummary } from "@/lib/api";

export const metadata: Metadata = { title: "Games" };

async function GameList() {
  const games = await api<GameSummary[]>("/games");
  return (
    <div className="grid grid-cols-2 gap-4 sm:grid-cols-3 lg:grid-cols-4">
      {games.map((g) => (
        <GameCard key={g.appid} game={g} />
      ))}
    </div>
  );
}

export default function GamesPage() {
  return (
    <>
      <header className="mb-8">
        <p className="kicker">Steam data, player reviews, patch history</p>
        <h1 className="mt-1 font-display text-5xl font-extrabold uppercase tracking-tight">Games</h1>
        <p className="mt-2 max-w-2xl text-muted">
          Each game page has its Steam facts, a digest of what players love and hate, how opinion
          moved month by month, and every piece written about it.
        </p>
      </header>
      <Suspense fallback={<Loading label="Loading games…" />}>
        <GameList />
      </Suspense>
    </>
  );
}
