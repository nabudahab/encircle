import "@fontsource-variable/dm-sans/wght.css";
import "@fontsource-variable/space-grotesk/wght.css";
import {
  Bike, ChevronDown, Grid2X2, Grid2X2Plus, Layers, LocateFixed, MapPin,
  Maximize, Minus, MousePointer2, Plus, Trophy, Upload, X, createIcons,
} from "lucide";
import "./style.css";
import { demoFor, withPlayers } from "./demo.js";
import { regions } from "./regions.js";
import { createTerritoryMap, decorateCells } from "./territory-map.js";
import { readGpx, requestGame } from "./ride-import.js";
import { publicSeason } from "./public-season.js";
import { cellSize, midwestGrid } from "./grid.js";
import { comparisonFor } from "./comparisons.js";
import { countTerritory, formatShare } from "./coverage.js";

const $ = (id) => document.getElementById(id);
const publicMode = import.meta.env.VITE_PUBLIC_SEASON === "true";
const liveMode = publicMode || import.meta.env.VITE_USE_LOCAL_API === "true";
const seasonMode = publicMode || liveMode && new URLSearchParams(location.search).get("mode") !== "years";
const number = new Intl.NumberFormat("en-US");
const area = new Intl.NumberFormat("en-US", { maximumFractionDigits: 2 });
const availableRegions = liveMode ? regions.filter(({ id }) => id === "indiana") : regions;
let region = availableRegions[0];
let game = liveMode ? { cells: [], riders: [], captures: [] } : demoFor(region);
let cells = decorateCells(game.cells, game.riders);
let board = "held";
let selectedRider = null;
let selectedSquare = null;
let liveLoading = liveMode;
let liveError = false;
const factPick = Math.random();

createIcons({
  nameAttr: "data-icon",
  icons: { Bike, ChevronDown, Grid2X2, Grid2X2Plus, Layers, LocateFixed, MapPin, Maximize, Minus, MousePointer2, Plus, Trophy, Upload, X },
  attrs: { "aria-hidden": "true", "stroke-width": 1.8 },
});

let map;
$("region-view").disabled = true;
createTerritoryMap({
  container: $("map"),
  notice: $("map-notice"),
  controls: $("map-controls"),
  initialRegion: region,
  initialCells: cells,
  onSquare: showSquare,
  onPlace: (label) => { $("map-place").textContent = label; },
  onZoom: (zoom, min, max) => {
    $("zoom-in").disabled = zoom >= max;
    $("zoom-out").disabled = zoom <= min;
  },
}).then((controller) => {
  map = controller;
  $("region-view").disabled = !map;
  map?.setGame(region, cells, { focus: liveMode ? localFocus() : undefined, recenter: liveMode && cells.length > 0 });
  map?.showRider(selectedRider);
}).catch((error) => {
  console.error(error);
  $("map-notice").textContent = "The map could not start. Check WebGL support and reload.";
});

function avatar(rider) {
  const element = document.createElement("span");
  element.className = "rider-avatar";
  element.style.setProperty("--rider-color", rider.color);
  element.textContent = rider.short;
  element.setAttribute("aria-hidden", "true");
  return element;
}

