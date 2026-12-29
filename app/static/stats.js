import { period, playsChart } from "./chart.js";
import {
  api,
  el,
  favouriteButton,
  formatDate,
  formatDay,
  formatNumber,
  loadMore,
  main,
  matchButton,
  params,
  percent,
  plural,
  query,
  rankedList,
  setParams,
  show,
  songLinks,
  songName,
  stationSelect,
  status,
} from "./common.js";

const RANGES = [
  // Value, name, name on phones
  ["week", "Week", "1W"],
  ["month", "Month", "1M"],
  ["3months", "3 months", "3M"],
  ["6months", "6 months", "6M"],
  ["year", "Year", "1Y"],
  ["lifetime", "Lifetime", "All"],
];
const SIZES = [
  ["day", "Daily"],
  ["week", "Weekly"],
  ["month", "Monthly"],
];
const WEEKDAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"];

const get = (name) => params.get(name) ?? "";
const filters = {
  station: get("station"),
  range: get("range") || (get("from") || get("to") ? "" : "month"),
  from: get("from"),
  to: get("to"),
  bucket: get("bucket"),
};

const station = stationSelect(filters.station, () => change({ station: station.value }));
const changeDates = () => change({ range: "", from: from.value, to: to.value, bucket: "" });
const from = el("input", { type: "date", max: status.today, onchange: changeDates });
const to = el("input", { type: "date", max: status.today, onchange: changeDates });
const choices = (options, onchoose) =>
  options.map(([value, name, short = name]) =>
    el(
      "button",
      { type: "button", "data-value": value, "aria-label": name, onclick: () => onchoose(value) },
      el("span", { class: "long" }, name),
      el("span", { class: "short" }, short),
    ),
  );
const ranges = el(
  "div",
  { class: "choices", role: "group", "aria-label": "Period" },
  choices(RANGES, (range) => change({ range, from: "", to: "", bucket: "" })),
);
const sizes = el(
  "div",
  { class: "choices", role: "group", "aria-label": "Bars" },
  choices(SIZES, (bucket) => change({ bucket })),
);

const overview = el("div", { class: "stack-gap" });
const songs = el("section", {});
const details = el("div", { class: "stack-gap" });

main.append(
  el("h1", {}, "Stats"),
  el(
    "div",
    { class: "filters" },
    station,
    ranges,
    el("div", { class: "dates" }, el("label", {}, "From ", from), el("label", {}, "to ", to)),
  ),
  overview,
  songs,
  details,
);

function change(values) {
  Object.assign(filters, values);
  setParams(filters);
  load();
}

function mark(group, value) {
  for (const button of group.children) {
    button.setAttribute("aria-pressed", button.dataset.value === value);
  }
}

function tile(label, name, { totals, previous }) {
  const value = totals[name];
  let comparison = null;
  if (previous) {
    const change = value - previous[name];
    const size = previous[name] ? percent(change, previous[name]) : formatNumber(change);
    const text = change ? `${change > 0 ? "▲" : "▼"} ${size}` : "No change";
    comparison = el(
      "span",
      {
        class: "muted",
        title: `${formatNumber(previous[name])} in ${period(previous.from, previous.to)}`,
      },
      `${text} from the previous ${plural(days(previous), "day")}`,
    );
  }
  return el(
    "div",
    { class: "tile" },
    el("span", { class: "muted" }, label),
    el("strong", {}, formatNumber(value)),
    comparison,
  );
}

const days = ({ from: first, to: last }) =>
  Math.round((new Date(last) - new Date(first)) / 86_400_000) + 1;

let request = 0;
let chart;

async function load() {
  const current = ++request;
  const isOld = () => current !== request;
  mark(ranges, filters.range);
  from.value = filters.from;
  to.value = filters.to;
  const { bucket, ...selection } = filters;

  await Promise.all([
    show(overview, async () => {
      const data = await api(`stats${query({ ...selection, bucket })}`);
      if (isOld()) return;
      from.value = data.from;
      to.value = data.to;
      mark(sizes, data.bucket);
      for (const button of sizes.children) {
        button.disabled = !data.allowed_buckets.includes(button.dataset.value);
      }
      chart?.destroy();
      chart = playsChart(data);
      overview.replaceChildren(
        el(
          "div",
          { class: "tiles" },
          tile("Plays", "plays", data),
          tile("Different songs", "songs", data),
          tile("Artists", "artists", data),
        ),
        el(
          "section",
          {},
          el(
            "div",
            { class: "section-title" },
            el("h2", {}, `Plays, ${period(data.from, data.to)}`),
            sizes,
          ),
          chart.container,
        ),
      );
    }),
    show(songs, async () => {
      const fetchPage = (offset) => api(`stats/songs${query({ ...selection, offset })}`);
      const page = await fetchPage();
      if (!isOld()) showSongs(page, fetchPage);
    }),
    show(details, async () => {
      const data = await api(`stats/details${query(selection)}`);
      if (isOld()) return;
      details.replaceChildren(
        el("div", { class: "columns" }, artists(data.artists), newSongs(data.new_songs)),
        heatmap(data.heatmap),
      );
    }),
  ]);
}

