"use client";

import { signIn } from "next-auth/react";
import { useState } from "react";

/** The local test sign-in (DEV_LOGIN=1, never in production builds). */
export function DevSignIn({ next }: { next: string }) {
  const [name, setName] = useState("");
  return (
    <form
      className="mt-8 border-t border-black/10 pt-4 dark:border-white/15"
      onSubmit={(event) => {
        event.preventDefault();
        if (name.trim()) signIn("dev", { name: name.trim(), callbackUrl: next });
      }}
    >
      <p className="mb-2 text-sm font-semibold">Local test account (development only)</p>
      <input
        value={name}
        onChange={(event) => setName(event.target.value)}
        placeholder="Any name"
        className="mr-2 rounded border border-black/20 px-2 py-1 dark:border-white/25"
        aria-label="Test account name"
      />
      <button type="submit" className="rounded border px-3 py-1">
        Sign in
      </button>
    </form>
  );
}
