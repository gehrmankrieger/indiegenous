"use client";

import { useActionState } from "react";

import { saveSettings, type FormState } from "@/app/actions";

export function SettingsForm({ editorOn, industry }: { editorOn: boolean; industry: string | null }) {
  const [state, save, saving] = useActionState<FormState, FormData>(saveSettings, { error: null });
  return (
    <form action={save} className="space-y-4">
      <label className="block">
        <input type="checkbox" name="editor_on" defaultChecked={editorOn} /> AI editor on while I
        write (suggestions only; fact notes run on every published piece either way)
      </label>
      <label className="block text-sm">
        Industry affiliation, if you work for or are paid by a developer, publisher, or PR or
        marketing firm (shown as “industry: …” on your profile and pieces)
        <input
          name="industry"
          defaultValue={industry ?? ""}
          maxLength={120}
          placeholder="Company name, or leave empty"
          className="mt-1 w-full rounded border border-black/20 bg-transparent px-2 py-1.5 dark:border-white/25"
        />
      </label>
      {state.error && <p className="text-sm text-red-600">{state.error}</p>}
      <button type="submit" disabled={saving} className="rounded bg-black px-4 py-2 text-white disabled:opacity-40 dark:bg-white dark:text-black">
        {saving ? "Saving…" : "Save"}
      </button>
    </form>
  );
}