function renderLeaderboard() {
  const captured = new Map(game.captures.map(({ playerId, enclosed }) => [playerId, enclosed]));
  const territory = countTerritory(cells);
  const held = game.standings ? new Map(game.standings.map(({ playerId, held: count }) => [playerId, count])) : territory.held;
  const share = (squares) => formatShare(squares, region.eligibleSquares);
  const scores = board === "held" ? held : captured;
  const rankings = game.riders
    .map((rider) => ({ rider, score: scores.get(rider.id) ?? 0 }))
    .filter(({ score }) => board === "held" || score > 0)
    .sort((a, b) => b.score - a.score || a.rider.name.localeCompare(b.rider.name));

  let lastScore;
  let rank;
  const list = $("rider-list");
  const rows = rankings.map(({ rider, score }, index) => {
    if (score !== lastScore) rank = index + 1;
    lastScore = score;

    const item = document.createElement("li");
    const button = document.createElement("button");
    const position = document.createElement("span");
    const name = document.createElement("span");
    const value = document.createElement("span");
    button.className = "rider-row";
    button.type = "button";
    button.dataset.rider = rider.id;
    button.setAttribute("aria-pressed", String(selectedRider === rider.id));
    position.className = "rider-rank";
    position.textContent = rank;
    name.className = "rider-name";
    name.textContent = rider.name;
    value.className = "rider-value";
    value.textContent = number.format(score);
    const encircled = `${share(territory.encircled.get(rider.id) ?? 0)} encircled`;
    const coverage = document.createElement("span");
    coverage.className = "rider-coverage";
    coverage.textContent = encircled;
    let squares = `${number.format(score)} squares`;
    if (seasonMode) {
      const size = document.createElement("small");
      size.textContent = `${area.format(score * 0.04)} mi²`;
      value.append(size);
      squares += `, ${size.textContent}`;
    }
    button.setAttribute("aria-label", `Rank ${rank}, ${rider.name}, ${squares}. ` +
      `${encircled} in ${region.label}. Highlight territory.`);
    button.append(position, avatar(rider), name, value, coverage);
    item.append(button);
    return item;
  });

  if (!rows.length) {
    const empty = document.createElement("li");
    empty.className = "board-empty";
    empty.textContent = liveLoading ? "Loading territory…" :
      liveError ? (publicMode ? "Couldn’t load the standings. Retrying automatically…" : "Start the local Encircle server and reload this page.") :
      board === "capture" && cells.length ? "No imported ride has closed a loop around a square yet." :
      publicMode ? (board === "capture" ? "No completed loop captures yet." : "The first scored rides will appear here automatically.") :
      liveMode ? (seasonMode ? "No season rides yet. Connect accounts and run the Strava season import." : "Import a GPX ride to start the Indiana leaderboard.") : "There are no scores in this region yet.";
    rows.push(empty);
  }
  list.replaceChildren(...rows);
  $("share-label").textContent = `% of ${region.label}`;
  $("group-coverage").hidden = !cells.length && (liveLoading || liveError);
  $("group-share").textContent = share(territory.covered);
  $("group-label").textContent = `of ${region.label} encircled by ${liveMode && !seasonMode ? "all years combined" : "the whole group"}`;
  $("group-squares").textContent = `${number.format(territory.covered)} of ${number.format(region.eligibleSquares)} squares, each counted once`;
  const fact = comparisonFor(territory.covered * cellSize ** 2 / 1e6, factPick);
  $("group-fact").hidden = !fact;
  if (fact) {
    $("fact-lead").textContent = fact.lead;
    $("fact-place").textContent = fact.name;
    $("fact-place").href = fact.url;
  }
  if (seasonMode && !liveLoading && !liveError) {
    $("standings-summary").textContent = `${area.format(cells.length * 0.04)} mi² of combined territory`;
  }
}

function showSquare(key) {
  selectedSquare = key;
  const cell = key && cells.find((candidate) => candidate.key === key);
  map?.select(cell?.key);
  $("square-detail").hidden = !cell;
  if (!cell) return;

  const title = cell.leaders.length > 1 ? "Shared square" : "Square scores";
  $("square-title").textContent = title;
  const riders = new Map(game.riders.map((rider) => [rider.id, rider]));
  const results = Object.entries(cell.scores).sort((a, b) => b[1] - a[1]).map(([id, score]) => {
    const rider = riders.get(id);
    const item = document.createElement("li");
    const name = document.createElement("span");
    const value = document.createElement("strong");
    name.textContent = (rider?.name ?? id) + (cell.leaders.includes(id) ? " · in control" : "");
    value.textContent = `${score} ${score === 1 ? "pt" : "pts"}`;
    if (rider) item.append(avatar(rider));
    item.append(name, value);
    return item;
  });
  $("square-scores").replaceChildren(...results);
}

