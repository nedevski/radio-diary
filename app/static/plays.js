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
  status,
} from "./common.js";
import { choice, dateField, stationChoice } from "./fields.js";
import { searchField } from "./search.js";
import { STATES, shape, songState } from "./states.js";

const wanted = params.get("status");
const filters = {
  station: params.get("station") ?? "",
  day: params.get("day") ?? "",
  q: params.get("q") ?? "",
  artist: params.get("artist") ?? "",
  song: params.get("song") ?? "",
  status: isOwner && Object.hasOwn(STATES, wanted ?? "") ? wanted : "",
};

// Only one of these at a time
const search = searchField({
  onsearch: (q) => change({ q, artist: "", song: "" }),
  onchoose: (chosen) => change({ q: "", artist: "", song: "", ...chosen }),
});
const station = stationChoice(filters.station, (value) => change({ station: value }));
const day = dateField("Day", (value) => change({ day: value }));
const previous = iconButton("chevron-left", "Previous day", () => move(-1));
const next = iconButton("chevron-right", "Next day", () => move(1));
const anyDay = el(
  "button",
  { type: "button", class: "any-day", onclick: () => change({ day: "" }) },
  "All days",
);
const results = el("section", {});
const state = choice(
  "Status",
  [["", ["All statuses"]], ...Object.entries(STATES)].map(([value, [text]]) => ({
    value,
    text,
    content: () => el("span", { class: "state-name" }, shape(value || "all"), text),
  })),
  filters.status,
  (value) => change({ status: value }),
);

main.classList.add("narrow");
main.append(
  el("h1", {}, "History"),
  el(
    "div",
    { class: "filters" },
    search.node,
    station.node,
    isOwner && state.node,
    el("div", { class: "group" }, previous, day.node, next),
    anyDay,
    actionButton("Refresh", () => load(), { class: "refresh" }),
  ),
  results,
);

const isSearch = () => Boolean(filters.q || filters.artist || filters.song);

function change(values) {
  Object.assign(filters, values);
  setParams(filters);
  load();
}

function move(days) {
  change({ day: addDays(filters.day || status.today, days) });
}

function row({ started_at, station_id: id, station: name, radio_name, song }) {
  return el(
    "tr",
    {},
    el("td", { class: "time muted" }, songElement(song, songState), formatTime(started_at)),
    isOwner && el("td", { class: "star" }, favouriteButton(song)),
    el("td", { class: "name", title: `On the radio: ${radio_name}` }, songName(song)),
    el("td", { class: "station" }, stationName({ id, name })),
    el("td", {}, songLinks(song)),
  );
}

const dayRow = (name) =>
  el("tr", { class: "day" }, el("th", { colspan: isOwner ? 5 : 4, scope: "rowgroup" }, name));

let request = 0;
let first = true; // the address may have a search, whose name comes with the answer

async function load() {
  const current = ++request;
  day.value = filters.day;
  next.disabled = !filters.day || filters.day >= status.today;
  anyDay.disabled = !filters.day;
  search.filtered = isSearch();

  await show(results, async () => {
    const body = el("tbody");
    const fetchPage = (before) => api(`plays${query({ ...filters, before })}`);

    const page = await fetchPage();
    if (current !== request) return; // the filters changed in the meantime
    const name = filters.q || page.chosen;
    if (first && name) search.set(name);
    first = false;
    if (!page.plays.length) {
      const what = isSearch() ? `Nothing found for “${name ?? filters.artist}”` : "No songs";
      const where = filters.station ? " on this station" : "";
      const which = filters.status ? " with this status" : "";
      const when = filters.day ? ` on ${formatDay(filters.day)}` : isSearch() ? "" : " yet";
      const text = `${what}${where}${which}${when}.`;
      results.replaceChildren(el("p", { class: "muted" }, text));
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
