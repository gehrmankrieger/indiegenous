import Link from "next/link";
import { Suspense } from "react";

import { Cover } from "@/components/Art";
import { GameCard, GameRow } from "@/components/GameCard";
import { Loading, SectionHead } from "@/components/Loading";
import { LeadStory, PieceCard } from "@/components/PieceCard";
import { api, type GameSummary, type PieceSummary } from "@/lib/api";
import { art } from "@/lib/site";

function SortTabs({ sort }: { sort: "new" | "top" }) {
  const tab = (value: "new" | "top", label: string) => (
    <Link
      href={value === "new" ? "/" : "/?sort=top"}
      aria-current={sort === value ? "page" : undefined}
      className={`rounded-md px-3 py-1 text-sm font-semibold ${sort === value ? "bg-raised text-fg" : "text-muted hover:text-fg"}`}
    >
      {label}
    </Link>
  );
  return (
    <div className="flex gap-1 rounded-lg border border-line p-1">
      {tab("new", "New")}
      {tab("top", "Top")}
    </div>
  );
}

function HowItWorks() {
  const steps = [
    ["Players write", "Reviews, patch takes, news and opinion, each with its disclosures."],
    ["AI checks the facts", "Every claim is checked against Steam data, patch notes, player reviews or the web."],
    ["Notes cite sources", "A note is kept only if its quote is found word for word in its source."],
  ];
  return (
    <div className="card p-5">
      <h2 className="kicker mb-4">How it works</h2>
      <ol className="space-y-4">
        {steps.map(([title, text], i) => (
          <li key={title} className="flex gap-3">
            <span className="flex h-6 w-6 shrink-0 items-center justify-center rounded-full bg-accent-strong font-display text-sm font-bold text-white">
              {i + 1}
            </span>
            <span>
              <span className="block text-sm font-semibold">{title}</span>
              <span className="text-sm text-muted">{text}</span>
            </span>
          </li>
        ))}
      </ol>
      <Link href="/write" className="btn btn-primary mt-5 w-full">
        Write a piece
      </Link>
    </div>
  );
}

/** The front page before anything is published: what the site is, and the games. */
function Welcome({ games }: { games: GameSummary[] }) {
  const backdrop = [...games].sort((a, b) => b.pieces - a.pieces)[0];
  return (
    <>
      <section className="relative overflow-hidden rounded-2xl border border-line bg-surface">
        {backdrop && <Cover src={art.hero(backdrop.appid)} sizes="(min-width: 1152px) 1152px, 100vw" priority />}
        <div className="absolute inset-0 bg-gradient-to-r from-bg via-bg/85 to-bg/30" />
        <div className="absolute inset-0 bg-gradient-to-t from-bg/90 to-transparent" />
        <div className="relative max-w-2xl px-6 py-16 md:px-12 md:py-24">
          <p className="kicker">Written by players · checked against sources</p>
          <h1 className="mt-3 font-display text-5xl font-extrabold uppercase leading-[0.92] tracking-tight md:text-7xl">
            Reviews, patch takes and news from people who play.
          </h1>
          <p className="mt-5 max-w-xl text-lg leading-relaxed text-fg/80">
            Every published piece gets AI fact notes that cite their sources, and every writer
            says whether they got the game free, were sponsored or use affiliate links.
          </p>
          <div className="mt-8 flex flex-wrap gap-3">
            <Link href="/write" className="btn btn-primary btn-lg">
              Write the first piece
            </Link>
            <Link href="/games" className="btn btn-ghost btn-lg">
              Browse games
            </Link>
          </div>
        </div>
      </section>
      <section className="mt-14">
        <SectionHead title="Games">
          <Link href="/games" className="text-sm font-semibold text-accent hover:underline">
            All {games.length} games →
          </Link>
        </SectionHead>
        <div className="grid grid-cols-2 gap-4 sm:grid-cols-3 lg:grid-cols-4">
          {games.slice(0, 8).map((g) => (
            <GameCard key={g.appid} game={g} />
          ))}
        </div>
      </section>
    </>
  );
}

async function Front({ searchParams }: { searchParams: PageProps<"/">["searchParams"] }) {
  const sort = (await searchParams).sort === "top" ? "top" : "new";
  const [pieces, games] = await Promise.all([
    api<PieceSummary[]>(`/feed?sort=${sort}&limit=30`),
    api<GameSummary[]>("/games"),
  ]);
  if (pieces.length === 0 && sort === "new") return <Welcome games={games} />;

  const [lead, ...rest] = pieces;
  const talkedAbout = [...games].sort((a, b) => b.pieces - a.pieces).slice(0, 6);
  return (
    <>
      {lead && <LeadStory piece={lead} />}
      <div className="mt-12 grid gap-10 lg:grid-cols-[1fr_300px]">
        <section>
          <SectionHead title={sort === "top" ? "Top pieces" : "Latest"}>
            <SortTabs sort={sort} />
          </SectionHead>
          {rest.length === 0 ? (
            <p className="card p-6 text-muted">
              {lead ? "More pieces will show up here." : "Nothing here yet."}{" "}
              <Link href="/write" className="font-semibold text-accent hover:underline">
                Write one.
              </Link>
            </p>
          ) : (
            <div className="grid gap-6 sm:grid-cols-2">
              {rest.map((p) => (
                <PieceCard key={p.id} piece={p} />
              ))}
            </div>
          )}
        </section>
        <aside className="space-y-6">
          <HowItWorks />
          <div className="card p-4">
            <div className="mb-2 flex items-center justify-between px-1.5">
              <h2 className="kicker">Games</h2>
              <Link href="/games" className="text-xs font-semibold text-muted hover:text-fg">
                All →
              </Link>
            </div>
            <div className="space-y-0.5">
              {talkedAbout.map((g) => (
                <GameRow key={g.appid} game={g} />
              ))}
            </div>
          </div>
        </aside>
      </div>
    </>
  );
}

export default function Home(props: PageProps<"/">) {
  return (
    <Suspense fallback={<Loading label="Loading the feed…" />}>
      <Front searchParams={props.searchParams} />
    </Suspense>
  );
}
