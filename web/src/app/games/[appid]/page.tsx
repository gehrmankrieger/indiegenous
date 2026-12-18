import { notFound } from "next/navigation";
import { Suspense } from "react";
import { Loading } from "@/components/Loading";

import { OpinionChart } from "@/components/OpinionChart";
import { PieceCard } from "@/components/PieceCard";
import { api, ApiError, type DigestPoint, type Game } from "@/lib/api";
import { day } from "@/lib/site";

const FACTS = ["Developer", "Publisher", "Release date", "Price on Steam (US)", "Platforms", "Genres"];

function Points({ title, points }: { title: string; points: DigestPoint[] }) {
  return (
    <div>
      <h3 className="mb-2 font-semibold">{title}</h3>
      <ul className="space-y-3">
        {points.map((p) => (
          <li key={p.point}>
            <p>{p.point}</p>
            <ul className="mt-1 space-y-1 text-sm opacity-80">
              {p.quotes.map((q) => (
                <li key={q.review_id}>
                  “{q.text}”{" "}
                  <a href={q.url} className="underline" rel="nofollow noopener" target="_blank">
                    review
                  </a>{" "}
                  <span className="opacity-70">
                    ({q.recommended ? "recommends" : "doesn't recommend"}, {q.hours} h)
                  </span>
                </li>
              ))}
            </ul>
          </li>
        ))}
      </ul>
    </div>
  );
}

async function GameView({ params }: { params: PageProps<"/games/[appid]">["params"] }) {
  const { appid } = await params;
  let game: Game;
  try {
    game = await api<Game>(`/games/${Number(appid)}`);
  } catch (err) {
    if (err instanceof ApiError && err.status === 404) notFound();
    throw err;
  }
  const digest = game.digest?.body;
  return (
    <>
      <h1 className="text-2xl font-bold">{game.name}</h1>
      <section className="mt-4">
        <dl className="grid grid-cols-[max-content_1fr] gap-x-4 gap-y-1 text-sm">
          {FACTS.filter((k) => game.store[k]).map((k) => (
            <div key={k} className="contents">
              <dt className="opacity-70">{k}</dt>
              <dd>{game.store[k]}</dd>
            </div>
          ))}
          {Object.entries(game.review_score).map(([k, v]) => (
            <div key={k} className="contents">
              <dt className="opacity-70">Steam reviews, {k.toLowerCase()}</dt>
              <dd>{v}</dd>
            </div>
          ))}
        </dl>
        <p className="mt-2 text-xs opacity-70">
          From the <a href={game.store_url} className="underline">Steam store</a>
          {game.store_as_of && `, as of ${day(game.store_as_of)}`}.
        </p>
      </section>

      <section className="mt-8">
        <h2 className="mb-3 text-xl font-semibold">What players say</h2>
        {digest ? (
          <>
            <div className="grid gap-6 md:grid-cols-2">
              <Points title="What they love" points={digest.loves} />
              <Points title="What they hate" points={digest.hates} />
            </div>
            <p className="mt-4"><strong>For:</strong> {digest.who_for}</p>
            <p><strong>Not for:</strong> {digest.who_not_for}</p>
            <p className="mt-2 text-xs opacity-70">
              Summarised by AI from {digest.sample.recommend} reviews that recommend the game and{" "}
              {digest.sample.not_recommend} that don&apos;t (the most helpful on Steam, picked
              evenly), on {day(game.digest!.created_at)}. Every quote was checked word for word
              against its review.
            </p>
          </>
        ) : (
          <p className="opacity-70">No digest yet.</p>
        )}
        <div className="mt-6">
          <OpinionChart months={game.months} />
        </div>
      </section>

      {game.patches.length > 0 && (
        <section className="mt-8">
          <h2 className="mb-2 text-xl font-semibold">Latest patches</h2>
          <ul className="space-y-1">
            {game.patches.map((p) => (
              <li key={p.url}>
                <a href={p.url} className="underline">{p.title}</a>{" "}
                <span className="text-sm opacity-70">{day(p.published)}</span>
              </li>
            ))}
          </ul>
        </section>
      )}

      <section className="mt-8">
        <h2 className="text-xl font-semibold">Pieces</h2>
        {game.pieces.length === 0 ? (
          <p className="py-2 opacity-70">No pieces about this game yet.</p>
        ) : (
          game.pieces.map((p) => <PieceCard key={p.id} piece={p} />)
        )}
      </section>
    </>
  );
}

export default function GamePage(props: PageProps<"/games/[appid]">) {
  return (
    <Suspense fallback={<Loading />}>
      <GameView params={props.params} />
    </Suspense>
  );
}
