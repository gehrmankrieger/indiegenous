import "server-only";

import { io } from "next/cache";
import { cookies } from "next/headers";
import type { NextAuthOptions } from "next-auth";
import { getServerSession } from "next-auth";
import CredentialsProvider from "next-auth/providers/credentials";
import { cache } from "react";

import { api, ApiError, type User } from "@/lib/api";
import { checkAssertion, playerSummary, safeNext, verifyWithSteam } from "@/lib/steam";

/** This site's own address (NEXTAUTH_URL), without a trailing slash. */
export function siteUrl(): string {
  return (process.env.NEXTAUTH_URL ?? "http://localhost:3000").replace(/\/+$/, "");
}

/** Where Steam sends the reader back to (src/app/signin/steam). */
export const STEAM_RETURN_PATH = "/signin/steam";

/** The cookie that ties a Steam sign-in to the browser that started it (src/app/signin/start).
 *  Over https, the __Host- prefix stops other hosts from setting it. */
export function steamStateCookie(): { name: string; secure: boolean } {
  const secure = siteUrl().startsWith("https://");
  return { name: secure ? "__Host-steam-state" : "steam-state", secure };
}

/** A path on this site from a `next` or NextAuth `callbackUrl` value, which may be a
 *  full address on this site. */
export function localPath(value: string | null | undefined): string {
  const site = siteUrl();
  return safeNext(value?.startsWith(site) ? value.slice(site.length) || "/" : value);
}

const providers: NextAuthOptions["providers"] = [
  // Sign in through Steam: the page at STEAM_RETURN_PATH passes on what Steam sent back.
  CredentialsProvider({
    id: "steam",
    name: "Steam",
    credentials: { assertion: { type: "text" } },
    async authorize(credentials) {
      try {
        const params = new URLSearchParams(credentials?.assertion ?? "");
        const state = (await cookies()).get(steamStateCookie().name)?.value;
        const steamId = checkAssertion(params, siteUrl() + STEAM_RETURN_PATH, state);
        if (!steamId || !(await verifyWithSteam(params))) return null;
        const key = process.env.STEAM_API_KEY;
        const player = key ? await playerSummary(steamId, key) : null;
        return {
          id: steamId,
          name: player?.name ?? `Player ${steamId.slice(-4)}`,
          image: player?.avatar ?? null,
        };
      } catch (error) {
        // The message only: a request error's details could include the API key's URL.
        console.error("Steam sign-in failed:", error instanceof Error ? error.message : "unknown");
        return null;
      }
    },
  }),
];

// A name-only sign-in for local development, never in production builds.
export const devLogin = process.env.DEV_LOGIN === "1" && process.env.NODE_ENV !== "production";
if (devLogin) {
  providers.push(
    CredentialsProvider({
      id: "dev",
      name: "Local test account",
      credentials: { name: { label: "Name", type: "text" } },
      async authorize(credentials) {
        const name = credentials?.name?.trim();
        return name ? { id: `dev-${name.toLowerCase()}`, name } : null;
      },
    }),
  );
}

export const authOptions: NextAuthOptions = {
  providers,
  session: { strategy: "jwt" },
  pages: { signIn: "/signin", error: "/signin" },
  callbacks: {
    async jwt({ token, account, user }) {
      if (account && user) {
        // First sign-in: create or update the writer in the API and keep their id.
        const row = await api<User>("/users", {
          method: "POST",
          body: {
            provider: account.provider,
            provider_id: user.id,
            name: user.name ?? "Player",
            avatar_url: user.image ?? null,
          },
        });
        token.uid = row.id;
      }
      return token;
    },
    async session({ session, token }) {
      session.uid = typeof token.uid === "number" ? token.uid : null;
      return session;
    },
  },
};

/** The signed-in writer's session, read once per request. NextAuth draws random bytes while
 *  reading it, so it must never run during prerendering: io() marks it as request-time.
 *
 *  The sign-in lives in the browser's cookie and can outlast the account (deleted on another
 *  device, say). The API is asked, and a session without an account counts as signed out. */
export const currentSession = cache(async () => {
  await io();
  const session = await getServerSession(authOptions);
  if (!session?.uid) return null;
  try {
    await api("/me", { userId: session.uid });
  } catch (error) {
    if (error instanceof ApiError && error.message === "sign in first") return null;
    // The API is down or waking up: that says nothing about the account.
  }
  return session;
});

export async function currentUserId(): Promise<number | null> {
  return (await currentSession())?.uid ?? null;
}
