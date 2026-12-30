import type { PieceSummary } from "@/lib/api";
import { KIND_LABELS, VERDICT_LABELS, VERDICT_TONES } from "@/lib/site";

export function KindChip({ kind }: { kind: PieceSummary["kind"] }) {
  // Not the accent: crimson next to the red "Skip" verdict would read as one.
  return <span className="chip bg-fg text-bg">{KIND_LABELS[kind]}</span>;
}

export function VerdictChip({ verdict }: { verdict: NonNullable<PieceSummary["verdict"]> }) {
  return <span className={`chip ${VERDICT_TONES[verdict]}`}>{VERDICT_LABELS[verdict]}</span>;
}

/** Labels a reader should see before reading: what the writer got, rumor, AI-drafted, the
 *  writer's industry tie. */
export function Labels({ piece }: { piece: PieceSummary }) {
  const got = [
    piece.sponsored && "Sponsored",
    piece.got_free && "Free copy",
    piece.affiliate && "Affiliate links",
  ].filter((label) => label !== false);
  if (!got.length && !piece.rumor && !piece.ai_drafted && !piece.author_industry) return null;
  return (
    <span className="flex flex-wrap gap-1.5">
      {got.map((label) => (
        <span key={label} className="chip bg-wait text-black">
          {label}
        </span>
      ))}
      {piece.rumor && <span className="chip bg-wait/15 text-wait">Rumor</span>}
      {piece.ai_drafted && <span className="chip bg-sky-400/15 text-sky-300">AI-drafted</span>}
      {piece.author_industry && (
        <span className="chip bg-teal-400/15 normal-case tracking-normal text-teal-300">
          industry: {piece.author_industry}
        </span>
      )}
    </span>
  );
}

/** The disclosure lines, shown on every piece whatever the answers. */
export function Disclosures({ piece }: { piece: PieceSummary }) {
  const rows: [boolean, string, string][] = [
    [piece.got_free, "Got the game free (a review key).", "Paid for the game or didn't get it free."],
    [piece.sponsored, "Paid or sponsored for this piece.", "Not paid or sponsored for this piece."],
    [piece.affiliate, "Contains affiliate links.", "No affiliate links."],
  ];
  return (
    <ul className="space-y-2 text-sm">
      {rows.map(([yes, ifYes, ifNo]) => (
        <li key={ifNo} className="flex items-start gap-2.5">
          <span
            aria-hidden
            className={`mt-0.5 inline-flex h-4 w-4 shrink-0 items-center justify-center rounded-full text-[10px] font-bold ${yes ? "bg-wait text-black" : "bg-raised text-muted"}`}
          >
            {yes ? "!" : "–"}
          </span>
          <span className={yes ? "text-fg" : "text-muted"}>{yes ? ifYes : ifNo}</span>
        </li>
      ))}
    </ul>
  );
}
