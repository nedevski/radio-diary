// The sections of the admin page that update themselves: how the matching is going, the requests to
// other services, and why something does not work.

import { requestsChart } from "./chart.js";
import { el, note, panel, section, table, tile } from "./dom.js";
import {
  formatDate,
  formatDuration,
  formatLogTime,
  formatMoment,
  formatNumber,
  formatShortDate,
  formatTime,
  percent,
} from "./format.js";
import { STATES, shape } from "./states.js";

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

/** A table, or a text if there are no rows. */
const tableOrNote = (names, rows, none) =>
  rows.length ? table(names, rows, { stacked: true }).node : note(none);
const tablePanel = (...options) => panel(tableOrNote(...options));

const size = (bytes) => `${(bytes / 1_000_000).toFixed(1)} MB`;

/** The number of songs with a status, and a link to the song list, which shows all their plays. */
const stateTile = (state, count) =>
  tile(
    [shape(state), STATES[state][0]],
    formatNumber(count),
    count ? el("a", { href: `plays?status=${state}` }, "Show songs") : "None",
  );

function songs({ total, matched, with_spotify, states }) {
  const share = (count) => (total ? `${percent(count, total)} of all songs` : "No songs yet");
  return section(
    "Songs",
    el(
      "div",
      { class: "tiles three" },
      tile("Total", formatNumber(total), "Different songs"),
      tile("Matched", formatNumber(matched), share(matched)),
      tile("With Spotify link", formatNumber(with_spotify), share(with_spotify)),
    ),
    el("h3", {}, "Not complete"),
    el(
      "div",
      { class: "tiles three states" },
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

function spotify({ requests, pending, ...status }) {
  const [state, note] = spotifyState(status);
  const light = el("i", { class: `light${state === "Working" ? "" : " problem"}` });
  return section(
    "Spotify and Deezer",
    el(
      "div",
      { class: "tiles four" },
      tile("Spotify status", [light, state], note),
      tile(
        "Pending on Spotify",
        formatNumber(pending.songs),
        pending.songs
          ? `Songs, up to ${formatNumber(pending.max_requests)} requests`
          : "No songs to look up",
      ),
      tile("Spotify requests", formatNumber(requests.Spotify), "Last 24 hours"),
      tile("Deezer requests", formatNumber(requests.Deezer), "Last 24 hours"),
    ),
  );
}

const blocks = (list) =>
  section(
    "Spotify blocks",
    tablePanel(
      ["Started", "Until", "Length", "Reason", "Requests, 24 hours before"],
      list.map((block) => [
        formatLogTime(block.started_at),
        formatLogTime(block.ends_at),
        formatDuration((block.ends_at - block.started_at) / 60_000),
        block.reason ?? "Not given",
        block.requests === null ? "Unknown" : formatNumber(block.requests),
      ]),
      "Spotify has not blocked the app.",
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
    const step = narrow ? 6 : 3;
    return time.endsWith(":00") && Number(time.slice(0, 2)) % step === 0 ? time : "";
  };
  // Every day, or every second day if there is less room
  const midnight = (moment, narrow) =>
    formatTime(moment) === "00:00" && !(narrow && Math.round(moment / 86_400_000) % 2)
      ? formatShortDate(moment)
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
    tablePanel(
      ["Time", "Station", "Problem"],
      runs.map(({ ran_at, station, error, gap_from, gap_to }) => [
        formatLogTime(ran_at),
        station,
        error ??
          `Songs may be missing for ${formatDuration((gap_to - gap_from) / 60_000)}, from ${formatMoment(gap_from)}`,
      ]),
      "No failed syncs or gaps.",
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
      { class: "tiles" },
      tile(
        "Uptime",
        uptime(started_at),
        `Since ${formatTime(started_at)}, ${formatDate(started_at)}`,
      ),
      tile("Database", size(database_bytes), "All songs and plays"),
      tile(
        "Backups",
        formatNumber(backups.length),
        size(backups.reduce((sum, { bytes }) => sum + bytes, 0)),
      ),
      tile("Schema", schema, "Database version"),
      tile("Python", python, "Runs the app"),
      tile("SQLite", sqlite, "Runs the database"),
    ),
    el(
      "details",
      {},
      el("summary", {}, "Show the backups"),
      tablePanel(
        ["File", "Size"],
        backups.map(({ name, bytes }) => [name, size(bytes)]),
        "No backups yet.",
      ),
    ),
  );

const LEVELS = { WARNING: "warning", ERROR: "error", CRITICAL: "error" };

function log(lines) {
  const problems = el("input", { type: "checkbox", checked: true, onchange: () => fill() });
  const body = el("div");
  const fill = () => {
    const shown = lines.filter(({ level }) => !problems.checked || level !== "INFO");
    const latest = tableOrNote(
      ["Time", "Level", "Message"],
      shown.map(({ time, level, text }) => [
        formatLogTime(time),
        el("span", { class: `level ${LEVELS[level] ?? ""}` }, level),
        el("span", { class: "log-text" }, text),
      ]),
      "Nothing to show.",
    );
    if (shown.length) latest.classList.add("tall");
    patch(body, el("div", {}, latest));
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
const plain = (build) => (data) => {
  const node = build(data);
  return { node, update: (next) => patch(node, build(next)) };
};

/** The sections by name. Each makes an element from its data, and can show newer data in it. */
export const SECTIONS = {
  songs: plain(songs),
  spotify: plain(spotify),
  requests,
  system: plain(system),
  blocks: plain(blocks),
  syncs: plain(syncs),
  log,
};
