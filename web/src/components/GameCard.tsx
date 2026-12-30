import Link from "next/link";

import { Cover } from "@/components/Art";
import type { GameSummary } from "@/lib/api";
import { art, day, scoreTone, summaryScore, type Score } from "@/lib/site";

/** Steam's review score as a coloured badge: the percentage, then the label. */
export function ScoreBadge({ score, size = "sm" }: { score: Score | null; size?: "sm" | "lg" }) {
  if (!score) return null;
  const big = size === "lg";
  return (
    <span className={`inline-flex items-center gap-2 rounded-lg ${scoreTone(score.percent)} ${big ? "px-3 py-2" : "px-2 py-1"}`}>
      {score.percent !== null && (
        <span className={`font-display font-bold leading-none ${big ? "text-3xl" : "text-base"}`}>
          {score.percent}%
        </span>
      )}
      <span className={`leading-tight ${big ? "text-sm" : "text-xs"}`}>
        <span className="font-semibold">{score.label}</span>
        {big && score.reviews && <span className="block text-xs opacity-80">{score.reviews} on Steam</span>}
      </span>
    </span>
  );
}

export function GameCard({ game }: { game: GameSummary }) {
  return (
    <Link href={`/games/${game.appid}`} className="group card block overflow-hidden">
      <div className="relative aspect-[460/215] overflow-hidden bg-raised">
        <Cover
          src={art.header(game)}
          sizes="(min-width: 1024px) 280px, (min-width: 640px) 33vw, 50vw"
          className="transition duration-300 group-hover:scale-[1.04]"
        />
      </div>
      <div className="space-y-2 p-3">
        <h3 className="line-clamp-1 font-semibold group-hover:text-accent">{game.name}</h3>
        <div className="flex flex-wrap items-center gap-2">
          <ScoreBadge score={summaryScore(game.review_score)} />
          {game.released && (
            <span className="text-xs text-muted">{game.released.slice(0, 4)}</span>
          )}
          {game.coming && <span className="text-xs text-muted">Out {day(game.coming)}</span>}
          {game.pieces > 0 && (
            <span className="text-xs text-muted">
              {game.pieces} piece{game.pieces === 1 ? "" : "s"}
            </span>
          )}
        </div>
      </div>
    </Link>
  );
}