function showSongs(first, fetchPage) {
  const title = el("h2", {}, "Top songs");
  if (!first.songs.length) {
    songs.replaceChildren(title, el("p", { class: "muted" }, "No songs in this period."));
    return;
  }
  const list = rankedList();
  const footer = loadMore(first, fetchPage, (page) => {
    list.add(
      page.songs.map(({ song, plays }) => [
        songName(song),
        plays,
        songLinks(song),
        favouriteButton(song),
      ]),
    );
  });
  songs.replaceChildren(title, list.element, footer);
}

function artists(entries) {
  const list = rankedList();
  list.add(
    entries.map(({ artist, plays, songs: count }) => [
      el(
        "span",
        { class: "label" },
        el("span", { class: "title" }, artist),
        el("span", { class: "muted" }, plural(count, "song")),
      ),
      plays,
    ]),
  );
  return el(
    "section",
    {},
    el("h2", {}, "Top artists"),
    entries.length ? list.element : el("p", { class: "muted" }, "No artists in this period."),
  );
}

function newSongs({ available_from, count, songs: entries }) {
  let content;
  if (count === null) {
    const when = available_from ? ` from ${formatDay(available_from)}` : " after 30 days of data";
    content = el(
      "p",
      { class: "muted" },
      `Available${when}. Until then, almost every song is new.`,
    );
  } else if (!count) {
    content = el("p", { class: "muted" }, "No new songs in this period.");
  } else {
    content = [
      el("p", { class: "muted" }, `${plural(count, "song")}, latest first`),
      el(
        "ul",
        { class: "recent new-songs" },
        entries.map(({ song, first_played }) =>
          el(
            "li",
            {},
            songName(song),
            matchButton(song),
            el("span", { class: "date muted" }, formatDate(first_played)),
          ),
        ),
      ),
    ];
  }
  return el("section", {}, el("h2", {}, "Heard for the first time"), content);
}

function heatmap({ plays, days: dayCounts }) {
  const averages = plays.map((hours, weekday) =>
    hours.map((count) => (dayCounts[weekday] ? count / dayCounts[weekday] : null)),
  );
  // Hours without plays are empty squares, so the colours start at 1 play per hour.
  const values = averages.flat().filter((value) => value > 0);
  const highest = Math.max(...values);
  const hour = (number) => `${String(number % 24).padStart(2, "0")}:00`;
  const format = (value) => (value > 0 && value < 0.05 ? "<0.1" : value.toFixed(1));
  const step = (value) =>
    highest > 1 ? Math.max(0, Math.round(((value - 1) / (highest - 1)) * 6)) : 0;
  const tooltip = el("div", { class: "tooltip", hidden: true });

  const cell = (value, weekday, start) => {
    if (value === null) return el("td", { "aria-label": "No data" });
    const count = plays[weekday][start];
    const average = format(value);
    const td = el("td", {
      class: count ? `level-${step(value)}` : "level-none",
      "aria-label": `${average} plays per hour`,
    });
    td.addEventListener("pointerenter", () => {
      tooltip.replaceChildren(
        el("strong", {}, `${WEEKDAYS[weekday]}, ${hour(start)}–${hour(start + 1)}`),
        el("span", {}, `${average} plays on average`),
        el("span", {}, `${plural(count, "play")} on ${plural(dayCounts[weekday], "day")}`),
      );
      tooltip.hidden = false;
      const box = td.getBoundingClientRect();
      const left = box.left + box.width / 2 - tooltip.offsetWidth / 2;
      const right = document.documentElement.clientWidth - tooltip.offsetWidth - 8;
      tooltip.style.left = `${Math.max(8, Math.min(left, right))}px`;
      tooltip.style.top = `${box.top - tooltip.offsetHeight - 6}px`;
    });
    td.addEventListener("pointerleave", ({ pointerType }) => {
      // A finger always leaves right after a tap, so there it stays until the next touch.
      if (pointerType !== "touch") tooltip.hidden = true;
    });
    return td;
  };

  return el(
    "section",
    {},
    el("h2", {}, "Plays by weekday and hour"),
    values.length
      ? [
          el(
            "div",
            { class: "scroll" },
            el(
              "table",
              { class: "heatmap" },
              el(
                "thead",
                {},
                el(
                  "tr",
                  {},
                  el("td"),
                  Array.from({ length: 24 }, (_, number) =>
                    el("th", { scope: "col" }, String(number)),
                  ),
                ),
              ),
              el(
                "tbody",
                {},
                averages.map((hours, weekday) =>
                  el(
                    "tr",
                    {},
                    el("th", { scope: "row" }, WEEKDAYS[weekday].slice(0, 3)),
                    hours.map((value, start) => cell(value, weekday, start)),
                  ),
                ),
              ),
            ),
          ),
          el(
            "div",
            { class: "legend muted", "aria-hidden": "true" },
            averages.flat().includes(0) && ["0", el("span", { class: "level-none" })],
            "1",
            [0, 1, 2, 3, 4, 5, 6].map((level) => el("span", { class: `level-${level}` })),
            `${format(highest)} plays per hour`,
          ),
          tooltip,
        ]
      : el("p", { class: "muted" }, "No plays in this period."),
  );
}

for (const event of ["pointerdown", "scroll"]) {
  addEventListener(
    event,
    ({ target }) => {
      const tooltip = document.querySelector(".tooltip");
      if (tooltip && !target.closest?.(".heatmap tbody td")) tooltip.hidden = true;
    },
    { capture: true, passive: true },
  );
}

load();
