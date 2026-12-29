import {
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

const SHOW_IDS = "plays.show-ids";
const filters = { station: params.get("station") ?? "", day: params.get("day") ?? "" };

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
const showIds = el("input", {
  type: "checkbox",
  role: "switch",
  checked: localStorage.getItem(SHOW_IDS) === "true",
  onchange: () => {
    localStorage.setItem(SHOW_IDS, showIds.checked);
    updateIds();
  },
});
const updateIds = () => results.classList.toggle("show-ids", showIds.checked);
updateIds();

main.classList.add("narrow");
main.append(
  el("h1", {}, "Songs"),
  el(
    "div",
    { class: "filters" },
    station,
    el("div", { class: "group" }, previous, day, next),
    anyDay,
    el("label", { class: "switch show-ids" }, "Show IDs", showIds),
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

function ids(radioId, song) {
  const known = [
    ["Radio", radioId],
    ["ISRC", song.isrc],
    ["Spotify", song.spotify_id],
    ["Deezer", !song.spotify_id && song.deezer_id],
  ].filter(([, id]) => id);
  return el(
    "td",
    { class: "ids" },
    known.map(([label, id]) => el("span", {}, `${label} `, el("code", {}, id))),
  );
}

function row({ started_at, station_id: id, station: name, radio_id, radio_name, song }) {
  return el(
    "tr",
    {},
    el("td", { class: "time muted" }, formatTime(started_at)),
    isOwner && el("td", { class: "star" }, favouriteButton(song)),
    el("td", { class: "name", title: `On the radio: ${radio_name}` }, songName(song)),
    songElement(song, (current) => ids(radio_id, current)),
    el("td", { class: "station" }, stationName({ id, name })),
    el("td", {}, songLinks(song)),
  );
}

const dayRow = (name) =>
  el("tr", { class: "day" }, el("th", { colspan: isOwner ? 6 : 5, scope: "rowgroup" }, name));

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
      results.replaceChildren(el("p", { class: "muted" }, `No songs${when}.`));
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
