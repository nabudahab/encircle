import { colors } from "./demo.js";
import { cellKey } from "./grid.js";

export function combineTerritory(members, files) {
  const cells = new Map();
  const captures = [];
  const riders = [];
  for (const { id, name, version } of members) {
    if (!version) continue;
    const { squares, enclosed } = files.get(version);
    captures.push({ playerId: id, enclosed });
    riders.push({ id, name, short: name.split(/\s+/u).slice(0, 2).map(word => [...word][0]).join("").toUpperCase(),
      color: colors[parseInt(id.slice(0, 8), 16) % colors.length] });
    for (const [column, row, points] of squares) {
      const key = cellKey(column, row);
      let cell = cells.get(key);
      if (!cell) {
        cell = { column, row, scores: {} };
        cells.set(key, cell);
      }
      cell.scores[id] = points;
    }
  }
  return { riders, captures, cells: [...cells.values()] };
}

async function json(url) {
  const response = await fetch(url, {cache:"no-store"});
  if (!response.ok) throw Error("Territory is temporarily unavailable.");
  return response.json();
}

// Poll the small roster. Download each rider's squares once per revision.
export function publicSeason() {
  let files = new Map();
  let previous;
  return async function load() {
    const members = await json("/encircle/season");
    const signature = JSON.stringify(members);
    if (signature === previous) return { members };
    const entries = await Promise.all(members.filter(m => m.version).map(async ({version}) =>
      [version, files.get(version) ?? await json("/encircle/territory/" + version)]));
    files = new Map(entries);
    previous = signature;
    return { members, game: combineTerritory(members, files) };
  };
}
