"use strict";

const $ = (id) => document.getElementById(id);
const ALL = "All";
const SMALL_SAMPLE = 20; // below this many rounds, warn the coach
const SMALL_HOLDS = 10; // same, for rounds with an Operator
const GRID = 12;

const unique = (values) => [...new Set(values)].sort();
const percent = (part, whole) => (whole ? Math.round((100 * part) / whole) : 0);
const ratio = (part, whole) => `${part}/${whole} rounds (${percent(part, whole)}%)`;

function fill(select, values, includeAll = true) {
  const previous = select.value;
  const options = includeAll ? [ALL, ...values] : values;
  select.replaceChildren(...options.map((v) => new Option(v, v)));
  if (options.includes(previous)) select.value = previous;
}

function row(cells) {
  const tr = document.createElement("tr");
  tr.append(...cells.map((c) => Object.assign(document.createElement("td"), { textContent: c })));
  return tr;
}

function render(data) {
  const team = $("team").value;
  const teamRounds = data.rounds.filter((r) => r.team === team);
  fill($("map"), unique(teamRounds.map((r) => r.map)), false);
  fill($("side"), unique(teamRounds.map((r) => r.side)));
  fill($("player"), unique(teamRounds.flatMap((r) => r.holders.map((h) => h.name))));

  const map = $("map").value;
  const side = $("side").value;
  const player = $("player").value;
  const bucket = $("bucket").value;
  const rounds = teamRounds.filter((r) => r.map === map && (side === ALL || r.side === side));
  const holds = rounds.flatMap((r) =>
    r.holders.filter((h) => player === ALL || h.name === player).map((h) => ({ ...h, round: r }))
  );
  const armed = new Set(holds.map((h) => h.round)).size;
  // The filters are hidden in print, so the brief states them.
  $("context").textContent = `${team} · ${map} · Side: ${side} · Player: ${player} · Map positions: ${bucket}`;

  const byPlayer = new Map();
  for (const h of holds) {
    const key = `${h.name}|${h.agent}`;
    const entry = byPlayer.get(key) ?? { name: h.name, agent: h.agent, rounds: 0, kills: 0 };
    entry.rounds += 1;
    entry.kills += h.kills;
    byPlayer.set(key, entry);
  }
  const ranked = [...byPlayer.values()].sort((a, b) => b.rounds - a.rounds);

  const stats = [
    ["Rounds with an Operator", `${percent(armed, rounds.length)}%`, ratio(armed, rounds.length)],
    ["Matches analysed", unique(rounds.map((r) => r.series_id)).length, `${rounds.length} rounds`],
    ["Operator kills", holds.reduce((sum, h) => sum + h.kills, 0), `${holds.length} holder-rounds`],
  ];
  $("stats").replaceChildren(
    ...stats.map(([label, value, detail]) => {
      const div = document.createElement("div");
      div.className = "stat";
      div.append(label, Object.assign(document.createElement("b"), { textContent: value }), detail);
      return div;
    })
  );

  $("players").replaceChildren(...ranked.map((p) => row([p.name, p.agent, p.rounds, p.kills])));

  const bands = [["Under 10,000", 0, 10000], ["10,000 to 19,999", 10000, 20000], ["20,000 and up", 20000, Infinity]];
  $("loadout").replaceChildren(
    ...bands.map(([label, low, high]) => {
      const inBand = rounds.filter((r) => r.loadout !== null && r.loadout >= low && r.loadout < high);
      const withWeapon = inBand.filter((r) => holds.some((h) => h.round === r)).length;
      return row([label, ratio(withWeapon, inBand.length)]);
    })
  );

  const layout = data.maps[map];
  const spot = drawHeatmap(data.rounds.filter((r) => r.map === map), layout, holds, bucket);

  const insights = [];
  if (!armed) {
    insights.push("No Operator seen with these filters.");
  } else {
    insights.push(`${team} had an Operator in ${ratio(armed, rounds.length)} on ${map}.`);
    const top = ranked[0];
    insights.push(`${top.name} (${top.agent}) is the main holder: ${percent(top.rounds, holds.length)}% of ${holds.length} holder-rounds.`);
    if (spot && spot.count > 1) {
      insights.push(`Most common spot (${bucket}): ${landmark(layout, spot)}, seen in ${spot.count} of ${spot.total} sampled holder-rounds (${percent(spot.count, spot.total)}%).`);
    } else if (spot) {
      insights.push(`No repeated spot (${bucket}): each sampled holder-round was in a different square.`);
    }
  }
  if (rounds.length < SMALL_SAMPLE || (armed && armed < SMALL_HOLDS)) {
    insights.push(`Small sample: ${rounds.length} rounds, ${armed} with an Operator. Treat as a lead, not a tendency.`);
  }
  $("insights").replaceChildren(
    ...insights.map((text) => Object.assign(document.createElement("li"), { textContent: text }))
  );
}

