"use client";

import { startTransition, useActionState, useState, useTransition } from "react";

import { deleteReply, replyToNote, type FormState } from "@/app/actions";
import type { Note } from "@/lib/api";
import { day } from "@/lib/site";

/** The writer's reply under a fact note, and the form to write one on their own piece. */
export function NoteReply({ note, canReply }: { note: Note; canReply: boolean }) {
  const [open, setOpen] = useState(false);
  const [state, save, saving] = useActionState<FormState, FormData>(async (prev, form) => {
    const out = await replyToNote(note.id, prev, form);
    if (!out.error) setOpen(false);
    return out;
  }, { error: null });
  const [removing, remove] = useTransition();
  const [removeError, setRemoveError] = useState<string | null>(null);

  if (open) {
    return (
      <form
        onSubmit={(event) => {
          event.preventDefault();
          const form = new FormData(event.currentTarget);
          startTransition(() => save(form));
        }}
        className="mt-3 space-y-3 border-t border-wait/30 pt-3"
      >
        <label className="block">
          Your reply
          <textarea name="text" rows={3} defaultValue={note.reply ?? ""} className="field" required maxLength={1000} />
        </label>
        <label className="block">
          Your source (optional)
          <input name="url" type="url" defaultValue={note.reply_url ?? ""} className="field" placeholder="https://…" />
        </label>
        {state.error && <p className="text-skip">{state.error}</p>}
        <div className="flex gap-2">
          <button type="submit" disabled={saving} className="btn btn-primary">
            {saving ? "Saving…" : "Save reply"}
          </button>
          <button type="button" onClick={() => setOpen(false)} className="btn btn-ghost">
            Cancel
          </button>
        </div>
      </form>
    );
  }
  return (
    <>
      {note.reply && (
        <div className="mt-3 border-t border-wait/30 pt-3">
          <span className="kicker mr-2">Writer&apos;s reply</span>
          <span className="whitespace-pre-line">{note.reply}</span>{" "}
          {note.reply_url && (
            <a href={note.reply_url} className="whitespace-nowrap font-semibold text-accent hover:underline" rel="nofollow ugc noopener" target="_blank">
              writer&apos;s source ↗
            </a>
          )}
          {note.replied_at && <span className="ml-2 text-xs text-muted">{day(note.replied_at)}</span>}
        </div>
      )}
      {canReply && (
        <div className="mt-2 flex gap-4 text-xs font-semibold">
          <button type="button" onClick={() => setOpen(true)} className="text-accent hover:underline">
            {note.reply ? "Edit reply" : "Reply to this note"}
          </button>
          {note.reply && (
            <button
              type="button"
              disabled={removing}
              onClick={() => remove(async () => setRemoveError((await deleteReply(note.id)).error))}
              className="text-muted hover:underline"
            >
              {removing ? "Removing…" : "Remove reply"}
            </button>
          )}
          {removeError && <span className="text-skip">{removeError}</span>}
        </div>
      )}
    </>
  );
}
