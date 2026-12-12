import assert from "node:assert/strict";
import test from "node:test";
import { comparisonFor, matchesFor } from "../src/comparisons.js";

test("each page load can pick any place within 10% of the area", () => {
  const matches = matchesFor(6562);
  const names = matches.map((_, index) => comparisonFor(6562, index / matches.length).name);
  assert.deepEqual(names, matches.map(([, name]) => name));
  assert.equal(new Set(names).size, matches.length);
  assert.ok(matches.length >= 10);
  for (const [size] of matches) assert.ok(size >= 6562 * 0.9 && size <= 6562 * 1.1);
  assert.equal(comparisonFor(6562, 0.999999).name, names.at(-1));
});

test("an area with no close match is compared with the next smaller place", () => {
  assert.deepEqual(comparisonFor(0.4, 0.5), {
    lead: "That’s bigger than", name: "Walden Pond", url: "https://en.wikipedia.org/wiki/Walden_Pond",
  });
});

test("no territory has no comparison", () => assert.equal(comparisonFor(0, 0.5), null));

test("the group always has several possible comparisons from 1,000 km² up to all of Indiana", () => {
  for (let km2 = 1000; km2 < 93_700; km2 *= 1.01) assert.ok(matchesFor(km2).length >= 2, `${km2}`);
});