function selectRider(id) {
  selectedRider = selectedRider === id ? null : id;
  map?.showRider(selectedRider);
  for (const row of $("rider-list").querySelectorAll("[data-rider]")) {
    row.setAttribute("aria-pressed", String(row.dataset.rider === selectedRider));
  }
  $("map-filter").hidden = !selectedRider;
  if (selectedRider) {
    const rider = game.riders.find(({ id }) => id === selectedRider);
    $("clear-rider").textContent = `${rider.name} ×`;
    $("clear-rider").setAttribute("aria-label", `Clear ${rider.name} highlight`);
  }
}

function localFocus() {
  const neighborhoods = new Map();
  for (const cell of cells) {
    const key = `${Math.floor(cell.column / 32)}:${Math.floor(cell.row / 32)}`;
    const cluster = neighborhoods.get(key) ?? { column: 0, row: 0, count: 0 };
    cluster.column += cell.column;
    cluster.row += cell.row;
    cluster.count++;
    neighborhoods.set(key, cluster);
  }
  const [largest] = [...neighborhoods.values()].sort((a, b) => b.count - a.count);
  if (!largest) return undefined;
  return (region.grid ?? midwestGrid).cellCenter(largest.column / largest.count, largest.row / largest.count);
}

function applyGame(nextGame, recenter = false) {
  game = nextGame;
  cells = decorateCells(game.cells, game.riders);
  if (selectedRider && !game.riders.some(({ id }) => id === selectedRider)) selectRider(null);
  renderLeaderboard();
  map?.setGame(region, cells, { focus: liveMode ? localFocus() : undefined, recenter });
  if (selectedSquare) showSquare(selectedSquare);
}

async function refreshLiveGame(recenter = false) {
  try {
    const data = await requestGame(seasonMode ? "game?season=2026" : "game");
    liveError = false;
    liveLoading = false;
    applyGame(withPlayers(data), recenter);
  } catch (error) {
    liveLoading = false;
    liveError = true;
    renderLeaderboard();
    throw error;
  }
}

for (const item of availableRegions) $("region").add(new Option(item.label, item.id));
$("region").addEventListener("change", (event) => {
  region = availableRegions.find(({ id }) => id === event.target.value);
  selectRider(null);
  showSquare(null);
  applyGame(demoFor(region), true);
});
$("region-view").addEventListener("click", () => {
  showSquare(null);
  map?.showOverview();
});
$("map-home").addEventListener("click", () => {
  showSquare(null);
  map?.showHome();
});
$("zoom-in").addEventListener("click", () => map?.zoomIn());
$("zoom-out").addEventListener("click", () => map?.zoomOut());
$("close-square").addEventListener("click", () => showSquare(null));
$("clear-rider").addEventListener("click", () => selectRider(null));
$("rider-list").addEventListener("click", (event) => {
  const button = event.target.closest("[data-rider]");
  if (button) selectRider(button.dataset.rider);
});
for (const button of document.querySelectorAll("[data-board]")) {
  button.addEventListener("click", () => {
    board = button.dataset.board;
    for (const tab of document.querySelectorAll("[data-board]")) {
      tab.setAttribute("aria-pressed", String(tab === button));
    }
    renderLeaderboard();
  });
}
function markNavigation() {
  const active = location.hash === "#standings" ? "#standings" : "#territory";
  for (const link of document.querySelectorAll(".site-nav a")) {
    if (link.getAttribute("href") === active) link.setAttribute("aria-current", "location");
    else link.removeAttribute("aria-current");
  }
}
window.addEventListener("hashchange", markNavigation);
markNavigation();

$("open-rules").addEventListener("click", () => $("rules").showModal());
$("open-import").addEventListener("click", () => $("import-dialog").showModal());

