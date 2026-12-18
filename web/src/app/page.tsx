import Link from "next/link";
import { Suspense } from "react";
import { Loading } from "@/components/Loading";

import { PieceCard } from "@/components/PieceCard";
import { api, type PieceSummary } from "@/lib/api";

async function Feed({ searchParams }: { searchParams: PageProps<"/">["searchParams"] }) {
  const sort = (await searchParams).sort === "top" ? "top" : "new";
  const pieces = await api<PieceSummary[]>(`/feed?sort=${sort}&limit=30`);
  return (
    <>
      <div className="mb-2 flex gap-4 text-sm">
        <Link href="/" className={sort === "new" ? "font-bold underline" : "opacity-70"}>
          New
        </Link>
        <Link href="/?sort=top" className={sort === "top" ? "font-bold underline" : "opacity-70"}>
          Top
        </Link>
      </div>
      {pieces.length === 0 ? (
        <p className="py-8 opacity-70">
          Nothing published yet. <Link href="/write" className="underline">Write the first piece.</Link>
        </p>
      ) : (
        pieces.map((p) => <PieceCard key={p.id} piece={p} />)
      )}
    </>
  );
}

export default function Home(props: PageProps<"/">) {
  return (
    <Suspense fallback={<Loading label="Loading the feed…" />}>
      <Feed searchParams={props.searchParams} />
    </Suspense>
  );
}
