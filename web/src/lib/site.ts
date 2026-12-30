export const SITE_NAME = process.env.NEXT_PUBLIC_SITE_NAME ?? "Indiegenous";

export function day(iso: string | null | undefined): string {
  return iso ? new Date(iso).toISOString().slice(0, 10) : "";
}

export const PIECES_PER_PAGE = 20;

export const KIND_LABELS = {
  review: "Review",
  patch: "Patch take",
  news: "News",
  opinion: "Opinion",
} as const;

export const VERDICT_LABELS = { buy: "Buy", wait: "Wait for a sale", skip: "Skip" } as const;

// Game art from Steam's image servers, by app id. Every game on Steam has these files.
const STEAM_ART = "https://shared.akamai.steamstatic.com/store_item_assets/steam/apps";
export const art = {
  /** 460 × 215 */
  header: (appid: number) => `${STEAM_ART}/${appid}/header.jpg`,
  /** 616 × 353 */
  capsule: (appid: number) => `${STEAM_ART}/${appid}/capsule_616x353.jpg`,
  /** 3840 × 1240, no logo or text on it */
  hero: (appid: number) => `${STEAM_ART}/${appid}/library_hero.jpg`,
};

/** Steam's review score, from text like "Very Positive, 437,538 reviews, 89% positive". */
export type Score = { label: string; reviews: string | null; percent: number | null };

export function parseScore(text: string | null | undefined): Score | null {
  if (!text) return null;
  const [label, reviews] = text.split(", ");
  const percent = text.match(/(\d+)% positive/);
  return { label, reviews: reviews ?? null, percent: percent ? Number(percent[1]) : null };
}

/** The all-languages score from a game summary's review score passage. */
export function summaryScore(passage: string | null | undefined): Score | null {
  const line = passage?.split("\n").find((l) => l.startsWith("All languages: "));
  return parseScore(line?.slice("All languages: ".length));
}

/** Newest release year first, then most pieces, then newest release. Unreleased games go last. */
export function newestFirst<G extends { pieces: number; released?: string | null }>(games: G[]): G[] {
  const date = (g: G) => g.released ?? "";
  const newer = (a: string, b: string) => (a === b ? 0 : a < b ? 1 : -1);
  return [...games].sort(
    (a, b) =>
      newer(date(a).slice(0, 4), date(b).slice(0, 4)) ||
      b.pieces - a.pieces ||
      newer(date(a), date(b)),
  );
}

/** Steam's own bands: 80% and up positive, 70% mostly positive, 40% mixed, below that negative. */
export function scoreTone(percent: number | null): string {
  if (percent === null) return "bg-raised text-muted";
  if (percent >= 80) return "bg-buy/15 text-buy";
  if (percent >= 70) return "bg-lime-400/15 text-lime-300";
  if (percent >= 40) return "bg-wait/15 text-wait";
  return "bg-skip/15 text-skip";
}

export const VERDICT_TONES = {
  buy: "bg-buy text-black",
  wait: "bg-wait text-black",
  skip: "bg-skip text-white",
} as const;
