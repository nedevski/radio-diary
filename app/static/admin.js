// For the owner: how the matching is going, the stations, and why something does not work.

import { plays } from "./admin-graphs.js";
import { aliases } from "./admin-matching.js";
import { health, stations } from "./admin-stations.js";
import { requestsChart } from "./chart.js";
import {
  actionButton,
  api,
  el,
  formatDate,
  formatMoment,
  formatNumber,
  formatSeconds,
  formatTime,
  main,
  params,
  percent,
  secondsFormat,
  setParams,
} from "./common.js";
import { STATES, shape } from "./states.js";

const REFRESH = 10_000;
// The sections of each tab, in this order. Stations has its own, which do not update themselves,
// and neither does the graph of all plays.
const TABS = {
  stats: { name: "Stats", sections: ["songs", "spotify"] },
  graphs: { name: "Graphs", sections: ["requests"] },
  stations: { name: "Stations" },
  system: { name: "System", sections: ["system", "blocks", "syncs", "log"] },
};
const panes = Object.fromEntries(
  Object.keys(TABS).map((tab) => [tab, el("div", { class: "stack-gap" })]),
);
const tabLinks = Object.entries(TABS).map(([tab, { name }]) =>
  el("a", { href: `admin?tab=${tab}`, onclick: (event) => openTab(event, tab) }, name),
);
const updated = el("span", { class: "muted" }, "Loading…");
const updates = el(
  "div",
  { class: "updated" },
  updated,
  actionButton("Refresh", () =>
    Promise.all([refresh(), currentTab === "graphs" && playsGraph.load()]),
  ),
);
main.append(
  el("div", { class: "section-title" }, el("h1", {}, "Admin"), updates),
  el("nav", { class: "tabs small", "aria-label": "Admin" }, tabLinks),
  el("div", {}, Object.values(panes)),
);

let currentTab = Object.hasOwn(TABS, params.get("tab")) ? params.get("tab") : "stats";

const playsGraph = plays(() => remember());
let playsLoaded = false;
panes.graphs.append(playsGraph.node);

const remember = () =>
  setParams({ ...(currentTab === "graphs" && playsGraph.address()), tab: currentTab });

/** All tabs stay on the page, and only one is shown. Some are loaded when they are first opened. */
function showTab() {
  Object.keys(TABS).forEach((tab, index) => {
    if (tab === currentTab) tabLinks[index].setAttribute("aria-current", "page");
    else tabLinks[index].removeAttribute("aria-current");
    panes[tab].hidden = tab !== currentTab;
  });
  updates.hidden = currentTab === "stations";
  if (currentTab === "stations" && !panes.stations.hasChildNodes()) {
    panes.stations.append(stations(), health(), aliases());
  }
  if (currentTab === "graphs" && !playsLoaded) {
    playsLoaded = true;
    playsGraph.load();
  }
}

function openTab(event, tab) {
  if (event.ctrlKey || event.metaKey || event.shiftKey) return; // opens a new tab or window
  event.preventDefault();
  currentTab = tab;
  remember();
  showTab();
}

const size = (bytes) => `${(bytes / 1_000_000).toFixed(1)} MB`;

function duration(from, to) {
  const minutes = Math.max(1, Math.round((to - from) / 60_000));
  const hours = Math.floor(minutes / 60);
  return hours ? `${hours} h ${minutes % 60} min` : `${minutes} min`;
}

/**
 * Change only what is different, so that an update keeps the scroll position, open details and
 * selected text. Of the attributes, only the class is compared.
 */
function patch(node, next) {
  if (node.nodeName !== next.nodeName) {
    node.replaceWith(next);
  } else if (node.nodeType === Node.TEXT_NODE) {
    if (node.data !== next.data) node.data = next.data;
  } else {
    if (node.className !== next.className) node.className = next.className;
    const old = [...node.childNodes];
    const children = [...next.childNodes];
    children.forEach((child, index) => {
      if (old[index]) patch(old[index], child);
      else node.append(child);
    });
    for (const extra of old.slice(children.length)) extra.remove();
  }
}

const section = (title, ...children) => el("section", {}, el("h2", {}, title), ...children);

/** A table, or a text if there are no rows. */
function table(names, rows, none) {
  if (!rows.length) return el("p", { class: "muted" }, none);
  const row = (tag, values, props) =>
    el(
      "tr",
      {},
      values.map((value) => el(tag, props, value)),
    );
  return el(
    "div",
    { class: "scroll" },
    el(
      "table",
      {},
      el("thead", {}, row("th", names, { scope: "col" })),
      el(
        "tbody",
        {},
        rows.map((values) => row("td", values)),
      ),
    ),
  );
}

