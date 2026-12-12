import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { countTerritory, formatShare } from "../src/coverage.js";
import { cellSize, midwestGrid } from "../src/grid.js";
import { combineTerritory } from "../src/public-season.js";
import { regions } from "../src/regions.js";
import { eligibilityWithin } from "../src/scoring.js";
import { decorateCells } from "../src/territory-map.js";

function count(squaresByRider) {
  const members = Object.keys(squaresByRider).map((id) => ({ id, name: id, version: id }));
  const files = new Map(Object.entries(squaresByRider).map(([id, squares]) => [id, { squares, enclosed: 0 }]));
  const game = combineTerritory(members, files);
  return countTerritory(decorateCells(game.cells, game.riders));
}

test("ties count for each leader, and overlap counts once for the group", () => {
  const { held, encircled, covered } = count({
    aa: [[1, 1, 2], [2, 1, 3], [3, 1, 1]],
    bb: [[1, 1, 2], [2, 1, 1]],
    cc: [[1, 1, 1], [2, 1, 2]],
  });
  assert.deepEqual([...held], [["aa", 3], ["bb", 1]]);
  assert.deepEqual([...encircled], [["aa", 3], ["bb", 2], ["cc", 2]]);
  assert.equal(covered, 3);
});

test("an empty game has no coverage", () => {
  assert.deepEqual(count({}), { held: new Map(), encircled: new Map(), covered: 0 });
  assert.equal(formatShare(0, 904_225), "0%");
});

test("small shares stay above zero", () => {
  assert.equal(formatShare(1, 904_225), "0.00011%");
  assert.equal(formatShare(110, 904_225), "0.012%");
  assert.equal(formatShare(11_123, 904_225), "1.23%");
});

// Count each square once, including any that two states' boundaries share.
function countEligible({ id, grid = midwestGrid }) {
  const url = new URL(`../public/regions/${id}.geojson`, import.meta.url);
  const earlier = [];
  let total = 0;
  for (const { properties, geometry } of JSON.parse(readFileSync(url, "utf8")).features) {
    if (properties.role !== "boundary") continue;
    const isEligible = eligibilityWithin(geometry, grid.project);
    const points = geometry.coordinates.flat(geometry.type === "Polygon" ? 1 : 2).map(grid.project);
    const range = (axis) => {
      const indices = points.map((point) => Math.floor(point[axis] / cellSize));
      return [Math.min(...indices), Math.max(...indices)];
    };
    const [left, right] = range(0);
    const [bottom, top] = range(1);
    for (let row = bottom; row <= top; row++) {
      for (let column = left; column <= right; column++) {
        if (isEligible(column, row) && !earlier.some((counted) => counted(column, row))) total++;
      }
    }
    earlier.push(isEligible);
  }
  return total;
}

for (const region of regions) {
  test(`${region.label} has the recorded number of eligible squares`, () => {
    assert.equal(region.eligibleSquares, countEligible(region));
  });
}
