"use client";

import { startTransition, useActionState, useState, useTransition } from "react";

import { editPiece, finishEditor, publishPiece, startEditor, type FormState } from "@/app/actions";
import type { EditorPause, GameSummary, Piece } from "@/lib/api";

const input = "field";
const MIN_BODY = 100;

function YesNo({ name, question, answer }: { name: string; question: string; answer?: boolean }) {
  return (
    <fieldset className="text-sm">
      <legend className="mb-1">{question}</legend>
      <label className="mr-5">
        <input type="radio" name={name} value="yes" defaultChecked={answer === true} required /> Yes
      </label>
      <label>
        <input type="radio" name={name} value="no" defaultChecked={answer === false} /> No
      </label>
    </fieldset>
  );
}

export function WriteForm(props: {
  games: GameSummary[];
  initialGame?: number;
  editorOn: boolean;
  editorLeft: number;
  mayPublish: boolean;
  piece?: Piece; // set when editing a published piece
}) {
  const old = props.piece;
  const [state, publish, publishing] = useActionState<FormState, FormData>(
    old ? editPiece.bind(null, old.id) : publishPiece,
    { error: null },
  );
  const [kind, setKind] = useState<string>(old?.kind ?? "review");
  const [appid, setAppid] = useState(
    String(old?.appid ?? props.initialGame ?? props.games[0]?.appid ?? ""),
  );
  const [title, setTitle] = useState(old?.title ?? "");
  const [body, setBody] = useState(old?.body ?? "");
  const [pause, setPause] = useState<EditorPause | null>(null);
  const [askedFor, setAskedFor] = useState("");
  const [chosen, setChosen] = useState<Set<string>>(new Set());
  const [editorError, setEditorError] = useState<string | null>(null);
  const [busy, start] = useTransition();

  const ask = () =>
    start(async () => {
      setEditorError(null);
      const out = await startEditor(Number(appid), body);
      if (!out.ok) return setEditorError(out.error);
      setPause(out.pause);
      setAskedFor(body);
      setChosen(new Set());
    });

  const apply = () =>
    start(async () => {
      if (!pause) return;
      const out = await finishEditor(pause.session, [...chosen]);
      if (!out.ok) return setEditorError(out.error);
      setBody(out.revised);
      setPause(null);
    });

  const toggle = (id: string) =>
    setChosen((old) => {
      const next = new Set(old);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });

  const changedSince = pause !== null && body !== askedFor;

  return (
    // onSubmit, not action: React empties a form after its action, which would lose the
    // answers when the server refuses the piece.
    <form
      onSubmit={(event) => {
        event.preventDefault();
        const form = new FormData(event.currentTarget);
        startTransition(() => publish(form));
      }}
      className="space-y-5"
    >
      {!props.mayPublish && (
        <p className="rounded-lg border border-wait/30 bg-wait/10 p-3 text-sm">
          New writers publish one piece a day for their first 30 days. You can write now and
          publish tomorrow.
        </p>
      )}
      {old && (
        <>
          <input type="hidden" name="appid" value={appid} />
          <input type="hidden" name="kind" value={kind} />
        </>
      )}
      {!old && <div className="grid gap-3 sm:grid-cols-2">
        <label className="text-sm">
          Game
          <select name="appid" value={appid} onChange={(e) => setAppid(e.target.value)} className={input}>
            {props.games.map((g) => (
              <option key={g.appid} value={g.appid}>
                {g.name}
              </option>
            ))}
          </select>
        </label>
        <label className="text-sm">
          Kind
          <select name="kind" value={kind} onChange={(e) => setKind(e.target.value)} className={input}>
            <option value="review">Review</option>
            <option value="patch">Patch take</option>
            <option value="news">News report</option>
            <option value="opinion">Opinion or feature</option>
          </select>
        </label>
      </div>}

      {kind === "review" && (
        <div className="grid gap-3 sm:grid-cols-3">
          <label className="text-sm">
            Verdict
            <select name="verdict" defaultValue={old?.verdict ?? "buy"} className={input} required>
              <option value="buy">Buy</option>
              <option value="wait">Wait for a sale</option>
              <option value="skip">Skip</option>
            </select>
          </label>
          <label className="text-sm">
            Platform
            <input name="platform" defaultValue={old?.platform ?? ""} className={input} placeholder="PC, Steam Deck…" required />
          </label>
          <label className="text-sm">
            Version or patch played
            <input name="version_played" defaultValue={old?.version_played ?? ""} className={input} placeholder="1.0.2" required />
          </label>
        </div>
      )}
      {kind === "patch" && (
        <label className="block text-sm">
          Link to the patch notes
          <input name="patch_url" defaultValue={old?.patch_url ?? ""} type="url" className={input} placeholder="https://store.steampowered.com/news/…" required />
        </label>
      )}
      {kind === "news" && (
        <>
          <label className="block text-sm">
            Source links (one per line)
            <textarea name="source_urls" defaultValue={old?.source_urls.join("\n") ?? ""} rows={2} className={input} required />
          </label>
          <label className="text-sm">
            <input type="checkbox" name="rumor" defaultChecked={old?.rumor} /> This is a rumor
          </label>
        </>
      )}

      <label className="block text-sm">
        Title
        <input name="title" value={title} onChange={(e) => setTitle(e.target.value)} className={input} required minLength={3} maxLength={200} />
      </label>
      <label className="block text-sm">
        Your piece
        <textarea name="body" value={body} onChange={(e) => setBody(e.target.value)} rows={16} className={`${input} font-[inherit] leading-relaxed`} required minLength={MIN_BODY} />
      </label>

      <section className="card p-5">
        <div className="flex flex-wrap items-center gap-3">
          <strong className="kicker">AI editor</strong>
          {props.editorOn ? (
            <>
              <button type="button" onClick={ask} disabled={busy || body.length < MIN_BODY} className="btn btn-primary">
                {busy && !pause ? "Reading…" : "Get suggestions"}
              </button>
              <span className="text-xs text-muted">
                {props.editorLeft} left today. It suggests; nothing changes unless you tick it.
              </span>
            </>
          ) : (
            <span className="text-sm text-muted">Off (turn it on in Settings). Fact notes still run when you publish.</span>
          )}
        </div>
        {editorError && <p className="mt-2 text-sm text-skip">{editorError}</p>}
        {pause && (
          <div className="mt-4 space-y-3 text-sm">
            {pause.error && <p className="text-skip">Suggestions failed: {pause.error}</p>}
            {pause.flags.filter((f) => f.note).map((f) => (
              <p key={f.claim} className="rounded border-l-4 border-amber-500 bg-amber-500/10 px-2 py-1">
                “{f.claim}”: {f.note}{" "}
                {f.url && <a href={f.url} className="underline" target="_blank" rel="noopener">source</a>}
              </p>
            ))}
            {pause.disclosures.map((d) => (
              <p key={d.topic} className="rounded bg-sky-500/10 px-2 py-1">
                You mention “{d.found}”. {d.question}
              </p>
            ))}
            {pause.edits.length === 0 ? (
              <p className="text-muted">No edits suggested.</p>
            ) : (
              <ul className="space-y-2">
                {pause.edits.map((e) => (
                  <li key={e.id}>
                    <label className="flex gap-2">
                      <input type="checkbox" checked={chosen.has(e.id)} onChange={() => toggle(e.id)} />
                      <span>
                        <span className="opacity-60">{e.kind}:</span>{" "}
                        <del className="opacity-70">{e.original}</del> → <ins className="no-underline font-medium">{e.replacement}</ins>
                        <span className="block text-xs opacity-60">{e.why}</span>
                      </span>
                    </label>
                  </li>
                ))}
              </ul>
            )}
            {pause.headlines.length > 0 && (
              <div>
                Headline ideas:{" "}
                {pause.headlines.map((h) => (
                  <button key={h} type="button" onClick={() => setTitle(h)} className="btn btn-ghost mr-2 mt-1 px-2.5 py-1 text-xs">
                    {h}
                  </button>
                ))}
              </div>
            )}
            {pause.tags.length > 0 && <p className="text-muted">Tags: {pause.tags.join(", ")}</p>}
            {changedSince ? (
              <p className="text-wait">
                Your text changed since these suggestions. Ask again to apply edits.
              </p>
            ) : (
              <button type="button" onClick={apply} disabled={busy} className="btn btn-ghost">
                {chosen.size ? `Apply ${chosen.size} chosen edit${chosen.size === 1 ? "" : "s"}` : "Done, apply none"}
              </button>
            )}
          </div>
        )}
      </section>

      <section className="card space-y-4 p-5">
        <strong className="kicker">Disclosure (shown on your piece)</strong>
        <YesNo name="got_free" question="Did you get the game free (a review key)?" answer={old?.got_free} />
        <YesNo name="sponsored" question="Were you paid or sponsored for this piece?" answer={old?.sponsored} />
        <YesNo name="affiliate" question="Does the piece contain affiliate links?" answer={old?.affiliate} />
        <label className="block text-sm">
          <input type="checkbox" name="ai_drafted" defaultChecked={old?.ai_drafted} /> AI drafted some of this text (the piece gets an
          “AI-drafted” label)
        </label>
      </section>

      {state.error && <p className="text-sm text-skip">{state.error}</p>}
      <button type="submit" disabled={publishing || !props.mayPublish} className="btn btn-primary btn-lg">
        {old ? (publishing ? "Saving…" : "Save changes") : publishing ? "Publishing…" : "Publish"}
      </button>
      <p className="text-xs text-muted">
        {old
          ? "The piece will show the day it was edited. If the text changes, it is fact-checked again; your replies stay on notes about the same claim and source."
          : "Every published piece gets AI fact notes from cited sources."}
      </p>
    </form>
  );
}