/** A number or a short text in a box, with an explanation. */
const tile = (label, value, note) =>
  el(
    "div",
    { class: "tile" },
    el("span", { class: "muted" }, label),
    el("strong", {}, typeof value === "number" ? formatNumber(value) : value),
    el("span", { class: "muted" }, note),
  );

/** The number of songs with a status, and a link to the song list, which shows all their plays. */
const stateTile = (state, count) =>
  tile(
    [shape(state), STATES[state][0]],
    count,
    el("a", { href: `plays?status=${state}` }, "Show songs"),
  );

const panel = (...children) => el("div", { class: "panel" }, ...children);

function songs({ total, matched, with_spotify, states }) {
  const share = (count) => (total ? `${percent(count, total)} of all songs` : "No songs yet");
  return section(
    "Songs",
    el(
      "div",
      { class: "tiles boxes three" },
      tile("Total", total, "Different songs"),
      tile("Matched", matched, share(matched)),
      tile("With Spotify link", with_spotify, share(with_spotify)),
    ),
    el("h3", {}, "Not complete"),
    el(
      "div",
      { class: "tiles boxes states" },
      Object.keys(STATES)
        .filter((state) => state !== "complete")
        .map((state) => stateTile(state, states[state])),
    ),
  );
}

function spotifyState({ configured, error, blocked_until }) {
  if (!configured) return ["No keys", "Set them in .env"];
  if (blocked_until) return ["Blocked", `Until ${formatMoment(blocked_until)}`];
  if (error) return ["Problem", error];
  return ["Working", "Songs can be looked up"];
}

function spotify({ requests, ...status }) {
  const [state, note] = spotifyState(status);
  const light = el("i", { class: `light${state === "Working" ? "" : " problem"}` });
  return section(
    "Spotify and Deezer",
    el(
      "div",
      { class: "tiles boxes three" },
      tile("Spotify status", [light, state], note),
      tile("Spotify requests", requests.Spotify, "Last 24 hours"),
      tile("Deezer requests", requests.Deezer, "Last 24 hours"),
    ),
  );
}

const blocks = (list) =>
  section(
    "Spotify blocks",
    panel(
      table(
        ["Started", "Until", "Length", "Reason", "Requests, 24 hours before"],
        list.map((block) => [
          formatSeconds(block.started_at),
          formatSeconds(block.ends_at),
          duration(block.started_at, block.ends_at),
          block.reason ?? "Not given",
          block.requests === null ? "Unknown" : formatNumber(block.requests),
        ]),
        "Spotify has not blocked the app.",
      ),
    ),
  );

const SERVICE_COLORS = ["--bar", "--series-2"];

/** The total of each service, which is also the legend of the graph. */
function requestTotals({ bars, days, blocks }, services) {
  const totals = services.map((service) =>
    bars.reduce((sum, { requests }) => sum + requests[service], 0),
  );
  const total = totals.reduce((sum, count) => sum + count, 0);
  const average = (count) =>
    days && el("span", { class: "muted" }, ` · ${formatNumber(Math.round(count / days))} a day`);
  return el(
    "ul",
    { class: "request-totals" },
    el("li", {}, "Total ", el("strong", {}, formatNumber(total)), average(total)),
    services.map((service, index) =>
      el(
        "li",
        {},
        el("i", { class: `series-${index + 1}` }),
        `${service} `,
        el("strong", {}, formatNumber(totals[index])),
        average(totals[index]),
      ),
    ),
    blocks !== undefined && el("li", {}, "Spotify blocks ", el("strong", {}, formatNumber(blocks))),
  );
}

/** One graph with its totals. */
function requestGraph(title, data, services, tick) {
  const chart = requestsChart({
    bars: data.bars,
    services,
    colors: SERVICE_COLORS,
    tick,
    label: `Requests, ${title.toLowerCase()}. The totals are below.`,
  });
  const totals = requestTotals(data, services);
  return {
    node: panel(el("h3", {}, title), chart.container, totals),
    update(next) {
      chart.update(next.bars);
      patch(totals, requestTotals(next, services));
    },
  };
}

function requests({ services, day, week }) {
  const someHours = (moment, narrow) => {
    const time = formatTime(moment);
    return time.endsWith(":00") && Number(time.slice(0, 2)) % (narrow ? 6 : 3) === 0 ? time : "";
  };
  // Every day, or every second day if there is less room
  const midnight = (moment, narrow) =>
    formatTime(moment) === "00:00" && !(narrow && Math.round(moment / 86_400_000) % 2)
      ? formatDate(moment).replace(/ \d{4}$/, "")
      : "";
  const lastDay = requestGraph("Last 24 hours", day, services, someHours);
  const lastWeek = requestGraph("Last 7 days", week, services, midnight);
  return {
    node: section(
      "Requests to other services",
      el("div", { class: "graphs" }, lastDay.node, lastWeek.node),
    ),
    update(next) {
      lastDay.update(next.day);
      lastWeek.update(next.week);
    },
  };
}