// "12 m from Site 2": distance to the closest site or spawn. Positions are in cm.
function landmark(layout, spot) {
  const places = [...(layout?.sites ?? []), ...(layout?.spawns ?? [])];
  if (!places.length) return `around x ${spot.x}, y ${spot.y}`;
  const away = (p) => Math.hypot(p.x - spot.x, p.y - spot.y);
  const nearest = places.reduce((a, b) => (away(b) < away(a) ? b : a));
  const metres = Math.round(away(nearest) / 100);
  return metres <= 8 ? `at ${nearest.label}` : `about ${metres} m from ${nearest.label}`;
}

// Where players have walked on this map, drawn under the heatmap.
function drawOutline(ctx, layout, toX, toY) {
  if (!layout) return;
  ctx.fillStyle = "#2a3a49";
  for (const [col, line] of layout.cells) {
    const left = toX(col * layout.cell);
    const top = toY((line + 1) * layout.cell);
    ctx.fillRect(left, top, toX((col + 1) * layout.cell) - left + 0.5, toY(line * layout.cell) - top + 0.5);
  }
}

function drawLabels(ctx, layout, toX, toY) {
  if (!layout) return;
  ctx.font = "600 15px system-ui";
  ctx.textAlign = "center";
  ctx.textBaseline = "middle";
  ctx.lineWidth = 4;
  ctx.strokeStyle = "#0f1923";
  ctx.fillStyle = "#ece8e1";
  for (const place of [...layout.sites, ...layout.spawns]) {
    // Keep the text inside the canvas.
    const half = ctx.measureText(place.label).width / 2 + 4;
    const x = Math.min(ctx.canvas.width - half, Math.max(half, toX(place.x)));
    const y = Math.min(ctx.canvas.height - 10, Math.max(10, toY(place.y)));
    ctx.strokeText(place.label, x, y);
    ctx.fillText(place.label, x, y);
  }
}

// Bounds are fixed per map, so squares stay put when filters change.
function drawHeatmap(mapRounds, layout, holds, bucket) {
  const canvas = $("heat");
  const ctx = canvas.getContext("2d");
  // Painted here, not in CSS, so the map stays readable when printed.
  ctx.fillStyle = "#111c27";
  ctx.fillRect(0, 0, canvas.width, canvas.height);
  const inBucket = (h) => h.positions.filter((p) => bucket === ALL || p.bucket === bucket);
  const points = holds.flatMap(inBucket);
  // The map's own bounds when the data has them, otherwise the positions seen.
  const bounds = mapRounds.find((r) => r.bounds)?.bounds;
  const all = bounds
    ? [bounds.min, bounds.max]
    : mapRounds.flatMap((r) => r.holders.flatMap((h) => h.positions));
  const xs = all.map((p) => p.x);
  const ys = all.map((p) => p.y);
  const minX = Math.min(...xs);
  const minY = Math.min(...ys);
  const span = Math.max(Math.max(...xs) - minX, Math.max(...ys) - minY, 1);
  const toX = (x) => ((x - minX) / span) * canvas.width;
  const toY = (y) => canvas.height - ((y - minY) / span) * canvas.height;
  drawOutline(ctx, layout, toX, toY);
  if (!points.length) {
    drawLabels(ctx, layout, toX, toY);
    return null;
  }
  const index = (value, min) => Math.min(GRID - 1, Math.floor(((value - min) / span) * GRID));

  // Count each holder-round once per square.
  const cells = new Map();
  let total = 0;
  for (const h of holds) {
    const keys = new Set(inBucket(h).map((p) => `${index(p.x, minX)},${index(p.y, minY)}`));
    if (keys.size) total += 1;
    for (const key of keys) cells.set(key, (cells.get(key) ?? 0) + 1);
  }
  const peak = Math.max(...cells.values());
  const size = canvas.width / GRID;
  let best = null;
  for (const [key, count] of cells) {
    const [col, line] = key.split(",").map(Number);
    const top = canvas.height - (line + 1) * size;
    const strength = count / peak;
    ctx.fillStyle = `rgba(255, 70, 85, ${0.35 + 0.6 * strength})`;
    ctx.fillRect(col * size, top, size - 1, size - 1);
    ctx.fillStyle = "#fff";
    ctx.font = "14px system-ui";
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    ctx.fillText(count, col * size + size / 2, top + size / 2);
    if (!best || count > best.count) {
      const centre = (i, min) => Math.round(min + ((i + 0.5) * span) / GRID);
      best = { count, total, x: centre(col, minX), y: centre(line, minY) };
    }
  }
  drawLabels(ctx, layout, toX, toY);
  return best;
}

async function start() {
  const response = await fetch("data.json");
  if (!response.ok) throw new Error(`data.json: ${response.status}`);
  const data = await response.json();
  if (data.synthetic) {
    $("notice").textContent = "Made-up sample data. No real teams or matches.";
    $("notice").hidden = false;
  }
  fill($("team"), unique(data.rounds.map((r) => r.team)), false);
  fill($("bucket"), data.buckets);
  $("bucket").value = data.buckets[0];
  $("filters").addEventListener("change", () => render(data));
  $("print").addEventListener("click", () => window.print());
  render(data);
}

start().catch((error) => {
  $("notice").textContent = `Could not load data (${error.message}). Run: python -m opprofiler --sample`;
  $("notice").hidden = false;
});
