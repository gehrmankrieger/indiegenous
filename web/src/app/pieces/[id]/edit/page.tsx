import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { Suspense } from "react";

import { DeletePiece } from "@/components/DeletePiece";
import { Loading } from "@/components/Loading";
import { WriteForm } from "@/components/WriteForm";
import { api, ApiError, type Me, type Piece } from "@/lib/api";
import { currentUserId } from "@/lib/auth";

export const metadata: Metadata = { title: "Edit" };

async function Editor({ params }: { params: PageProps<"/pieces/[id]/edit">["params"] }) {
  const { id } = await params;
  const uid = await currentUserId();
  if (!uid) notFound();
  let piece: Piece;
  try {
    piece = await api<Piece>(`/pieces/${Number(id)}`, { userId: uid });
  } catch (err) {
    if (err instanceof ApiError && err.status === 404) notFound();
    throw err;
  }
  if (piece.author_id !== uid) notFound(); // the API refuses the edit too
  const me = await api<Me>("/me", { userId: uid });
  return (
    <>
      <p className="mb-8 text-muted">
        About <span className="text-fg">{piece.game}</span>.{" "}
        <Link href={`/pieces/${piece.id}`} className="text-accent hover:underline">
          Back to the piece
        </Link>
      </p>
      <WriteForm
        games={[]}
        editorOn={me.editor_on}
        editorLeft={Math.max(0, me.editor_runs_per_day - me.editor_runs_today)}
        mayPublish
        piece={piece}
      />
      <DeletePiece pieceId={piece.id} />
    </>
  );
}

export default function EditPage(props: PageProps<"/pieces/[id]/edit">) {
  return (
    <div className="mx-auto max-w-3xl">
      <h1 className="mb-2 font-display text-5xl font-extrabold uppercase tracking-tight">Edit your piece</h1>
      <Suspense fallback={<Loading />}>
        <Editor params={props.params} />
      </Suspense>
    </div>
  );
}