const syncs = (runs) =>
  section(
    "Sync problems",
    panel(
      table(
        ["Time", "Station", "Problem"],
        runs.map(({ ran_at, station, error, gap_from, gap_to }) => [
          formatSeconds(ran_at),
          station,
          error ??
            `Songs may be missing for ${duration(gap_from, gap_to)}, from ${formatMoment(gap_from)}`,
        ]),
        "No failed syncs or gaps.",
      ),
    ),
  );

/** Such as "3d 4h 12m", without the days or hours if there are none yet. */
function uptime(since) {
  const minutes = Math.max(0, Math.floor((Date.now() - since) / 60_000));
  const parts = [
    [Math.floor(minutes / 1440), "d"],
    [Math.floor(minutes / 60) % 24, "h"],
    [minutes % 60, "m"],
  ];
  const first = parts.findIndex(([count]) => count > 0);
  return parts
    .slice(first)
    .map(([count, unit], index) => [
      `${index ? " " : ""}${count}`,
      el("span", { class: "unit" }, unit),
    ]);
}

const system = ({ started_at, python, sqlite, schema, database_bytes, backups }) =>
  section(
    "System",
    el(
      "div",
      { class: "tiles boxes" },
      tile(
        "Uptime",
        uptime(started_at),
        `Since ${formatTime(started_at)}, ${formatDate(started_at)}`,
      ),
      tile("Database", size(database_bytes), "All songs and plays"),
      tile("Backups", backups.length, size(backups.reduce((sum, { bytes }) => sum + bytes, 0))),
      tile("Schema", schema, "Database version"),
      tile("Python", python, "Runs the app"),
      tile("SQLite", sqlite, "Runs the database"),
    ),
    el(
      "details",
      {},
      el("summary", {}, "Show the backups"),
      panel(
        table(
          ["File", "Size"],
          backups.map(({ name, bytes }) => [name, size(bytes)]),
          "No backups yet.",
        ),
      ),
    ),
  );

const LEVELS = { WARNING: "warning", ERROR: "error", CRITICAL: "error" };

function log(lines) {
  const problems = el("input", { type: "checkbox", checked: true, onchange: () => fill() });
  const body = el("div", { class: "log" });
  const fill = () => {
    const shown = lines.filter(({ level }) => !problems.checked || level !== "INFO");
    const latest = table(
      ["Time", "Level", "Message"],
      shown.map(({ time, level, text }) => [
        formatSeconds(time),
        el("span", { class: `level ${LEVELS[level] ?? ""}` }, level),
        el("span", { class: "log-text" }, text),
      ]),
      "Nothing to show.",
    );
    patch(body, el("div", { class: "log" }, latest));
  };
  fill();
  return {
    node: section(
      "Log",
      panel(
        el(
          "div",
          { class: "log-options" },
          el(
            "span",
            { class: "muted" },
            "The latest 200 lines since the app started, newest first",
          ),
          el("label", { class: "switch" }, "Only warnings and errors", problems),
        ),
        body,
      ),
    ),
    update(next) {
      lines = next;
      fill();
    },
  };
}

/** A section without anything to keep, so it is made again and compared. */
function plain(build, data) {
  const node = build(data);
  return { node, update: (next) => patch(node, build(next)) };
}

let sections;
let updatedAt;
let loading;

async function load() {
  try {
    const report = await api("admin/debug");
    const data = { ...report, blocks: report.spotify.blocks };
    if (sections) {
      for (const [name, { update }] of Object.entries(sections)) update(data[name]);
    } else {
      sections = {
        songs: plain(songs, data.songs),
        requests: requests(data.requests),
        spotify: plain(spotify, data.spotify),
        blocks: plain(blocks, data.blocks),
        syncs: plain(syncs, data.syncs),
        system: plain(system, data.system),
        log: log(data.log),
      };
      for (const [tab, { sections: names = [] }] of Object.entries(TABS)) {
        panes[tab].append(...names.map((name) => sections[name].node));
      }
    }
    updatedAt = Date.now();
    updated.className = "muted";
    updated.textContent = `Updated ${secondsFormat.format(updatedAt)}`;
  } catch (error) {
    // The old data stays, and the next update tries again.
    console.error(error);
    const since = updatedAt ? ` Not updated since ${secondsFormat.format(updatedAt)}.` : "";
    updated.className = "error";
    updated.textContent = error.message + since;
  }
}

/** One update at a time, also if the app is slow. */
function refresh() {
  loading ??= load().finally(() => {
    loading = undefined;
  });
  return loading;
}

const refreshIfVisible = () => document.hidden || refresh();
setInterval(refreshIfVisible, REFRESH);
document.addEventListener("visibilitychange", refreshIfVisible);
showTab();
refresh();
