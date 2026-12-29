import {
  actionButton,
  addDays,
  api,
  el,
  formatDate,
  formatDay,
  formatTime,
  main,
  params,
  query,
  setParams,
  show,
  songLinks,
  songName,
  stationSelect,
  status,
} from "./common.js";

const filters = { station: params.get("station") ?? "", day: params.get("day") ?? "" };

const station = stationSelect(filters.station, () => change({ station: station.value }));
const day = el("input", {
  type: "date",
  max: status.today,
  onchange: () => change({ day: day.value }),
});
const previous = el("button", { type: "button", onclick: () => move(-1) }, "‹ Previous day");
const next = el("button", { type: "button", onclick: () => move(1) }, "Next day ›");
const anyDay = el("button", { type: "button", onclick: () => change({ day: "" }) }, "All days");
const results = el("section", { class: "card" });

main.append(
  el("h1", {}, "Songs"),
  el(
    "div",
    { class: "filters" },
    el("label", {}, "Station ", station),
    el("label", {}, "Day ", day),
    previous,
    next,
    anyDay,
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

function row({ started_at, station: name, radio_id, radio_name, song }) {
  const ids = [
    ["Radio", radio_id],
    ["ISRC", song.isrc],
    ["Spotify", song.spotify_id],
  ].filter(([, id]) => id);
  return el(
    "tr",
    {},
    el(
      "td",
      { class: "time" },
      formatTime(started_at),
      !filters.day && el("small", { class: "muted" }, formatDate(started_at)),
    ),
    el("td", {}, name),
    el("td", { title: `On the radio: ${radio_name}` }, songName(song)),
    el("td", {}, songLinks(song)),
    el(
      "td",
      { class: "ids muted" },
      ids.map(([label, id]) => el("span", {}, `${label} `, el("code", {}, id))),
    ),
  );
}

let request = 0;

async function load() {
  const current = ++request;
  day.value = filters.day;
  next.disabled = !filters.day || filters.day >= status.today;
  anyDay.disabled = !filters.day;

  await show(results, async () => {
    const body = el("tbody");
    const footer = el("div", { class: "more" });
    const fetchPage = (before) => api(`plays${query({ ...filters, before })}`);

    const add = (page) => {
      body.append(...page.plays.map(row));
      footer.replaceChildren(
        page.next
          ? actionButton("Load more", async () => add(await fetchPage(page.next)))
          : el("span", { class: "muted" }, "That's everything."),
      );
    };

    const page = await fetchPage();
    if (current !== request) return; // the filters changed in the meantime
    if (!page.plays.length) {
      const when = filters.day ? ` on ${formatDay(filters.day)}` : " yet";
      results.replaceChildren(el("p", { class: "muted" }, `No songs${when}.`));
      return;
    }
    add(page);
    results.replaceChildren(
      el(
        "div",
        { class: "scroll" },
        el(
          "table",
          { class: "stack" },
          el(
            "thead",
            {},
            el(
              "tr",
              {},
              ["Time", "Station", "Song", "Listen", "IDs"].map((name) =>
                el("th", { scope: "col" }, name),
              ),
            ),
          ),
          body,
        ),
      ),
      footer,
    );
  });
}

load();
