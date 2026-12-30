import Link from "next/link";
import { notFound } from "next/navigation";
import { Suspense } from "react";

import { Cover } from "@/components/Art";
import { ScoreBadge } from "@/components/GameCard";
import { Loading, SectionHead } from "@/components/Loading";
import { OpinionChart } from "@/components/OpinionChart";
import { PieceGrid } from "@/components/PieceGrid";
import { api, ApiError, type DigestPoint, type Game } from "@/lib/api";
import { art, day, parseScore, PIECES_PER_PAGE } from "@/lib/site";

const FACTS = ["Developer", "Publisher", "Release date", "Price on Steam (US)", "Platforms", "Genres"];

function Points({ title, points, tone }: { title: string; points: DigestPoint[]; tone: "love" | "hate" }) {
  const color = tone === "love" ? "text-buy" : "text-skip";
  const bar = tone === "love" ? "bg-buy" : "bg-skip";
  return (
    <div className="card overflow-hidden">
      <div className={`h-1 ${bar}`} />
      <div className="p-5">
        <h3 className={`kicker mb-4 ${color}`}>{title}</h3>
        <ul className="space-y-5">
          {points.map((p) => (
            <li key={p.point}>
              <p className="font-semibold leading-snug">{p.point}</p>
              <ul className="mt-2 space-y-2">
                {p.quotes.map((q) => (
                  <li key={q.review_id} className="border-l-2 border-line pl-3 text-sm text-muted">
                    <span className="italic text-fg/85">“{q.text}”</span>{" "}
                    <a href={q.url} className="whitespace-nowrap text-accent hover:underline" rel="nofollow noopener" target="_blank">
                      review ↗
                    </a>
                    <span className="block text-xs">
                      {q.recommended ? "Recommends" : "Doesn't recommend"} · {q.hours} h played
                    </span>
                  </li>
                ))}
              </ul>
            </li>
          ))}
        </ul>
      </div>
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
  const score = parseScore(game.review_score["All languages"]);
  const byline = [game.store["Developer"], game.store["Release date"]].filter(Boolean).join(" · ");
  return (
    <>
      <section className="relative overflow-hidden rounded-2xl border border-line bg-surface">
        <Cover src={art.hero(game.appid)} sizes="(min-width: 1152px) 1152px, 100vw" priority />
        <div className="absolute inset-0 bg-gradient-to-t from-bg via-bg/70 to-bg/10" />
        <div className="absolute inset-0 bg-gradient-to-r from-bg/80 to-transparent" />
        <div className="relative flex min-h-[22rem] flex-col justify-end p-6 md:min-h-[26rem] md:p-10">
          {byline && <p className="kicker">{byline}</p>}
          <h1 className="mt-2 max-w-4xl font-display text-5xl font-extrabold uppercase leading-[0.92] tracking-tight md:text-7xl">
            {game.name}
          </h1>
          <div className="mt-6 flex flex-wrap items-center gap-3">
            <ScoreBadge score={score} size="lg" />
            <Link href={`/write?game=${game.appid}`} className="btn btn-primary btn-lg">
              Write about it
            </Link>
            <a href={game.store_url} className="btn btn-ghost btn-lg" rel="noopener" target="_blank">
              Steam store ↗
            </a>
          </div>
        </div>
      </section>

      <div className="mt-12 grid gap-12 lg:grid-cols-[1fr_320px]">
        <div className="min-w-0 space-y-14">
          <section>
            <SectionHead title="What players say" />
            {digest ? (
              <>
                <div className="grid gap-5 md:grid-cols-2">
                  <Points title="What they love" points={digest.loves} tone="love" />
                  <Points title="What they hate" points={digest.hates} tone="hate" />
                </div>
                <div className="mt-5 grid gap-5 md:grid-cols-2">
                  <div className="card p-5">
                    <h3 className="kicker mb-2 text-buy">For</h3>
                    <p className="leading-relaxed">{digest.who_for}</p>
                  </div>
                  <div className="card p-5">
                    <h3 className="kicker mb-2 text-skip">Not for</h3>
                    <p className="leading-relaxed">{digest.who_not_for}</p>
                  </div>
                </div>
                <p className="mt-4 text-xs leading-relaxed text-muted">
                  Summarised by AI from {digest.sample.recommend} reviews that recommend the game
                  and {digest.sample.not_recommend} that don&apos;t (the most helpful on Steam,
                  picked evenly), on {day(game.digest!.created_at)}. Every quote was checked word
                  for word against its review.
                </p>
              </>
            ) : (
              <p className="card p-6 text-muted">No digest yet.</p>
            )}
          </section>

          {game.months.length > 0 && (
            <section>
              <SectionHead title="Opinion by month" />
              <div className="card p-5">
                <OpinionChart months={game.months} />
              </div>
            </section>
          )}

          <section>
            <SectionHead title="Pieces" />
            {game.pieces.length === 0 ? (
              <div className="card flex flex-wrap items-center justify-between gap-4 p-6">
                <p className="text-muted">No pieces about {game.name} yet.</p>
                <Link href={`/write?game=${game.appid}`} className="btn btn-primary">
                  Write the first
                </Link>
              </div>
            ) : (
              <PieceGrid
                pieces={game.pieces.slice(0, PIECES_PER_PAGE)}
                query={{ sort: "new", appid: game.appid }}
                start={PIECES_PER_PAGE}
                more={game.pieces.length > PIECES_PER_PAGE}
              />
            )}
          </section>
        </div>

        <aside className="space-y-6">
          <div className="card p-5">
            <h2 className="kicker mb-4">Store facts</h2>
            <dl className="space-y-3 text-sm">
              {FACTS.filter((k) => game.store[k]).map((k) => (
                <div key={k}>
                  <dt className="text-xs uppercase tracking-wider text-muted">{k}</dt>
                  <dd className="mt-0.5">{game.store[k]}</dd>
                </div>
              ))}
              {Object.entries(game.review_score).map(([k, v]) => (
                <div key={k}>
                  <dt className="text-xs uppercase tracking-wider text-muted">Steam reviews, {k.toLowerCase()}</dt>
                  <dd className="mt-0.5">{v}</dd>
                </div>
              ))}
            </dl>
            <p className="mt-4 border-t border-line pt-3 text-xs text-muted">
              From the{" "}
              <a href={game.store_url} className="text-accent hover:underline">
                Steam store
              </a>
              {game.store_as_of && `, as of ${day(game.store_as_of)}`}.
            </p>
          </div>

          {game.patches.length > 0 && (
            <div className="card p-5">
              <h2 className="kicker mb-4">Latest patches</h2>
              <ul className="space-y-3">
                {game.patches.map((p) => (
                  <li key={p.url}>
                    <a href={p.url} className="text-sm font-medium leading-snug hover:text-accent">
                      {p.title}
                    </a>
                    <span className="block text-xs text-muted">{day(p.published)}</span>
                  </li>
                ))}
              </ul>
            </div>
          )}
        </aside>
      </div>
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
