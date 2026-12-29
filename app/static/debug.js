// For the owner: why something does not work.

import {
  actionButton,
  api,
  el,
  formatMoment,
  formatNumber,
  formatSeconds,
  main,
  plural,
  show,
} from "./common.js";

const content = el("div", { class: "stack-gap" });
main.append(
  el(
    "div",
    { class: "section-title" },
    el("h1", {}, "Debug"),
    actionButton("Refresh", () => load()),
  ),
  content,
);

const size = (bytes) => `${(bytes / 1_000_000).toFixed(1)} MB`;

function duration(from, to) {
  const minutes = Math.max(1, Math.round((to - from) / 60_000));
  const hours = Math.floor(minutes / 60);
  return hours ? `${hours} h ${minutes % 60} min` : `${minutes} min`;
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

function spotify({ configured, error, blocked_until, requests, pending, blocks }) {
  let state = "Working";
  if (!configured) state = "No keys in .env";
  else if (blocked_until) state = `Blocked until ${formatMoment(blocked_until)}`;
  else if (error) state = error;
  return section(
    "Spotify",
    table(
      ["Status", "Requests, last 24 hours", "Waiting songs"],
      [[state, formatNumber(requests), formatNumber(pending)]],
    ),
    el("h3", {}, "Blocks"),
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
  const problems = el("input", { type: "checkbox", onchange: () => fill() });
  const body = el("div");
  const fill = () => {
    const shown = lines.filter(({ level }) => !problems.checked || level !== "INFO");
    body.replaceChildren(
      table(
        ["Time", "Level", "Message"],
        shown.map(({ time, level, text }) => [
          formatSeconds(time),
          level,
          el("span", { class: "log-text" }, text),
        ]),
        "Nothing to show.",
      ),
    );
  };
  fill();
  return section(
    "Log",
    el("p", { class: "muted" }, "The latest 200 lines since the app started, newest first."),
    el("label", {}, problems, " Only warnings and errors"),
    body,
  );
}

const load = () =>
  show(content, async () => {
    const data = await api("admin/debug");
    content.replaceChildren(
      spotify(data.spotify),
      syncs(data.syncs),
      system(data.system),
      log(data.log),
    );
  });

load();
