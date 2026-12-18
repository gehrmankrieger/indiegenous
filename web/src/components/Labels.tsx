import type { PieceSummary } from "@/lib/api";
import { KIND_LABELS, VERDICT_LABELS } from "@/lib/site";

const tag = "rounded px-1.5 py-0.5 text-xs font-medium";

export function Labels({ piece }: { piece: PieceSummary }) {
  return (
    <span className="flex flex-wrap gap-1.5">
      <span className={`${tag} bg-black/5 dark:bg-white/10`}>{KIND_LABELS[piece.kind]}</span>
      {piece.verdict && (
        <span className={`${tag} bg-emerald-600/15`}>{VERDICT_LABELS[piece.verdict]}</span>
      )}
      {piece.rumor && <span className={`${tag} bg-amber-500/20`}>Rumor</span>}
      {piece.ai_drafted && <span className={`${tag} bg-sky-500/20`}>AI-drafted</span>}
      {piece.author_industry && (
        <span className={`${tag} bg-fuchsia-500/20`}>industry: {piece.author_industry}</span>
      )}
    </span>
  );
}

/** The disclosure lines, shown on every piece whatever the answers. */
export function Disclosures({ piece }: { piece: PieceSummary }) {
  const line = (yes: boolean, ifYes: string, ifNo: string) => (yes ? ifYes : ifNo);
  return (
    <ul className="space-y-0.5 text-sm opacity-80">
      <li>{line(piece.got_free, "Got the game free (a review key).", "Paid for the game or didn't get it free.")}</li>
      <li>{line(piece.sponsored, "Paid or sponsored for this piece.", "Not paid or sponsored for this piece.")}</li>
      <li>{line(piece.affiliate, "Contains affiliate links.", "No affiliate links.")}</li>
    </ul>
  );
}
