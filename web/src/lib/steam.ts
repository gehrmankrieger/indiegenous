/**
 * Sign in through Steam (OpenID 2.0, Steam as the provider).
 *
 * 1. The sign-in link sends the reader to Steam with a return address on this site.
 * 2. Steam sends them back with a signed assertion (openid.* parameters).
 * 3. checkAssertion() checks it locally: no repeated parameters, Steam's endpoint, our
 *    return address with this browser's sign-in state, a recent nonce, the signed fields, and
 *    a SteamID in the claimed id.
 * 4. verifyWithSteam() asks Steam whether the signature is valid. Steam answers yes only
 *    once per assertion, so a captured assertion can't be replayed.
 * 5. playerSummary() reads the public name and avatar with a Steam Web API key.
 *
 * No framework imports, so the checks can be tested with plain Node.
 */

export const STEAM_LOGIN = "https://steamcommunity.com/openid/login";
const OPENID_NS = "http://specs.openid.net/auth/2.0";
const IDENTIFIER_SELECT = "http://specs.openid.net/auth/2.0/identifier_select";
const CLAIMED_ID = /^https?:\/\/steamcommunity\.com\/openid\/id\/(\d{17})$/;
const MUST_BE_SIGNED = [
  "op_endpoint", "return_to", "response_nonce", "assoc_handle", "claimed_id", "identity",
];
const NONCE_MAX_AGE_MS = 5 * 60 * 1000;
const NONCE_MAX_SKEW_MS = 60 * 1000;

/** Where to send the reader to sign in. `returnTo` is the full address Steam sends them
 *  back to; `realm` is this site's origin, which Steam shows to the reader. */
export function steamLoginUrl(returnTo: string, realm: string): string {
  const params = new URLSearchParams({
    "openid.ns": OPENID_NS,
    "openid.mode": "checkid_setup",
    "openid.return_to": returnTo,
    "openid.realm": realm,
    "openid.identity": IDENTIFIER_SELECT,
    "openid.claimed_id": IDENTIFIER_SELECT,
  });
  return `${STEAM_LOGIN}?${params}`;
}

/** A path on this site to go to after signing in, or "/" if `next` isn't one. */
export function safeNext(next: string | null | undefined): string {
  // Browsers drop tabs and line breaks from addresses, so "/<tab>/evil" would become "//evil".
  return next && next.startsWith("/") && !next.startsWith("//") && !/[\\\x00-\x1f]/.test(next)
    ? next
    : "/";
}

/**
 * The local checks on what Steam sent back. `params` is the query string the reader
 * arrived with; `returnPath` is this site's return address without its query (origin and
 * path); `state` is the random value kept in the browser that started this sign-in, so nobody
 * can sign a reader in with someone else's assertion. Returns the SteamID, or null if
 * anything is off.
 */
export function checkAssertion(
  params: URLSearchParams,
  returnPath: string,
  state: string | null | undefined,
  now: number = Date.now(),
): string | null {
  // A repeated parameter could mean one thing here and another to Steam: an id we read first,
  // in front of the signed one Steam confirms.
  const names = [...params.keys()];
  if (new Set(names).size !== names.length) return null;

  if (params.get("openid.ns") !== OPENID_NS) return null;
  if (params.get("openid.mode") !== "id_res") return null;
  if (params.get("openid.op_endpoint") !== STEAM_LOGIN) return null;

  // The return address must be ours, and the reader must have arrived with every
  // parameter it carries (OpenID 2.0, 11.1).
  let returnTo: URL;
  try {
    returnTo = new URL(params.get("openid.return_to") ?? "");
  } catch {
    return null;
  }
  if (`${returnTo.origin}${returnTo.pathname}` !== returnPath) return null;
  for (const [key, value] of returnTo.searchParams) {
    if (params.get(key) !== value) return null;
  }
  if (!state || returnTo.searchParams.get("state") !== state) return null;

  const signed = (params.get("openid.signed") ?? "").split(",");
  if (!MUST_BE_SIGNED.every((field) => signed.includes(field))) return null;

  // The nonce starts with the time Steam made the assertion: "2026-12-18T10:00:00Z...".
  const issued = Date.parse((params.get("openid.response_nonce") ?? "").slice(0, 20));
  if (Number.isNaN(issued) || now - issued > NONCE_MAX_AGE_MS || issued - now > NONCE_MAX_SKEW_MS) {
    return null;
  }

  const claimed = params.get("openid.claimed_id") ?? "";
  if (claimed !== params.get("openid.identity")) return null;
  return CLAIMED_ID.exec(claimed)?.[1] ?? null;
}

type Fetch = typeof fetch;

/** Ask Steam whether it really signed this assertion (OpenID 2.0, 11.4.2). */
export async function verifyWithSteam(params: URLSearchParams, fetchFn: Fetch = fetch) {
  const body = new URLSearchParams();
  for (const [key, value] of params) {
    if (key.startsWith("openid.")) body.set(key, value);
  }
  body.set("openid.mode", "check_authentication");
  const response = await fetchFn(STEAM_LOGIN, {
    method: "POST",
    headers: { "Content-Type": "application/x-www-form-urlencoded" },
    body,
    signal: AbortSignal.timeout(10_000),
  });
  if (!response.ok) return false;
  return /^is_valid:true$/m.test(await response.text());
}

export type SteamPlayer = { name: string; avatar: string | null };

/** The player's public name and avatar (shown even for private profiles), or null. */
export async function playerSummary(
  steamId: string,
  apiKey: string,
  fetchFn: Fetch = fetch,
): Promise<SteamPlayer | null> {
  const url = new URL("https://api.steampowered.com/ISteamUser/GetPlayerSummaries/v2/");
  url.searchParams.set("key", apiKey);
  url.searchParams.set("steamids", steamId);
  const response = await fetchFn(url, { signal: AbortSignal.timeout(10_000) });
  if (!response.ok) return null;
  const data = (await response.json()) as {
    response?: { players?: { steamid?: string; personaname?: string; avatarmedium?: string }[] };
  };
  const player = data.response?.players?.find((p) => p.steamid === steamId);
  const name = player?.personaname?.trim();
  return name ? { name: name.slice(0, 80), avatar: player?.avatarmedium ?? null } : null;
}
