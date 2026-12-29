import Link from "next/link";
import { notFound } from "next/navigation";
import { Suspense } from "react";

import { Avatar, Cover } from "@/components/Art";
import { CheckPoller } from "@/components/CheckPoller";
import { Disclosures, KindChip, Labels, VerdictChip } from "@/components/Labels";
import { Loading } from "@/components/Loading";
import { PieceBody } from "@/components/PieceBody";
import { VoteButtons } from "@/components/VoteButtons";
import { api, ApiError, type Piece } from "@/lib/api";
import { currentUserId } from "@/lib/auth";
import { art, day, VERDICT_LABELS, VERDICT_TONES } from "@/lib/site";

function CheckStatus({ piece }: { piece: Piece }) {
  const count = piece.notes_list.length;
  const text =
    piece.check_status === "pending"
      ? "Fact check pending: notes appear here when it finishes."
      : piece.check_status === "failed"
        ? "The fact check couldn't finish for this piece."
        : count === 0
          ? "Fact-checked: no checked claim conflicts with the sources found."
          : `Fact-checked: ${count} note${count === 1 ? "" : "s"} above, each with its source.`;
  return (
    <div className="flex items-center gap-3 rounded-xl border border-line bg-surface px-4 py-3 text-sm">
      <span
        aria-hidden
        className={`h-2.5 w-2.5 shrink-0 rounded-full ${piece.check_status === "done" ? "bg-buy" : piece.check_status === "pending" ? "animate-pulse bg-wait" : "bg-skip"}`}
      />
      <span className="text-fg/85">
        {text}
        {piece.check_status === "done" && piece.unchecked > 0 &&
          ` ${piece.unchecked} claim${piece.unchecked === 1 ? "" : "s"} couldn't be checked.`}
      </span>
      {piece.check_status === "pending" && <CheckPoller />}
    </div>
  );
}

async function PieceView({ params }: { params: PageProps<"/pieces/[id]">["params"] }) {
  const { id } = await params;
  const uid = await currentUserId();
  let piece: Piece;
  try {
    piece = await api<Piece>(`/pieces/${Number(id)}`, { userId: uid });
  } catch (err) {
    if (err instanceof ApiError && err.status === 404) notFound();
    throw err;
  }
  const mine = uid === piece.author_id;
  return (
    <article>
      <header className="relative overflow-hidden rounded-2xl border border-line bg-surface">
        <Cover src={art.hero(piece.appid)} sizes="(min-width: 1152px) 1152px, 100vw" priority />
        <div className="absolute inset-0 bg-gradient-to-t from-bg via-bg/80 to-bg/20" />
        <div className="relative flex min-h-[24rem] flex-col justify-end p-6 md:min-h-[28rem] md:p-10">
          <div className="max-w-4xl">
            <div className="flex flex-wrap items-center gap-2">
              <KindChip kind={piece.kind} />
              {piece.verdict && <VerdictChip verdict={piece.verdict} />}
              <Link href={`/games/${piece.appid}`} className="kicker ml-1 hover:underline">
                {piece.game}
              </Link>
            </div>
            <h1 className="mt-3 font-display text-4xl font-extrabold leading-[0.95] tracking-tight md:text-6xl">
              {piece.title}
            </h1>
            <div className="mt-5 flex flex-wrap items-center gap-3 text-sm">
              <Link href={`/writers/${piece.author_id}`} className="flex items-center gap-2.5 font-semibold hover:text-accent">
                <Avatar src={piece.author_avatar} name={piece.author} size={36} />
                {piece.author}
              </Link>
              <span className="text-muted">
                <time dateTime={piece.published_at}>{day(piece.published_at)}</time>
                {piece.edited_at && (
                  <>
                    {" "}· edited <time dateTime={piece.edited_at}>{day(piece.edited_at)}</time>
                  </>
                )}
              </span>
              <Labels piece={piece} />
              {mine && (
                <Link href={`/pieces/${piece.id}/edit`} className="btn btn-ghost px-3 py-1 text-xs">
                  Edit
                </Link>
              )}
            </div>
          </div>
        </div>
      </header>

      <div className="mx-auto mt-10 max-w-3xl">
        {piece.kind === "review" && piece.verdict && (
          <div className="card mb-8 flex flex-wrap items-center gap-4 p-5">
            <span className={`rounded-lg px-4 py-2 font-display text-2xl font-extrabold uppercase ${VERDICT_TONES[piece.verdict]}`}>
              {VERDICT_LABELS[piece.verdict]}
            </span>
            <span className="text-sm text-muted">
              The writer&apos;s verdict. Played on{" "}
              <span className="text-fg">{piece.platform}</span>, version{" "}
              <span className="text-fg">{piece.version_played}</span>.
            </span>
          </div>
        )}
        {piece.kind === "patch" && piece.patch_url && (
          <p className="mb-6 text-sm text-muted">
            Covers{" "}
            <a href={piece.patch_url} className="text-accent hover:underline" rel="nofollow ugc noopener">
              these patch notes
            </a>
            .
          </p>
        )}
        {piece.kind === "news" && piece.source_urls.length > 0 && (
          <p className="mb-6 text-sm text-muted">
            Sources:{" "}
            {piece.source_urls.map((u, i) => (
              <a key={u} href={u} className="mr-2 text-accent hover:underline" rel="nofollow ugc noopener">
                [{i + 1}]
              </a>
            ))}
          </p>
        )}

        <div className="text-[1.0625rem] text-fg/90">
          <PieceBody body={piece.body} notes={piece.notes_list} mine={mine} />
        </div>

        <div className="mt-10 space-y-6">
          <CheckStatus piece={piece} />
          <div className="card p-5">
            <h2 className="kicker mb-3">Disclosures</h2>
            <Disclosures piece={piece} />
          </div>
          <div className="flex flex-wrap items-center justify-between gap-4 border-t border-line pt-6">
            <VoteButtons pieceId={piece.id} score={piece.score} myVote={piece.my_vote} signedIn={!!uid} />
            <Link href={`/games/${piece.appid}`} className="text-sm font-semibold text-accent hover:underline">
              More on {piece.game} →
            </Link>
          </div>
        </div>
      </div>
    </article>
  );
}

export default function PiecePage(props: PageProps<"/pieces/[id]">) {
  return (
    <Suspense fallback={<Loading />}>
      <PieceView params={props.params} />
    </Suspense>
  );
}
