// History: every play, with a search and filters that are kept in the address.

import { api, params, query, setParams } from "../api.js";
import { actionButton, el, iconButton, loadMore, main, note, pageHeader, show } from "../dom.js";
import { choice, dateField, stationChoice } from "../fields.js";
import { addDays, formatDay, formatLongDate, formatTime } from "../format.js";
import { t } from "../i18n.js";
import { searchField } from "../search.js";
import { songElement, songRow, songRows } from "../songs.js";
import { STATES, shape, songState } from "../states.js";
import { isOwner, stationName, status } from "../status.js";

const get = (name) => params.get(name) ?? "";
const filters = {
  station: get("station"),
  day: get("day"),
  q: get("q"),
  artist: get("artist"),
  song: get("song"),
  status: isOwner && Object.hasOwn(STATES, get("status")) ? get("status") : "",
};

// Only one of these at a time
const search = searchField({
  onsearch: (q) => change({ q, artist: "", song: "" }),
  onchoose: (chosen) => change({ q: "", artist: "", song: "", ...chosen }),
});
const station = stationChoice(filters.station, (value) => change({ station: value }));
const state = choice(
  t("Status"),
  [["", [t("All statuses")]], ...Object.entries(STATES)].map(([value, [text]]) => ({
    value,
    text,
    content: () => el("span", { class: "state-name" }, shape(value || "all"), text),
  })),
  filters.status,
  (value) => change({ status: value }),
);
const day = dateField(t("Day"), (value) => change({ day: value }));
const previous = iconButton("chevron-left", t("Previous day"), () => move(-1));
const next = iconButton("chevron-right", t("Next day"), () => move(1));
const anyDay = el(
  "button",
  { type: "button", class: "any-day", onclick: () => change({ day: "" }) },
  t("All days"),
);
const results = el("section");

main.classList.add("narrow");
main.append(
  pageHeader(t("History"), {
    below: el(
      "div",
      { class: "filters history-filters" },
      search.node,
      station.node,
      isOwner && state.node,
      el("div", { class: "group" }, previous, day.node, next),
      anyDay,
      actionButton(t("Refresh"), () => load(), { class: "refresh" }),
    ),
  }),
  results,
);

const isSearch = () => Boolean(filters.q || filters.artist || filters.song);

function change(values) {
  Object.assign(filters, values);
  setParams(filters);
  load();
}

const move = (days) => change({ day: addDays(filters.day || status.today, days) });

const row = ({ started_at, station_id: id, station: name, radio_name, song }) =>
  songRow(song, {
    before: [songElement(song, songState), formatTime(started_at)],
    details: !filters.station && stationName({ id, name }),
    hint: t("On the radio: {name}", { name: radio_name }),
  });

/** Such as "Nothing found for “grafa” on this station on 30 Dec 2026." */
function nothingFound(name) {
  const text = [
    isSearch() ? t("Nothing found for “{name}”", { name: name ?? filters.artist }) : t("No songs"),
    filters.station && t("on this station"),
    filters.status && t("with this status"),
    filters.day && t("on {day}", { day: formatDay(filters.day) }),
    !filters.day && !isSearch() && t("yet"),
  ]
    .filter(Boolean)
    .join(" ");
  return note(text.endsWith(".") ? text : `${text}.`); // as in "30.12.2026 г."
}

let request = 0;
let first = true; // the address may have a search, whose name comes with the answer

async function load() {
  const current = ++request;
  day.value = filters.day;
  next.disabled = !filters.day || filters.day >= status.today;
  anyDay.disabled = !filters.day;
  search.filtered = isSearch();

  await show(results, async () => {
    const fetchPage = (before) => api(`plays${query({ ...filters, before })}`);
    const page = await fetchPage().catch((error) => {
      if (current === request) throw error;
    });
    if (current !== request) return; // the filters changed in the meantime
    const name = filters.q || page.chosen;
    if (first && name) search.set(name);
    first = false;
    if (!page.plays.length) {
      results.replaceChildren(nothingFound(name));
      return;
    }
    const list = songRows();
    let lastDay;
    const footer = loadMore(page, fetchPage, ({ plays }) => {
      for (const play of plays) {
        const name = formatLongDate(play.started_at);
        if (name !== lastDay) list.append(el("li", { class: "day" }, el("h2", {}, name)));
        lastDay = name;
        list.append(row(play));
      }
    });
    results.replaceChildren(list, footer);
  });
}

load();
