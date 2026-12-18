"use client";

import { signIn } from "next-auth/react";
import { useState } from "react";

/** The local test sign-in (DEV_LOGIN=1, never in production builds). */
export function DevSignIn({ next }: { next: string }) {
  const [name, setName] = useState("");
  return (
    <form
      className="mt-8 border-t border-line pt-5"
      onSubmit={(event) => {
        event.preventDefault();
        if (name.trim()) signIn("dev", { name: name.trim(), callbackUrl: next });
      }}
    >
      <p className="mb-2 text-sm font-semibold text-muted">Local test account (development only)</p>
      <input
        value={name}
        onChange={(event) => setName(event.target.value)}
        placeholder="Any name"
        className="field mb-3"
        aria-label="Test account name"
      />
      <button type="submit" className="btn btn-ghost">
        Sign in
      </button>
    </form>
  );
}
