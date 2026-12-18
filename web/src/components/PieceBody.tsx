import type { Note } from "@/lib/api";

type Paragraph = { start: number; text: string };

function paragraphs(body: string): Paragraph[] {
  const out: Paragraph[] = [];
  const re = /[^\n]+(?:\n(?!\s*\n)[^\n]+)*/g; // runs of lines without a blank line between
  for (let m = re.exec(body); m; m = re.exec(body)) out.push({ start: m.index, text: m[0] });
  return out;
}

/** The writer's text, unchanged, with each fact note under the paragraph its claim is in
 *  and the claim itself highlighted. */
export function PieceBody({ body, notes }: { body: string; notes: Note[] }) {
  return (
    <div className="space-y-4 leading-relaxed">
      {paragraphs(body).map((p) => {
        const end = p.start + p.text.length;
        const mine = notes
          .filter((n) => n.start >= p.start && n.start < end)
          .sort((a, b) => a.start - b.start);
        const parts: React.ReactNode[] = [];
        let at = 0;
        mine.forEach((n, i) => {
          const from = n.start - p.start;
          const to = Math.min(from + n.claim.length, p.text.length);
          if (from < at) return; // overlapping claims: highlight the first only
          parts.push(p.text.slice(at, from));
          parts.push(
            <mark key={i} className="rounded bg-amber-300/40 px-0.5 text-inherit">
              {p.text.slice(from, to)}
            </mark>,
          );
          at = to;
        });
        parts.push(p.text.slice(at));
        return (
          <div key={p.start}>
            <p className="whitespace-pre-line">{parts}</p>
            {mine.map((n) => (
              <aside
                key={`note-${n.start}`}
                className="mt-2 rounded border-l-4 border-amber-500 bg-amber-500/10 px-3 py-2 text-sm"
              >
                <span className="font-semibold">Fact note: </span>
                {n.text}{" "}
                {n.url && (
                  <a href={n.url} className="underline" rel="nofollow noopener" target="_blank">
                    source
                  </a>
                )}
              </aside>
            ))}
          </div>
        );
      })}
    </div>
  );
}
