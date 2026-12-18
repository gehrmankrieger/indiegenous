import type { Month } from "@/lib/api";

const SHOWN = 24; // months
const FEW = 30; // fewer reviews than this in a month: drawn faint

/** Share of recommendations per month (Steam's counts, all languages), with patch months
 *  marked. Plain counting, no AI. */
export function OpinionChart({ months }: { months: Month[] }) {
  const shown = months.slice(-SHOWN);
  if (shown.length === 0) return null;
  return (
    <figure>
      <div className="flex h-40 items-end gap-[3px]" role="img" aria-label="Positive share of Steam reviews per month">
        {shown.map((m) => {
          const total = m.up + m.down;
          const share = total ? Math.round((100 * m.up) / total) : 0;
          const patches = m.patches.map((p) => p.title).join("; ");
          return (
            <div key={m.month} className="flex h-full flex-1 flex-col justify-end" title={
              `${m.month}: ${share}% positive of ${total.toLocaleString("en-US")} reviews` +
              (patches ? `\nPatches: ${patches}` : "")}>
              {m.patches.length > 0 && <div className="mx-auto mb-0.5 h-1.5 w-1.5 rounded-full bg-amber-500" />}
              <div
                className={`w-full rounded-t ${share >= 70 ? "bg-buy" : share >= 40 ? "bg-wait" : "bg-skip"} ${total < FEW ? "opacity-30" : ""}`}
                style={{ height: `${Math.max(share, 2)}%` }}
              />
            </div>
          );
        })}
      </div>
      <figcaption className="mt-2 flex justify-between gap-4 text-xs text-muted">
        <span>{shown[0].month}</span>
        <span>positive share by month · dot = a patch that month · hover for numbers</span>
        <span>{shown[shown.length - 1].month}</span>
      </figcaption>
    </figure>
  );
}
