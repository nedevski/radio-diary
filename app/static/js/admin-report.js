// The sections of the admin page that update themselves: how the matching is going, the requests to
// other services, and why something does not work.

import { requestsChart } from "./chart.js";
import { el, note, panel, section, table, tile } from "./dom.js";
import {
  formatDate,
  formatDuration,
  formatEnd,
  formatLogTime,
  formatMoment,
  formatNumber,
  formatShortDate,
  formatTime,
  percent,
} from "./format.js";
import { fromServer, t } from "./i18n.js";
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

const size = (bytes) =>
  `${formatNumber(bytes / 1_000_000, { minimumFractionDigits: 1, maximumFractionDigits: 1 })} MB`;

/** The number of songs with a status, and a link to the song list, which shows all their plays. */
const stateTile = (state, count) =>
  tile(
    [shape(state), STATES[state][0]],
    formatNumber(count),
    count ? el("a", { href: `plays?status=${state}` }, t("Show songs")) : t("None"),
  );

function songs({ total, matched, with_spotify, states }) {
  const share = (count) =>
    total ? t("{share} of all songs", { share: percent(count, total) }) : t("No songs yet");
  return section(
    t("Songs"),
    el(
      "div",
      { class: "tiles three" },
      tile(t("Total"), formatNumber(total), t("Different songs")),
      tile(t("Matched"), formatNumber(matched), share(matched)),
      tile(t("With Spotify link"), formatNumber(with_spotify), share(with_spotify)),
    ),
    el("h3", {}, t("Not complete")),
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
  if (!configured) return [t("No keys"), t("Set them in .env")];
  if (blocked_until)
    return [t("Blocked"), t("Until {moment}", { moment: formatEnd(blocked_until) })];
  if (error) return [t("Problem"), fromServer(error)];
  return [t("Working"), t("Songs can be looked up"), true];
}

function spotify({ requests, pending, ...status }) {
  const [state, note, works] = spotifyState(status);
  const light = el("i", { class: `light${works ? "" : " problem"}` });
  return section(
    t("Spotify and Deezer"),
    el(
      "div",
      { class: "tiles four" },
      tile(t("Spotify status"), [light, state], note),
      tile(
        t("Pending on Spotify"),
        formatNumber(pending.songs),
        pending.songs
          ? t("Songs, up to {count} requests", { count: formatNumber(pending.max_requests) })
          : t("No songs to look up"),
      ),
      tile(t("Spotify requests"), formatNumber(requests.Spotify), t("Last 24 hours")),
      tile(t("Deezer requests"), formatNumber(requests.Deezer), t("Last 24 hours")),
    ),
  );
}

const blocks = (list) =>
  section(
    t("Spotify blocks"),
    tablePanel(
      [t("Started"), t("Until"), t("Length"), t("Reason"), t("Requests, 24 hours before")],
      list.map((block) => [
        formatLogTime(block.started_at),
        formatLogTime(block.ends_at),
        formatDuration((block.ends_at - block.started_at) / 60_000),
        fromServer(block.reason) ?? t("Not given"),
        block.requests === null ? t("Unknown") : formatNumber(block.requests),
      ]),
      t("Spotify has not blocked the app."),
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
    days &&
    el(
      "span",
      { class: "muted" },
      ` · ${t("{count} a day", { count: formatNumber(Math.round(count / days)) })}`,
    );
  return el(
    "ul",
    { class: "request-totals" },
    el("li", {}, `${t("Total")} `, el("strong", {}, formatNumber(total)), average(total)),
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
    blocks !== undefined &&
      el("li", {}, `${t("Spotify blocks")} `, el("strong", {}, formatNumber(blocks))),
  );
}

/** One graph with its totals. */
function requestGraph(title, data, services, tick) {
  const chart = requestsChart({
    bars: data.bars,
    services,
    colors: SERVICE_COLORS,
    tick,
    label: t("Requests, {period}. The totals are below.", { period: title.toLowerCase() }),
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
  const lastDay = requestGraph(t("Last 24 hours"), day, services, someHours);
  const lastWeek = requestGraph(t("Last 7 days"), week, services, midnight);
  return {
    node: section(
      t("Requests to other services"),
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
    t("Sync problems"),
    tablePanel(
      [t("Time"), t("Station"), t("Problem")],
      runs.map(({ ran_at, station, error, gap_from, gap_to }) => [
        formatLogTime(ran_at),
        station,
        fromServer(error) ??
          t("Songs may be missing for {duration}, from {moment}", {
            duration: formatDuration((gap_to - gap_from) / 60_000),
            moment: formatMoment(gap_from),
          }),
      ]),
      t("No failed syncs or gaps."),
    ),
  );

/** Such as "3d 4h 12m", without the days or hours if there are none yet. */
function uptime(since) {
  const minutes = Math.max(0, Math.floor((Date.now() - since) / 60_000));
  const parts = [
    [Math.floor(minutes / 1440), t("d")],
    [Math.floor(minutes / 60) % 24, t("h")],
    [minutes % 60, t("m")],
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
    t("System"),
    el(
      "div",
      { class: "tiles" },
      tile(
        t("Uptime"),
        uptime(started_at),
        t("Since {time}, {date}", {
          time: formatTime(started_at),
          date: formatDate(started_at),
        }),
      ),
      tile(t("Database"), size(database_bytes), t("All songs and plays")),
      tile(
        t("Backups"),
        formatNumber(backups.length),
        size(backups.reduce((sum, { bytes }) => sum + bytes, 0)),
      ),
      tile(t("Schema"), schema, t("Database version")),
      tile("Python", python, t("Runs the app")),
      tile("SQLite", sqlite, t("Runs the database")),
    ),
    el(
      "details",
      {},
      el("summary", {}, t("Show the backups")),
      tablePanel(
        [t("File"), t("Size")],
        backups.map(({ name, bytes }) => [name, size(bytes)]),
        t("No backups yet."),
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
      [t("Time"), t("Level"), t("Message")],
      shown.map(({ time, level, text }) => [
        formatLogTime(time),
        el("span", { class: `level ${LEVELS[level] ?? ""}` }, level),
        el("span", { class: "log-text" }, text),
      ]),
      t("Nothing to show."),
    );
    if (shown.length) latest.classList.add("tall");
    patch(body, el("div", {}, latest));
  };
  fill();
  return {
    node: section(
      t("Log"),
      panel(
        el(
          "div",
          { class: "log-options" },
          el(
            "span",
            { class: "muted" },
            t("The latest 200 lines since the app started, newest first"),
          ),
          el("label", { class: "switch" }, t("Only warnings and errors"), problems),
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