$("import-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const files = [...$("gpx-files").files];
  if (!files.length) return;
  const results = $("import-results");
  const status = $("import-status");
  const submit = $("submit-import");
  results.hidden = true;
  results.replaceChildren();
  status.hidden = false;
  submit.disabled = true;
  let scored = 0;
  let duplicates = 0;
  let outside = 0;
  let failed = 0;
  for (const [index, file] of files.entries()) {
    status.textContent = `Scoring ride ${index + 1} of ${files.length}…`;
    try {
      const ride = await readGpx(file);
      const result = await requestGame("rides", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(ride),
      });
      if (result.duplicate) duplicates++;
      else if (!result.passed && !result.enclosed) outside++;
      else scored++;
    } catch (error) {
      failed++;
      const item = document.createElement("li");
      item.textContent = `${file.name} — ${error.message}`;
      results.append(item);
      results.hidden = false;
    }
  }
  const summary = [
    scored && `${scored} scored`, duplicates && `${duplicates} already imported`,
    outside && `${outside} with no Indiana squares`, failed && `${failed} failed`,
  ].filter(Boolean).join(", ") + ".";
  status.textContent = summary;
  if (scored) {
    await refreshLiveGame(!cells.length).catch(() => { status.textContent += " Reload the map to see the updated scores."; });
  }
  submit.disabled = false;
  $("gpx-files").value = "";
});

if (liveMode) {
  $("mode-label").textContent = seasonMode ? "2026 season" : "Local year test";
  $("mode-badge").classList.add("local-mode");
  $("intro-description").textContent = seasonMode ? "Strava territory in Indiana · August 1–December 5, 2026." : "Your Indiana rides compete by the year you rode them.";
  $("standings-title").textContent = seasonMode ? "Rider standings" : "Year standings";
  $("rank-label").textContent = seasonMode ? "Rank / rider" : "Rank / year";
  $("standings-summary").textContent = seasonMode ? "Squares held by connected athletes" : "One player per ride year";
  $("open-import").hidden = seasonMode;
  $("region").disabled = true;
  if (publicMode) {
    $("connect-strava").hidden = false;
    $("region").closest(".region-control").hidden = true;
    const load = publicSeason();
    const joined = location.hash.match(/^#joined=([0-9a-f-]{36})$/)?.[1];
    let ownRider = joined;
    try {
      if (joined) localStorage.setItem("encircle-season-rider", joined);
      ownRider ??= localStorage.getItem("encircle-season-rider");
    } catch { /* The map also works without browser storage. */ }
    if (joined) history.replaceState(null, "", location.pathname);
    const status = $("season-status");
    function message(text) {
      if (status.textContent !== text) status.textContent = text;
      status.hidden = !text;
    }
    if (joined) message("Strava connected. Your rides are queued. Check back in a few minutes.");
    async function refresh() {
      try {
        const {members, game: next} = await load();
        const mine = members.find(member => member.id === ownRider);
        const pending = members.filter(member => !member.version).length;
        const wasUnavailable = liveLoading || liveError;
        liveLoading = liveError = false;
        if (next) applyGame(next, !cells.length && next.cells.length > 0);
        else if (wasUnavailable) renderLeaderboard();
        if (mine && !mine.version) message("Strava connected. Your rides are queued. Check back in a few minutes.");
        else if (mine && mine.version) {
          const scored = game.cells.some(cell => mine.id in cell.scores);
          message(scored ? "Import complete. Your territory is on the map." : "Import complete. No public outdoor rides scored in Indiana during this season.");
        } else message(pending ? "New rides are being imported. The standings update automatically." : "");
      } catch {
        liveLoading = false;
        liveError = true;
        renderLeaderboard();
        message("Couldn’t refresh territory. We’ll try again shortly.");
      } finally {
        window.setTimeout(refresh, 30000);
      }
    }
    refresh();
  } else refreshLiveGame(true).catch(() => {});
}
renderLeaderboard();
