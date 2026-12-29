import { NoteReply } from "@/components/NoteReply";
import type { Note } from "@/lib/api";

type Paragraph = { start: number; text: string };

function paragraphs(body: string): Paragraph[] {
  const out: Paragraph[] = [];
  const re = /[^\n]+(?:\n(?!\s*\n)[^\n]+)*/g; // runs of lines without a blank line between
  for (let m = re.exec(body); m; m = re.exec(body)) out.push({ start: m.index, text: m[0] });
  return out;
}

/** The writer's text, unchanged, with each fact note under the paragraph its claim is in
 *  and the claim itself highlighted. ``mine``: the reader wrote it, and can reply to notes. */
export function PieceBody({ body, notes, mine: own }: { body: string; notes: Note[]; mine: boolean }) {
  return (
    <div className="space-y-5 leading-[1.8]">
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
            <mark key={i} className="rounded bg-wait/20 px-0.5 text-inherit underline decoration-wait/70 decoration-2 underline-offset-4">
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
                key={`note-${n.id}`}
                className="mt-3 rounded-r-lg border-l-4 border-wait bg-wait/10 px-4 py-3 text-sm leading-relaxed"
              >
                <span className="kicker mr-2 text-wait">Fact note</span>
                {n.text}{" "}
                {n.url && (
                  <a href={n.url} className="whitespace-nowrap font-semibold text-wait hover:underline" rel="nofollow noopener" target="_blank">
                    source ↗
                  </a>
                )}
                <NoteReply note={n} canReply={own} />
              </aside>
            ))}
          </div>
        );
      })}
    </div>
  );
}
