import Link from "next/link";

import { Avatar, Cover } from "@/components/Art";
import { KindChip, Labels, VerdictChip } from "@/components/Labels";
import type { PieceSummary } from "@/lib/api";
import { art, day } from "@/lib/site";

function CheckLine({ piece }: { piece: PieceSummary }) {
  if (piece.check_status === "pending") return <span>fact check pending</span>;
  if (piece.check_status === "failed") return null;
  return (
    <span>
      {piece.notes === 0 ? "fact-checked" : `${piece.notes} fact note${piece.notes === 1 ? "" : "s"}`}
    </span>
  );
}

function Byline({ piece }: { piece: PieceSummary }) {
  return (
    <div className="flex flex-wrap items-center gap-x-2 gap-y-1 text-xs text-muted">
      <Link href={`/writers/${piece.author_id}`} className="flex items-center gap-2 font-medium text-fg hover:text-accent">
        <Avatar src={piece.author_avatar} name={piece.author} size={22} />
        {piece.author}
      </Link>
      <span aria-hidden>·</span>
      <time dateTime={piece.published_at}>{day(piece.published_at)}</time>
      <span aria-hidden>·</span>
      <span>▲ {piece.score}</span>
      <span aria-hidden>·</span>
      <CheckLine piece={piece} />
    </div>
  );
}

/** A piece in a grid: the game's art, then the headline. */
export function PieceCard({ piece }: { piece: PieceSummary }) {
  return (
    <article className="group card flex flex-col overflow-hidden">
      <Link href={`/pieces/${piece.id}`} className="relative block aspect-[16/9] overflow-hidden bg-raised" tabIndex={-1} aria-hidden>
        <Cover
          src={art.capsule(piece.appid)}
          sizes="(min-width: 1024px) 380px, (min-width: 640px) 50vw, 100vw"
          className="transition duration-300 group-hover:scale-[1.04]"
        />
        <span className="absolute left-3 top-3 flex gap-1.5">
          <KindChip kind={piece.kind} />
          {piece.verdict && <VerdictChip verdict={piece.verdict} />}
        </span>
      </Link>
      <div className="flex flex-1 flex-col p-4">
        <Link href={`/games/${piece.appid}`} className="kicker hover:underline">
          {piece.game}
        </Link>
        <h3 className="mt-1 font-display text-2xl font-bold leading-[1.05] tracking-tight">
          <Link href={`/pieces/${piece.id}`} className="hover:text-accent">
            {piece.title}
          </Link>
        </h3>
        <p className="mt-2 line-clamp-2 text-sm leading-relaxed text-muted">{piece.excerpt}</p>
        <div className="mt-auto space-y-2 pt-4">
          <Labels piece={piece} />
          <Byline piece={piece} />
        </div>
      </div>
    </article>
  );
}

/** The first piece of the feed, full width over the game's art. */
export function LeadStory({ piece }: { piece: PieceSummary }) {
  return (
    <article className="group relative overflow-hidden rounded-2xl border border-line bg-surface">
      <Cover src={art.hero(piece.appid)} sizes="(min-width: 1152px) 1152px, 100vw" priority className="transition duration-500 group-hover:scale-[1.02]" />
      <div className="absolute inset-0 bg-gradient-to-t from-bg via-bg/75 to-bg/10" />
      <div className="absolute inset-0 bg-gradient-to-r from-bg/80 to-transparent" />
      <div className="relative flex min-h-[26rem] flex-col justify-end p-6 md:min-h-[30rem] md:p-10">
        <div className="max-w-3xl">
          <div className="flex flex-wrap items-center gap-2">
            <KindChip kind={piece.kind} />
            {piece.verdict && <VerdictChip verdict={piece.verdict} />}
            <Link href={`/games/${piece.appid}`} className="kicker ml-1 hover:underline">
              {piece.game}
            </Link>
          </div>
          <h2 className="mt-3 font-display text-4xl font-bold leading-[0.95] tracking-tight md:text-6xl">
            <Link href={`/pieces/${piece.id}`} className="hover:text-accent">
              {piece.title}
            </Link>
          </h2>
          <p className="mt-3 line-clamp-2 max-w-2xl text-fg/80 md:text-lg">{piece.excerpt}</p>
          <div className="mt-4 space-y-2">
            <Labels piece={piece} />
            <Byline piece={piece} />
          </div>
        </div>
      </div>
    </article>
  );
}
