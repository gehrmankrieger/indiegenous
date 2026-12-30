import { notFound } from "next/navigation";
import { Suspense } from "react";

import { Avatar } from "@/components/Art";
import { Loading, SectionHead } from "@/components/Loading";
import { PieceGrid } from "@/components/PieceGrid";
import { api, ApiError, type PieceSummary, type User } from "@/lib/api";
import { day, PIECES_PER_PAGE } from "@/lib/site";

async function Writer({ params }: { params: PageProps<"/writers/[id]">["params"] }) {
  const { id } = await params;
  let writer: User & { pieces: PieceSummary[]; piece_count: number };
  try {
    writer = await api(`/users/${Number(id)}`);
  } catch (err) {
    if (err instanceof ApiError && err.status === 404) notFound();
    throw err;
  }
  const count = writer.piece_count;
  return (
    <>
      <section className="card flex flex-wrap items-center gap-6 p-6 md:p-8">
        <Avatar src={writer.avatar_url} name={writer.name} size={88} />
        <div>
          <p className="kicker">Writer</p>
          <h1 className="font-display text-5xl font-extrabold uppercase leading-none tracking-tight">{writer.name}</h1>
          <p className="mt-2 text-sm text-muted">
            Writing since {day(writer.created_at)} · {count} piece{count === 1 ? "" : "s"}
          </p>
          {writer.industry && (
            <p className="mt-3">
              <span className="chip bg-teal-400/15 normal-case tracking-normal text-teal-300">
                industry: {writer.industry}
              </span>
            </p>
          )}
        </div>
      </section>
      <section className="mt-12">
        <SectionHead title="Pieces" />
        {count === 0 ? (
          <p className="card p-6 text-muted">No pieces yet.</p>
        ) : (
          <PieceGrid
            pieces={writer.pieces.slice(0, PIECES_PER_PAGE)}
            query={{ sort: "new", author: writer.id }}
            start={PIECES_PER_PAGE}
            more={count > PIECES_PER_PAGE}
          />
        )}
      </section>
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
