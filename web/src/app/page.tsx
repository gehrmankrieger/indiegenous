import Link from "next/link";
import { Suspense } from "react";

import { Cover } from "@/components/Art";
import { GameCard } from "@/components/GameCard";
import { Loading, SectionHead } from "@/components/Loading";
import { LeadStory } from "@/components/PieceCard";
import { PieceGrid } from "@/components/PieceGrid";
import { ReleaseCard } from "@/components/ReleaseCard";
import { api, type GameSummary, type PieceSummary } from "@/lib/api";
import { art, comingSoon, newestFirst, newReleases, PIECES_PER_PAGE } from "@/lib/site";

function SortTabs({ sort }: { sort: "new" | "top" }) {
  const tab = (value: "new" | "top", label: string) => (
    <Link
      href={value === "top" ? "/" : "/?sort=new"}
      aria-current={sort === value ? "page" : undefined}
      className={`rounded-md px-3 py-1 text-sm font-semibold ${sort === value ? "bg-raised text-fg" : "text-muted hover:text-fg"}`}
    >
      {label}
    </Link>
  );
  return (
    <div className="flex gap-1 rounded-lg border border-line p-1">
      {tab("top", "Top")}
      {tab("new", "New")}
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

function AllGames({ count }: { count: number }) {
  return (
    <Link href="/games" className="text-sm font-semibold text-accent hover:underline">
      All {count} games →
    </Link>
  );
}

/** New releases and upcoming games, each with its pieces. Before the first refresh has chosen
 *  them: the newest games we have. */
function GameSections({ games }: { games: GameSummary[] }) {
  const sections = [
    { title: "New releases", note: "Steam's best sellers from the past 12 months, picked every Monday.", list: newReleases(games) },
    { title: "Coming soon", note: "Steam's most wishlisted games due in the next 3 months, picked every Monday.", list: comingSoon(games) },
  ].filter((s) => s.list.length > 0);
  if (sections.length === 0) {
    return (
      <section className="mt-14">
        <SectionHead title="Games">
          <AllGames count={games.length} />
        </SectionHead>
        <div className="grid grid-cols-2 gap-4 sm:grid-cols-3 lg:grid-cols-4">
          {newestFirst(games).slice(0, 8).map((g) => (
            <GameCard key={g.appid} game={g} />
          ))}
        </div>
      </section>
    );
  }
  return sections.map(({ title, note, list }) => (
    <section key={title} className="mt-14">
      <SectionHead title={title}>
        <AllGames count={games.length} />
      </SectionHead>
      <p className="-mt-2 mb-5 text-sm text-muted">{note}</p>
      <div className="grid items-start gap-5 lg:grid-cols-2">
        {list.map((g) => (
          <ReleaseCard key={g.appid} game={g} />
        ))}
      </div>
    </section>
  ));
}

/** The front page before anything is published: what the site is, and the games. */
function Welcome({ games }: { games: GameSummary[] }) {
  const backdrop = [...games].sort((a, b) => b.pieces - a.pieces)[0];
  return (
    <>
      <section className="relative overflow-hidden rounded-2xl border border-line bg-surface">
        {backdrop && <Cover src={art.hero(backdrop)} sizes="(min-width: 1152px) 1152px, 100vw" priority />}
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
      <GameSections games={games} />
    </>
  );
}

async function Front({ searchParams }: { searchParams: PageProps<"/">["searchParams"] }) {
  const sort = (await searchParams).sort === "new" ? "new" : "top";
  const [found, games] = await Promise.all([
    api<PieceSummary[]>(`/feed?sort=${sort}&limit=${PIECES_PER_PAGE + 1}`),
    api<GameSummary[]>("/games"),
  ]);
  if (found.length === 0) return <Welcome games={games} />;

  const [lead, ...rest] = found.slice(0, PIECES_PER_PAGE);
  return (
    <>
      <LeadStory piece={lead} />
      <div className="mt-12 grid gap-10 lg:grid-cols-[1fr_300px]">
        <section>
          <SectionHead title={sort === "top" ? "Top pieces" : "Latest"}>
            <SortTabs sort={sort} />
          </SectionHead>
          {rest.length === 0 ? (
            <p className="card p-6 text-muted">
              More pieces will show up here.{" "}
              <Link href="/write" className="font-semibold text-accent hover:underline">
                Write one.
              </Link>
            </p>
          ) : (
            <PieceGrid
              key={sort}
              pieces={rest}
              query={{ sort }}
              start={PIECES_PER_PAGE}
              more={found.length > PIECES_PER_PAGE}
            />
          )}
        </section>
        <aside>
          <HowItWorks />
        </aside>
      </div>
      <GameSections games={games} />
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
