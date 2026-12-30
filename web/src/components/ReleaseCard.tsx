import Link from "next/link";

import { Cover } from "@/components/Art";
import { ScoreBadge } from "@/components/GameCard";
import { KindChip, Labels, VerdictChip } from "@/components/Labels";
import { Byline } from "@/components/PieceCard";
import type { GameSummary, PieceSummary } from "@/lib/api";
import { art, day, summaryScore } from "@/lib/site";

function Preview({ piece }: { piece: PieceSummary }) {
  return (
    <li className="space-y-1.5 border-t border-line p-4">
      <div className="flex flex-wrap items-center gap-1.5">
        <KindChip kind={piece.kind} />
        {piece.verdict && <VerdictChip verdict={piece.verdict} />}
        <Labels piece={piece} />
      </div>
      <h4 className="font-display text-xl font-bold leading-tight">
        <Link href={`/pieces/${piece.id}`} className="hover:text-accent">
          {piece.title}
        </Link>
      </h4>
      <p className="line-clamp-2 text-sm leading-relaxed text-muted">{piece.excerpt}</p>
      <Byline piece={piece} />
    </li>
  );
}

/** A new or upcoming game, with previews of the pieces about it. */
export function ReleaseCard({ game }: { game: GameSummary }) {
  const previews = game.previews ?? [];
  return (
    <article className="card flex flex-col overflow-hidden">
      <Link href={`/games/${game.appid}`} className="group flex items-center gap-4 p-3">
        <span className="relative block aspect-[460/215] w-2/5 shrink-0 overflow-hidden rounded-lg bg-raised">
          <Cover
            src={art.header(game)}
            sizes="(min-width: 1024px) 230px, 40vw"
            className="transition duration-300 group-hover:scale-[1.04]"
          />
        </span>
        <span className="min-w-0 space-y-1.5">
          <h3 className="line-clamp-2 font-semibold leading-snug group-hover:text-accent">{game.name}</h3>
          <span className="block text-xs text-muted">
            {game.coming ? `Out ${day(game.coming)}` : `Released ${day(game.released)}`}
          </span>
          {!game.coming && <ScoreBadge score={summaryScore(game.review_score)} />}
        </span>
      </Link>
      {previews.length > 0 ? (
        <ul>
          {previews.map((p) => (
            <Preview key={p.id} piece={p} />
          ))}
        </ul>
      ) : (
        <p className="mt-auto border-t border-line px-4 py-3 text-sm text-muted">
          No pieces yet.{" "}
          <Link href={`/write?game=${game.appid}`} className="font-semibold text-accent hover:underline">
            Write the first
          </Link>
        </p>
      )}
      {game.pieces > previews.length && previews.length > 0 && (
        <Link href={`/games/${game.appid}`} className="border-t border-line px-4 py-3 text-sm font-semibold text-accent hover:underline">
          All {game.pieces} pieces →
        </Link>
      )}
    </article>
  );
}
