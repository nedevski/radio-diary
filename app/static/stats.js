import { period } from "./chart.js";
import {
  api,
  el,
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
  songName,
  stationName,
  status,
  timelineItem,
} from "./common.js";
import { periodFilters } from "./period.js";

const filters = periodFilters(() => {
  setParams(filters.values());
  load();
});
const overview = el("div", { class: "tiles boxes three" });
const musicTiles = new Map(status.stations.map((station) => [station.id, musicTile(station)]));
const music = el(
  "div",
  { class: "music-time" },
  [...musicTiles.values()].map(({ node }) => node),
);
const songs = el("section", { class: "stats-songs" });
const details = el("div", { class: "columns" });

main.append(
  el("h1", {}, "Stats"),
  el("div", { class: "stats-top" }, overview, music, filters.node),
  songs,
  details,
);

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

/** "12 h 5 min" */
function hours(seconds) {
  const minutes = Math.round(seconds / 60);
  const rest = `${minutes % 60} min`;
  return minutes < 60 ? rest : `${formatNumber(Math.floor(minutes / 60))} h ${rest}`;
}

/**
 * How much of the time a station played songs. Without a time there is nothing to show yet.
 * A click shows only this station on the page, and another click shows all of them again.
 */
function musicTile(station) {
  const id = String(station.id);
  const share = el("strong", {});
  const bar = el("i", {});
  const line = el("span", { class: "share", role: "img" }, bar);
  const node = el(
    "button",
    {
      type: "button",
      class: "tile",
      onclick: () => filters.showStation(filters.values().station === id ? "" : id),
    },
    stationName(station),
    share,
    line,
  );
  return {
    node,
    mark: () => node.setAttribute("aria-pressed", filters.values().station === id),
    update(time) {
      const known = time?.total_s > 0;
      const text = known
        ? `${hours(time.music_s)} of music in ${hours(time.total_s)}`
        : "No data in this period";
      node.title = text;
      line.setAttribute("aria-label", text);
      bar.style.width = known ? `${(time.music_s / time.total_s) * 100}%` : 0;
      share.replaceChildren(
        ...(known
          ? [percent(time.music_s, time.total_s), el("span", { class: "unit" }, " music")]
          : ["–"]),
      );
    },
  };
}

const days = ({ from: first, to: last }) =>
  Math.round((new Date(last) - new Date(first)) / 86_400_000) + 1;

let request = 0;

async function load() {
  const current = ++request;
  const isOld = () => current !== request;
  const selection = filters.values();
  for (const tile of musicTiles.values()) tile.mark();
  const numbers = api(`stats/details${query(selection)}`);

  await Promise.all([
    show(overview, async () => {
      const data = await numbers;
      if (isOld()) return;
      overview.replaceChildren(
        tile("Plays", "plays", data),
        tile("Different songs", "songs", data),
        tile("Artists", "artists", data),
      );
    }),
    show(music, async () => {
      const data = await numbers;
      if (isOld()) return;
      for (const time of data.music) musicTiles.get(time.station)?.update(time);
      // Only after an error, as a box that was clicked would lose the focus
      if (music.querySelector(".error")) {
        music.replaceChildren(...[...musicTiles.values()].map(({ node }) => node));
      }
    }),
    show(songs, async () => {
      const fetchPage = (offset) => api(`stats/songs${query({ ...selection, offset })}`);
      const page = await fetchPage();
      if (!isOld()) showSongs(page, fetchPage);
    }),
    show(details, async () => {
      const data = await numbers;
      if (!isOld()) details.replaceChildren(artists(data.artists), newSongs(data.new_songs));
    }),
  ]);
}

function showSongs(first, fetchPage) {
  const title = el("h2", {}, "Top songs");
  if (!first.songs.length) {
    songs.replaceChildren(title, el("p", { class: "muted" }, "No songs in this period."));
    return;
  }
  // The first song has the most plays, so its number is the widest.
  const digits = formatNumber(first.songs[0].plays).length;
  const list = el("ol", { class: "timeline rows", style: `--digits: ${digits}` });
  const footer = loadMore(first, fetchPage, (page) => {
    for (const { song, plays } of page.songs) {
      const item = timelineItem(plural(plays, "play"), song);
      // Long names are cut off here
      item.querySelector(".label").title = `${song.title}\n${song.artist}`;
      list.append(item);
    }
  });
  songs.replaceChildren(title, list, footer);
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

// Old addresses have the name of a shortcut instead of the days.
if (params.has("range")) setParams(filters.values());
load();
