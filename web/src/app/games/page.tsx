import type { Metadata } from "next";
import Link from "next/link";
import { Suspense } from "react";
import { Loading } from "@/components/Loading";

import { api, type GameSummary } from "@/lib/api";

export const metadata: Metadata = { title: "Games" };

async function GameList() {
  const games = await api<GameSummary[]>("/games");
  return (
    <ul className="divide-y divide-black/10 dark:divide-white/15">
      {games.map((g) => {
        const score = g.review_score?.split("\n")[1]?.replace("All languages: ", "");
        return (
          <li key={g.appid} className="py-3">
            <Link href={`/games/${g.appid}`} className="font-semibold">
              {g.name}
            </Link>
            <div className="text-sm opacity-75">
              {score && <span>Steam: {score}</span>}
              {g.pieces > 0 && <span> · {g.pieces} piece{g.pieces === 1 ? "" : "s"}</span>}
            </div>
          </li>
        );
      })}
    </ul>
  );
}

export default function GamesPage() {
  return (
    <>
      <h1 className="mb-4 text-2xl font-bold">Games</h1>
      <Suspense fallback={<Loading label="Loading games…" />}>
        <GameList />
      </Suspense>
    </>
  );
}
