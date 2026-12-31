import assert from "node:assert/strict";
import { describe, it } from "node:test";

import {
  checkAssertion,
  playerSummary,
  safeNext,
  STEAM_LOGIN,
  steamLoginUrl,
  verifyWithSteam,
} from "./steam.ts";

const RETURN_PATH = "https://site.example/signin/steam";
const NOW = Date.parse("2026-12-18T10:02:00Z");
const ID = "76561190000000001";
const VICTIM = "https://steamcommunity.com/openid/id/76561190000000002";
const STATE = "random-state";

/** What Steam sends back after a good sign-in, with optional changes. */
function assertion(changes: Record<string, string | null> = {}) {
  const params = new URLSearchParams({
    next: "/write",
    state: STATE,
    "openid.ns": "http://specs.openid.net/auth/2.0",
    "openid.mode": "id_res",
    "openid.op_endpoint": STEAM_LOGIN,
    "openid.claimed_id": `https://steamcommunity.com/openid/id/${ID}`,
    "openid.identity": `https://steamcommunity.com/openid/id/${ID}`,
    "openid.return_to": `${RETURN_PATH}?next=%2Fwrite&state=${STATE}`,
    "openid.response_nonce": "2026-12-18T10:01:30ZabcDEF",
    "openid.assoc_handle": "1234567890",
    "openid.signed":
      "signed,op_endpoint,claimed_id,identity,return_to,response_nonce,assoc_handle",
    "openid.sig": "c2lnbmF0dXJl",
  });
  for (const [key, value] of Object.entries(changes)) {
    if (value === null) params.delete(key);
    else params.set(key, value);
  }
  return params;
}

describe("steamLoginUrl", () => {
  it("asks Steam to pick the account and come back to our address", () => {
    const url = new URL(steamLoginUrl(`${RETURN_PATH}?next=%2F`, "https://site.example"));
    assert.equal(`${url.origin}${url.pathname}`, STEAM_LOGIN);
    assert.equal(url.searchParams.get("openid.mode"), "checkid_setup");
    assert.equal(url.searchParams.get("openid.return_to"), `${RETURN_PATH}?next=%2F`);
    assert.equal(url.searchParams.get("openid.realm"), "https://site.example");
    assert.match(url.searchParams.get("openid.claimed_id") ?? "", /identifier_select$/);
  });
});

describe("checkAssertion", () => {
  it("returns the SteamID of a good assertion", () => {
    assert.equal(checkAssertion(assertion(), RETURN_PATH, STATE, NOW), ID);
  });

  it("accepts the claimed id over plain http too", () => {
    const http = `http://steamcommunity.com/openid/id/${ID}`;
    const params = assertion({ "openid.claimed_id": http, "openid.identity": http });
    assert.equal(checkAssertion(params, RETURN_PATH, STATE, NOW), ID);
  });

  const refused: [string, Record<string, string | null>][] = [
    ["another provider", { "openid.op_endpoint": "https://evil.example/openid/login" }],
    ["a cancelled sign-in", { "openid.mode": "cancel" }],
    ["another site's return address",
      { "openid.return_to": `https://evil.example/signin/steam?next=%2Fwrite&state=${STATE}` }],
    ["a return parameter we didn't get", { next: "/settings" }],
    ["an unsigned return address",
      { "openid.signed": "signed,op_endpoint,claimed_id,identity,response_nonce,assoc_handle" }],
    ["an old nonce", { "openid.response_nonce": "2026-12-18T09:50:00Zold" }],
    ["a nonce from the future", { "openid.response_nonce": "2026-12-18T10:10:00Zlater" }],
    ["a broken nonce", { "openid.response_nonce": "yesterday" }],
    ["identity and claimed id that differ",
      { "openid.identity": "https://steamcommunity.com/openid/id/76561190000000002" }],
    ["a claimed id that isn't a SteamID",
      { "openid.claimed_id": "https://steamcommunity.com/openid/id/someone",
        "openid.identity": "https://steamcommunity.com/openid/id/someone" }],
    ["a sign-in without a state", { "openid.return_to": `${RETURN_PATH}?next=%2Fwrite` }],
    ["no return address", { "openid.return_to": null }],
  ];
  for (const [what, changes] of refused) {
    it(`refuses ${what}`, () => {
      assert.equal(checkAssertion(assertion(changes), RETURN_PATH, STATE, NOW), null);
    });
  }
});

describe("checkAssertion against forged sign-ins", () => {
  const ids = { "openid.claimed_id": VICTIM, "openid.identity": VICTIM };

  it("refuses someone else's id in front of or behind the signed one", () => {
    const before = new URLSearchParams(`${new URLSearchParams(ids)}&${assertion()}`);
    const behind = new URLSearchParams(`${assertion()}&${new URLSearchParams(ids)}`);
    assert.equal(checkAssertion(before, RETURN_PATH, STATE, NOW), null);
    assert.equal(checkAssertion(behind, RETURN_PATH, STATE, NOW), null);
  });

  it("refuses any repeated parameter", () => {
    for (const [key, value] of assertion()) {
      const params = assertion();
      params.append(key, value);
      assert.equal(checkAssertion(params, RETURN_PATH, STATE, NOW), null, key);
    }
  });

  it("refuses a sign-in this browser didn't start", () => {
    for (const state of ["another-state", "", null, undefined]) {
      assert.equal(checkAssertion(assertion(), RETURN_PATH, state, NOW), null);
    }
  });
});

describe("verifyWithSteam", () => {
  it("sends every openid field back with check_authentication", async () => {
    let sent: URLSearchParams | undefined;
    const fake = (async (_url: string | URL | Request, init?: RequestInit) => {
      sent = init?.body as URLSearchParams;
      return new Response("ns:http://specs.openid.net/auth/2.0\nis_valid:true\n");
    }) as typeof fetch;
    assert.equal(await verifyWithSteam(assertion(), fake), true);
    assert.equal(sent?.get("openid.mode"), "check_authentication");
    assert.equal(sent?.get("openid.sig"), "c2lnbmF0dXJl");
    assert.equal(sent?.has("next"), false);
  });

  it("is false when Steam says the signature is not valid", async () => {
    const fake = (async () =>
      new Response("ns:http://specs.openid.net/auth/2.0\nis_valid:false\n")) as typeof fetch;
    assert.equal(await verifyWithSteam(assertion(), fake), false);
  });
});

describe("playerSummary", () => {
  it("reads the public name and avatar", async () => {
    const fake = (async () => Response.json({
      response: { players: [{ steamid: ID, personaname: " Olive ", avatarmedium: "https://a/m.jpg" }] },
    })) as typeof fetch;
    assert.deepEqual(await playerSummary(ID, "key", fake), { name: "Olive", avatar: "https://a/m.jpg" });
  });

  it("is null when Steam returns no such player", async () => {
    const fake = (async () => Response.json({ response: { players: [] } })) as typeof fetch;
    assert.equal(await playerSummary(ID, "key", fake), null);
  });
});

describe("safeNext", () => {
  it("keeps paths on this site and nothing else", () => {
    assert.equal(safeNext("/write"), "/write");
    assert.equal(safeNext("//evil.example"), "/");
    assert.equal(safeNext("https://evil.example"), "/");
    assert.equal(safeNext("/\\evil.example"), "/");
    assert.equal(safeNext("/\t/evil.example"), "/");
    assert.equal(safeNext("/\n/evil.example"), "/");
    assert.equal(safeNext(null), "/");
  });
});
