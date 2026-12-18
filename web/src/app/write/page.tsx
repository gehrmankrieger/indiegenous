import type { Metadata } from "next";
import Link from "next/link";
import { Suspense } from "react";
import { Loading } from "@/components/Loading";

import { WriteForm } from "@/components/WriteForm";
import { api, type GameSummary, type Me } from "@/lib/api";
import { currentUserId } from "@/lib/auth";

export const metadata: Metadata = { title: "Write" };

async function Writer() {
  const uid = await currentUserId();
  if (!uid) {
    return (
      <p>
        <Link href="/signin?next=/write" className="underline">Sign in</Link> to write.
      </p>
    );
  }
  const [me, games] = await Promise.all([
    api<Me>("/me", { userId: uid }),
    api<GameSummary[]>("/games"),
  ]);
  return (
    <WriteForm
      games={games}
      editorOn={me.editor_on}
      editorLeft={Math.max(0, me.editor_runs_per_day - me.editor_runs_today)}
      mayPublish={me.may_publish}
    />
  );
}

export default function WritePage() {
  return (
    <>
      <h1 className="mb-4 text-2xl font-bold">Write</h1>
      <Suspense fallback={<Loading />}>
        <Writer />
      </Suspense>
    </>
  );
}
