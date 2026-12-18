"use client";

import { signIn } from "next-auth/react";
import { useEffect, useRef } from "react";

import { safeNext } from "@/lib/steam";

/** Steam sends the reader back here; hand what it sent to the server, which checks it with
 *  Steam. Steam confirms an assertion only once, so this must run exactly once (the ref
 *  guards against React running effects twice in development). */
export function SteamReturn() {
  const started = useRef(false);
  useEffect(() => {
    if (started.current) return;
    started.current = true;
    const params = new URLSearchParams(window.location.search);
    signIn("steam", { assertion: params.toString(), callbackUrl: safeNext(params.get("next")) });
  }, []);
  return <p className="opacity-70">Signing you in…</p>;
}
