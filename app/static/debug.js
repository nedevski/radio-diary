// For the owner: why something does not work.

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
  plural,
  secondsFormat,
} from "./common.js";

const REFRESH = 10_000;
const content = el("div", { class: "stack-gap" });
const updated = el("span", { class: "muted" }, "Loading…");
main.append(
  el(
    "div",
    { class: "section-title" },
    el("h1", {}, "Debug"),
    el(
      "div",
      { class: "updated" },
      updated,
      actionButton("Refresh", () => refresh()),
    ),
  ),
  content,
);

const size = (bytes) => `${(bytes / 1_000_000).toFixed(1)} MB`;

function duration(from, to) {
  const minutes = Math.max(1, Math.round((to - from) / 60_000));
  const hours = Math.floor(minutes / 60);
  return hours ? `${hours} h ${minutes % 60} min` : `${minutes} min`;
}

/**
 * Change only what is different, so that an update keeps the scroll position, open details and
 * selected text. Attributes are not compared.
 */
function patch(node, next) {
  if (node.nodeName !== next.nodeName) {
    node.replaceWith(next);
  } else if (node.nodeType === Node.TEXT_NODE) {
    if (node.data !== next.data) node.data = next.data;
  } else {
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

const songs = ({ total, matched, unmatched, pending, no_match, with_spotify, waiting }) =>
  section(
    "Songs",
    table(
      [
        "Total",
        "Matched",
        "Need matching by hand",
        "Waiting to be matched",
        "Marked as no match",
        "With a Spotify link",
      ],
      [[total, matched, unmatched, pending, no_match, with_spotify].map(formatNumber)],
    ),
    el("h3", {}, "Waiting for Spotify"),
    table(
      ["Not found on Deezer", "Weak match on Deezer", "Only the link missing"],
      [[waiting.not_on_deezer, waiting.weak, waiting.without_link].map(formatNumber)],
    ),
  );

function spotify({ configured, error, blocked_until, requests, blocks }) {
  let state = "Working";
  if (!configured) state = "No keys in .env";
  else if (blocked_until) state = `Blocked until ${formatMoment(blocked_until)}`;
  else if (error) state = error;
  return section(
    "Spotify and Deezer",
    table(
      ["Spotify status", "Spotify requests, last 24 hours", "Deezer requests, last 24 hours"],
      [[state, formatNumber(requests.Spotify), formatNumber(requests.Deezer)]],
    ),
    el("h3", {}, "Spotify blocks"),
    table(
      ["Started", "Until", "Length", "Reason", "Requests, 24 hours before"],
      blocks.map((block) => [
        formatSeconds(block.started_at),
        formatSeconds(block.ends_at),
        duration(block.started_at, block.ends_at),
        block.reason ?? "Not given",
        block.requests === null ? "Unknown" : formatNumber(block.requests),
      ]),
      "Spotify has not blocked the app.",
    ),
  );
}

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
    node: el("div", {}, el("h3", {}, title), chart.container, totals),
    update(next) {
      chart.update(next.bars);
      patch(totals, requestTotals(next, services));
    },
  };
}

function requests({ services, day, week }) {
  const everyThreeHours = (moment) => {
    const time = formatTime(moment);
    return time.endsWith(":00") && Number(time.slice(0, 2)) % 3 === 0 ? time : "";
  };
  const midnight = (moment) =>
    formatTime(moment) === "00:00" ? formatDate(moment).replace(/ \d{4}$/, "") : "";
  const lastDay = requestGraph("Last 24 hours", day, services, everyThreeHours);
  const lastWeek = requestGraph("Last 7 days", week, services, midnight);
  return {
    node: section(
      "Requests to other services",
      el("div", { class: "columns" }, lastDay.node, lastWeek.node),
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
  );

const system = ({ started_at, python, sqlite, schema, database_bytes, backups }) =>
  section(
    "System",
    table(
      ["Started", "Database", "Schema", "Python", "SQLite"],
      [[formatSeconds(started_at), size(database_bytes), schema, python, sqlite]],
    ),
    el(
      "details",
      {},
      el("summary", {}, plural(backups.length, "backup")),
      table(
        ["File", "Size"],
        backups.map(({ name, bytes }) => [name, size(bytes)]),
        "No backups yet.",
      ),
    ),
  );

function log(lines) {
  const problems = el("input", { type: "checkbox", checked: true, onchange: () => fill() });
  const body = el("div");
  const fill = () => {
    const shown = lines.filter(({ level }) => !problems.checked || level !== "INFO");
    const latest = table(
      ["Time", "Level", "Message"],
      shown.map(({ time, level, text }) => [
        formatSeconds(time),
        level,
        el("span", { class: "log-text" }, text),
      ]),
      "Nothing to show.",
    );
    patch(body, el("div", {}, latest));
  };
  fill();
  return {
    node: section(
      "Log",
      el("p", { class: "muted" }, "The latest 200 lines since the app started, newest first."),
      el("label", {}, problems, " Only warnings and errors"),
      body,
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
    const data = await api("admin/debug");
    if (sections) {
      for (const [name, { update }] of Object.entries(sections)) update(data[name]);
    } else {
      sections = {
        songs: plain(songs, data.songs),
        requests: requests(data.requests),
        spotify: plain(spotify, data.spotify),
        syncs: plain(syncs, data.syncs),
        system: plain(system, data.system),
        log: log(data.log),
      };
      content.replaceChildren(...Object.values(sections).map(({ node }) => node));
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
refresh();
