import Link from "next/link";

import { Labels } from "@/components/Labels";
import type { PieceSummary } from "@/lib/api";
import { day } from "@/lib/site";

export function PieceCard({ piece }: { piece: PieceSummary }) {
  return (
    <article className="border-b border-black/10 py-4 dark:border-white/15">
      <div className="mb-1 flex flex-wrap items-center gap-2 text-sm opacity-80">
        <Link href={`/games/${piece.appid}`} className="font-medium">
          {piece.game}
        </Link>
        <span>·</span>
        <Link href={`/writers/${piece.author_id}`}>{piece.author}</Link>
        <span>·</span>
        <span>{day(piece.published_at)}</span>
      </div>
      <h2 className="text-lg font-semibold">
        <Link href={`/pieces/${piece.id}`}>{piece.title}</Link>
      </h2>
      <p className="mt-1 line-clamp-2 opacity-80">{piece.excerpt}</p>
      <div className="mt-2 flex flex-wrap items-center gap-3 text-sm">
        <Labels piece={piece} />
        <span className="opacity-70">score {piece.score}</span>
        <span className="opacity-70">
          {piece.check_status === "pending"
            ? "fact check pending"
            : `${piece.notes} fact note${piece.notes === 1 ? "" : "s"}`}
        </span>
      </div>
    </article>
  );
}
