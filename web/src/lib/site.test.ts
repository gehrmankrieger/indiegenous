import assert from "node:assert/strict";
import { test } from "node:test";

import { comingSoon, newestFirst, newReleases } from "./site.ts";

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

test("new releases: most pieces, then newest; upcoming: soonest; ten of each", () => {
  const release = (name: string, section: string | null, date: string, pieces = 0) => ({
    name, section, pieces, released: section === "new" ? date : null, coming: section === "upcoming" ? date : null,
  });
  const games = [
    release("old", "new", "2026-02-01"),
    release("fresh", "new", "2026-12-11"),
    release("busy", "new", "2026-01-15", 2),
    release("other", null, "2016-08-12", 9),
    release("feb", "upcoming", "2027-02-04", 5),
    release("jan", "upcoming", "2027-01-14"),
  ];
  assert.equal(names(newReleases(games)), "busy fresh old");
  assert.equal(names(comingSoon(games)), "jan feb");
  assert.equal(newReleases(Array.from({ length: 12 }, () => games[0])).length, 10);
});
