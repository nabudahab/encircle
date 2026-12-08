import assert from "node:assert/strict";
import test from "node:test";
import { combineTerritory } from "../src/public-season.js";
import { decorateCells } from "../src/territory-map.js";

test("published riders share tied squares and pending signups have no territory", () => {
  const members = [
    { id: "aa", name: "Chris", version: "one" },
    { id: "bb", name: "Drew", version: "two" },
    { id: "cc", name: "Sam", version: null },
  ];
  const scores = new Map([
    ["one", { squares: [[1,1,2],[2,1,1]], enclosed: 2 }],
    ["two", { squares: [[1,1,2],[2,1,2]], enclosed: 1 }],
  ]);
  const game = combineTerritory(members, scores);
  assert.deepEqual(game.riders.map(r => r.name), ["Chris","Drew"]);
  assert.deepEqual(decorateCells(game.cells, game.riders).map(c => c.leaders), [["aa","bb"],["bb"]]);
  assert.equal(game.captures[0].enclosed, 2);
});
