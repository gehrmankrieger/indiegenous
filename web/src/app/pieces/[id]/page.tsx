import Link from "next/link";
import { notFound } from "next/navigation";
import { Suspense } from "react";
import { Loading } from "@/components/Loading";

import { CheckPoller } from "@/components/CheckPoller";
import { Disclosures, Labels } from "@/components/Labels";
import { PieceBody } from "@/components/PieceBody";
import { VoteButtons } from "@/components/VoteButtons";
import { api, ApiError, type Piece } from "@/lib/api";
import { currentUserId } from "@/lib/auth";
import { day } from "@/lib/site";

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
  return (
    <article>
      <div className="mb-1 text-sm opacity-80">
        <Link href={`/games/${piece.appid}`} className="font-medium">{piece.game}</Link> ·{" "}
        <Link href={`/writers/${piece.author_id}`}>{piece.author}</Link> · {day(piece.published_at)}
      </div>
      <h1 className="text-2xl font-bold">{piece.title}</h1>
      <div className="mt-2">
        <Labels piece={piece} />
      </div>
      {piece.kind === "review" && (
        <p className="mt-2 text-sm opacity-80">
          Played on {piece.platform}, version {piece.version_played}.
        </p>
      )}
      {piece.kind === "patch" && piece.patch_url && (
        <p className="mt-2 text-sm">
          Covers{" "}
          <a href={piece.patch_url} className="underline" rel="nofollow ugc noopener">
            these patch notes
          </a>
          .
        </p>
      )}
      {piece.kind === "news" && piece.source_urls.length > 0 && (
        <p className="mt-2 text-sm">
          Sources:{" "}
          {piece.source_urls.map((u, i) => (
            <a key={u} href={u} className="mr-2 underline" rel="nofollow ugc noopener">
              {i + 1}
            </a>
          ))}
        </p>
      )}
      <div className="mt-3">
        <Disclosures piece={piece} />
      </div>

      <div className="mt-6">
        <PieceBody body={piece.body} notes={piece.notes_list} />
      </div>

      <div className="mt-6 text-sm opacity-80">
        {piece.check_status === "pending" && (
          <>
            Fact check pending: notes appear here when it finishes. <CheckPoller />
          </>
        )}
        {piece.check_status === "failed" && "The fact check couldn't finish for this piece."}
        {piece.check_status === "done" &&
          (piece.notes_list.length === 0
            ? "Fact-checked: no claim conflicts with the sources found."
            : `Fact-checked: ${piece.notes_list.length} note${piece.notes_list.length === 1 ? "" : "s"}.`)}
      </div>
      <div className="mt-4">
        <VoteButtons pieceId={piece.id} score={piece.score} myVote={piece.my_vote} signedIn={!!uid} />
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
