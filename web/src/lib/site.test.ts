import assert from "node:assert/strict";
import { test } from "node:test";

import { newestFirst } from "./site.ts";

const game = (name: string, released: string | null, pieces = 0) => ({ name, released, pieces });
const names = (games: { name: string }[]) => games.map((g) => g.name).join(" ");

test("this year's games lead, the most written about first", () => {
  const games = [
    game("old", "2016-08-12", 50),
    game("quiet", "2026-12-11"),
    game("busy", "2026-07-09", 3),
    game("last-year", "2025-09-25", 9),
  ];
  assert.equal(names(newestFirst(games)), "busy quiet last-year old");
});

test("a tie goes to the newer release, and unreleased games go last", () => {
  const games = [game("soon", null, 9), game("july", "2026-07-09"), game("december", "2026-12-11")];
  assert.equal(names(newestFirst(games)), "december july soon");
});
