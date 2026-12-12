// Rider shares are often far below 1%. Keep two decimals, or two significant
// digits when that says more, so any scored square shows as more than 0%.
const percent = new Intl.NumberFormat("en-US", {
  style: "percent", maximumFractionDigits: 2, maximumSignificantDigits: 2, roundingPriority: "morePrecision",
});

export function formatShare(squares, total) {
  return percent.format(squares / total);
}

// Count decorated cells. Every tied leader holds a square, every scoring rider
// has encircled it, and the group covers it once.
export function countTerritory(cells) {
  const held = new Map();
  const encircled = new Map();
  const add = (counts, id) => counts.set(id, (counts.get(id) ?? 0) + 1);
  for (const { leaders, scores } of cells) {
    for (const id of leaders) add(held, id);
    for (const id of Object.keys(scores)) add(encircled, id);
  }
  return { held, encircled, covered: cells.length };
}
