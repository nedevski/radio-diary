import {
  actionButton,
  addDays,
  api,
  el,
  favouriteButton,
  formatDay,
  formatLongDate,
  formatTime,
  iconButton,
  isOwner,
  loadMore,
  main,
  params,
  query,
  setParams,
  show,
  songElement,
  songLinks,
  songName,
  stationName,
  stationSelect,
  status,
} from "./common.js";

// The status of a match: its name in the filter, and what the dot means
const STATES = {
  waiting: ["Waiting for search", "Waiting to be looked up"],
  review: ["Needs manual review", "Not found, to be matched by hand"],
  weak: ["Weak match", "Uncertain match, please check it"],
  no_link: ["Spotify link missing", "Matched, but not looked up on Spotify yet"],
  not_on_spotify: ["Not on Spotify", "Matched, but not found on Spotify"],
  no_match: ["No match", "Marked as having no match"],
  complete: ["Complete", null], // without a dot
};
const wanted = params.get("status");
const filters = {
  station: params.get("station") ?? "",
  day: params.get("day") ?? "",
  status: isOwner && Object.hasOwn(STATES, wanted ?? "") ? wanted : "",
};

const station = stationSelect(filters.station, () => change({ station: station.value }));
const day = el("input", {
  type: "date",
  max: status.today,
  "aria-label": "Day",
  onchange: () => change({ day: day.value }),
});
const previous = iconButton("chevron-left", "Previous day", () => move(-1));
const next = iconButton("chevron-right", "Next day", () => move(1));
const anyDay = el(
  "button",
  { type: "button", class: "any-day", onclick: () => change({ day: "" }) },
  "All days",
);
const results = el("section", {});
const state = el(
  "select",
  { "aria-label": "Status", onchange: () => change({ status: state.value }) },
  el("option", { value: "" }, "All statuses"),
  Object.entries(STATES).map(([value, [name]]) =>
    el("option", { value, selected: value === filters.status }, name),
  ),
);

main.classList.add("narrow");
main.append(
  el("h1", {}, "Songs"),
  el(
    "div",
    { class: "filters" },
    station,
    isOwner && state,
    el("div", { class: "group" }, previous, day, next),
    anyDay,
    actionButton("Refresh", () => load(), { class: "refresh" }),
  ),
  results,
);

function change(values) {
  Object.assign(filters, values);
  setParams(filters);
  load();
}

function move(days) {
  change({ day: addDays(filters.day || status.today, days) });
}

/** The status of the match. It keeps its place without a dot, so that the times are aligned. */
function dot(song) {
  const meaning = STATES[song.state]?.[1];
  return el("span", {
    class: `state ${song.state}`,
    title: meaning,
    role: meaning && "img",
    "aria-label": meaning,
  });
}

function row({ started_at, station_id: id, station: name, radio_name, song }) {
  return el(
    "tr",
    {},
    el("td", { class: "time muted" }, songElement(song, dot), formatTime(started_at)),
    isOwner && el("td", { class: "star" }, favouriteButton(song)),
    el("td", { class: "name", title: `On the radio: ${radio_name}` }, songName(song)),
    el("td", { class: "station" }, stationName({ id, name })),
    el("td", {}, songLinks(song)),
  );
}

const dayRow = (name) =>
  el("tr", { class: "day" }, el("th", { colspan: isOwner ? 5 : 4, scope: "rowgroup" }, name));

let request = 0;

async function load() {
  const current = ++request;
  day.value = filters.day;
  next.disabled = !filters.day || filters.day >= status.today;
  anyDay.disabled = !filters.day;

  await show(results, async () => {
    const body = el("tbody");
    const fetchPage = (before) => api(`plays${query({ ...filters, before })}`);

    const page = await fetchPage();
    if (current !== request) return; // the filters changed in the meantime
    if (!page.plays.length) {
      const when = filters.day ? ` on ${formatDay(filters.day)}` : " yet";
      const which = filters.status ? " with this status" : "";
      results.replaceChildren(el("p", { class: "muted" }, `No songs${which}${when}.`));
      return;
    }
    let lastDay;
    const footer = loadMore(page, fetchPage, ({ plays }) => {
      for (const play of plays) {
        const name = formatLongDate(play.started_at);
        if (name !== lastDay) body.append(dayRow(name));
        lastDay = name;
        body.append(row(play));
      }
    });
    results.replaceChildren(
      el("div", { class: filters.station ? "plays one-station" : "plays" }, el("table", {}, body)),
      footer,
    );
  });
}

load();
