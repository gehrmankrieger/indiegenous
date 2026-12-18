import { notFound } from "next/navigation";
import { Suspense } from "react";
import { Loading } from "@/components/Loading";

import { PieceCard } from "@/components/PieceCard";
import { api, ApiError, type PieceSummary, type User } from "@/lib/api";
import { day } from "@/lib/site";

async function Writer({ params }: { params: PageProps<"/writers/[id]">["params"] }) {
  const { id } = await params;
  let writer: User & { pieces: PieceSummary[] };
  try {
    writer = await api(`/users/${Number(id)}`);
  } catch (err) {
    if (err instanceof ApiError && err.status === 404) notFound();
    throw err;
  }
  return (
    <>
      <h1 className="text-2xl font-bold">{writer.name}</h1>
      <p className="text-sm opacity-75">
        Writing since {day(writer.created_at)}
        {writer.industry && (
          <span className="ml-2 rounded bg-fuchsia-500/20 px-1.5 py-0.5 text-xs font-medium">
            industry: {writer.industry}
          </span>
        )}
      </p>
      <div className="mt-4">
        {writer.pieces.length === 0 ? (
          <p className="opacity-70">No pieces yet.</p>
        ) : (
          writer.pieces.map((p) => <PieceCard key={p.id} piece={p} />)
        )}
      </div>
    </>
  );
}

export default function WriterPage(props: PageProps<"/writers/[id]">) {
  return (
    <Suspense fallback={<Loading />}>
      <Writer params={props.params} />
    </Suspense>
  );
}
