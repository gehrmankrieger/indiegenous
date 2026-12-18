"use client";

import { useActionState } from "react";

import { saveSettings, type FormState } from "@/app/actions";

export function SettingsForm({ editorOn, industry }: { editorOn: boolean; industry: string | null }) {
  const [state, save, saving] = useActionState<FormState, FormData>(saveSettings, { error: null });
  return (
    <form action={save} className="space-y-6">
      <label className="flex items-start gap-3">
        <input type="checkbox" name="editor_on" defaultChecked={editorOn} className="mt-1 h-4 w-4" />
        <span>
          <span className="block font-semibold">AI editor on while I write</span>
          <span className="text-sm text-muted">
            Suggestions only; fact notes run on every published piece either way.
          </span>
        </span>
      </label>
      <label className="block">
        <span className="block font-semibold">Industry affiliation</span>
        <span className="text-sm text-muted">
          If you work for or are paid by a developer, publisher, or PR or marketing firm. Shown as
          “industry: …” on your profile and pieces.
        </span>
        <input
          name="industry"
          defaultValue={industry ?? ""}
          maxLength={120}
          placeholder="Company name, or leave empty"
          className="field"
        />
      </label>
      {state.error && <p className="text-sm text-skip">{state.error}</p>}
      <button type="submit" disabled={saving} className="btn btn-primary">
        {saving ? "Saving…" : "Save"}
      </button>
    </form>
  );
}
