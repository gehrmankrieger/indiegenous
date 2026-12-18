import type { Metadata } from "next";
import Link from "next/link";
import { Suspense } from "react";

import { Loading } from "@/components/Loading";
import { WriteForm } from "@/components/WriteForm";
import { api, type GameSummary, type Me } from "@/lib/api";
import { currentUserId } from "@/lib/auth";

export const metadata: Metadata = { title: "Write" };

async function Writer({ searchParams }: { searchParams: PageProps<"/write">["searchParams"] }) {
  const uid = await currentUserId();
  if (!uid) {
    return (
      <div className="card flex flex-wrap items-center justify-between gap-4 p-6">
        <p className="text-muted">Sign in with Steam to write and publish.</p>
        <Link href="/signin?next=/write" className="btn btn-primary">
          Sign in
        </Link>
      </div>
    );
  }
  const [me, games, params] = await Promise.all([
    api<Me>("/me", { userId: uid }),
    api<GameSummary[]>("/games"),
    searchParams,
  ]);
  const asked = Number(Array.isArray(params.game) ? params.game[0] : params.game);
  const game = games.some((g) => g.appid === asked) ? asked : games[0]?.appid;
  return (
    <WriteForm
      games={games}
      initialGame={game}
      editorOn={me.editor_on}
      editorLeft={Math.max(0, me.editor_runs_per_day - me.editor_runs_today)}
      mayPublish={me.may_publish}
    />
  );
}

export default function WritePage(props: PageProps<"/write">) {
  return (
    <div className="mx-auto max-w-3xl">
      <header className="mb-8">
        <p className="kicker">Review, patch take, news or opinion</p>
        <h1 className="mt-1 font-display text-5xl font-extrabold uppercase tracking-tight">Write a piece</h1>
        <p className="mt-2 text-muted">
          Your words are published as you write them. AI only adds fact notes under the claims it
          checks, each with its source.
        </p>
      </header>
      <Suspense fallback={<Loading />}>
        <Writer searchParams={props.searchParams} />
      </Suspense>
    </div>
  );
}
