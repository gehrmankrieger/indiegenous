import { randomBytes } from "node:crypto";

import { type NextRequest, NextResponse } from "next/server";

import { localPath, siteUrl, STEAM_RETURN_PATH, steamStateCookie } from "@/lib/auth";
import { steamLoginUrl } from "@/lib/steam";

const TEN_MINUTES = 10 * 60;

/** Start a Steam sign-in: keep a random value in this browser and send the same one through
 *  Steam. The sign-in only counts if both come back together (checkAssertion). */
export async function GET(request: NextRequest) {
  const next = localPath(request.nextUrl.searchParams.get("next"));
  const state = randomBytes(32).toString("base64url");
  const returnTo = `${siteUrl()}${STEAM_RETURN_PATH}?${new URLSearchParams({ next, state })}`;
  const response = NextResponse.redirect(steamLoginUrl(returnTo, siteUrl()));
  response.headers.set("Cache-Control", "no-store");
  response.cookies.set({
    ...steamStateCookie(),
    value: state,
    httpOnly: true,
    sameSite: "lax",
    path: "/",
    maxAge: TEN_MINUTES,
  });
  return response;
}
