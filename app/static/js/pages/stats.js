// What was played in a period, on all stations or one of them.

import { api, params, query, setParams } from "../api.js";
import { el, loadMore, main, note, pageHeader, section, show, tile } from "../dom.js";
import {
  countDays,
  formatDate,
  formatDay,
  formatDuration,
  formatNumber,
  formatPeriod,
  percent,
  plural,
  songText,
} from "../format.js";
import { t } from "../i18n.js";
import { periodFilters } from "../period.js";
import {
  artistLink,
  favouriteButton,
  matchButton,
  rankedList,
  songLinks,
  songName,
  timelineItem,
} from "../songs.js";
import { stationName, status } from "../status.js";

const filters = periodFilters(() => {
  setParams(filters.values());
  load();
});
const overview = el("div", { class: "tiles three" });
const musicTiles = new Map(status.stations.map((station) => [station.id, musicTile(station)]));
const musicNodes = [...musicTiles.values()].map(({ node }) => node);
const music = el("div", { class: "music-time" }, musicNodes);
const songs = el("section", { class: "stats-songs" });
const details = el("div", { class: "columns" });

main.append(
  pageHeader(t("Stats"), {
    below: el("div", { class: "stats-top" }, overview, music, filters.node),
  }),
  songs,
  details,
);

function comparedTile(label, name, { totals, previous }) {
  const value = totals[name];
  if (!previous) return tile(label, formatNumber(value), t("No earlier data"));
  const change = value - previous[name];
  const size = previous[name] ? percent(change, previous[name]) : formatNumber(change);
  const arrow = change > 0 ? "▲" : "▼";
  const days = countDays(previous.from, previous.to);
  const since =
    days === 1
      ? t("from the previous day")
      : t("from the previous {days}", { days: plural(days, "day") });
  return tile(
    label,
    formatNumber(value),
    el(
      "span",
      {
        title: t("{count} in {period}", {
          count: formatNumber(previous[name]),
          period: formatPeriod(previous.from, previous.to),
        }),
      },
      change ? `${arrow} ${size}` : t("No change"),
      el("span", { class: "long" }, ` ${since}`),
    ),
  );
}

/**
 * How much of the time a station played songs. Without a time there is nothing to show yet.
 * A click shows only this station on the page, and another click shows all of them again.
 */
function musicTile(station) {
  const id = String(station.id);
  const share = el("strong", {}, "–");
  const bar = el("i");
  const line = el("span", { class: "share" }, bar);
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
    update({ music_s, total_s }) {
      const known = total_s > 0;
      node.title = known
        ? t("{music} of music in {total}", {
            music: formatDuration(music_s / 60),
            total: formatDuration(total_s / 60),
          })
        : t("No data in this period");
      bar.style.width = known ? `${(music_s / total_s) * 100}%` : 0;
      share.replaceChildren(
        ...(known
          ? [percent(music_s, total_s), el("span", { class: "unit" }, ` ${t("music")}`)]
          : ["–"]),
      );
    },
  };
}

const musicTimes = new Map(); // the answers by period, as they are the same for every station

function musicTime({ from, to }) {
  const address = `stats/music${query({ from, to })}`;
  if (!musicTimes.has(address)) {
    const answer = api(address);
    answer.catch(() => musicTimes.delete(address));
    musicTimes.set(address, answer);
  }
  return musicTimes.get(address);
}

let request = 0;

async function load() {
  const current = ++request;
  const selection = filters.values();
  for (const { mark } of musicTiles.values()) mark();
  const numbers = api(`stats/details${query(selection)}`);

  /** Show an answer, or why there is none, unless the filters changed in the meantime. */
  const fill = (container, answer, draw) =>
    show(container, async () => {
      const data = await answer.catch((error) => {
        if (current === request) throw error;
      });
      if (current === request) draw(data);
    });

  const fetchPage = (offset) => api(`stats/songs${query({ ...selection, offset })}`);
  await Promise.all([
    fill(overview, numbers, (data) =>
      overview.replaceChildren(
        comparedTile(t("Plays"), "plays", data),
        comparedTile(
          [
            el("span", { class: "long" }, t("Different songs")),
            el("span", { class: "short" }, t("Songs")),
          ],
          "songs",
          data,
        ),
        comparedTile(t("Artists"), "artists", data),
      ),
    ),
    fill(music, musicTime(selection), (data) => {
      for (const time of data.music) musicTiles.get(time.station)?.update(time);
      // Only after an error, as a box that was clicked would lose the focus
      if (music.querySelector(".error")) music.replaceChildren(...musicNodes);
    }),
    fill(songs, fetchPage(), (page) => showSongs(page, fetchPage)),
    fill(details, numbers, (data) =>
      details.replaceChildren(topArtists(data.artists), newSongs(data.new_songs)),
    ),
  ]);
}

function showSongs(first, fetchPage) {
  const title = el("h2", {}, t("Top songs"));
  if (!first.songs.length) {
    songs.replaceChildren(title, note(t("No songs in this period.")));
    return;
  }
  // The first song has the most plays, so its number is the widest.
  const digits = formatNumber(first.songs[0].plays).length;
  const list = el("ol", { class: "timeline boxed", style: `--digits: ${digits}` });
  const footer = loadMore(first, fetchPage, (page) => {
    for (const { song, plays } of page.songs) {
      const item = timelineItem(
        plural(plays, "play"),
        song,
        songLinks(song),
        favouriteButton(song),
      );
      // Long names are cut off here
      item.querySelector(".label").title = songText(song);
      list.append(item);
    }
  });
  songs.replaceChildren(title, list, footer);
}

const topArtists = (entries) =>
  section(
    t("Top artists"),
    entries.length
      ? rankedList(
          entries.map(({ artist, plays, songs: count }) => [
            el(
              "span",
              { class: "label" },
              artistLink(artist, "title"),
              el("span", { class: "muted" }, plural(count, "song")),
            ),
            plays,
          ]),
        )
      : note(t("No artists in this period.")),
  );

function newSongs({ available_from, count, songs: entries }) {
  const title = t("Heard for the first time");
  if (count === null) {
    const when = available_from
      ? t("Available from {day}. Until then, almost every song is new.", {
          day: formatDay(available_from),
        })
      : t("Available after 30 days of data. Until then, almost every song is new.");
    return section(title, note(when));
  }
  if (!count) return section(title, note(t("No new songs in this period.")));
  return section(
    title,
    note(t("{songs}, latest first", { songs: plural(count, "song") })),
    el(
      "ul",
      { class: "list" },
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
  );
}

// Old addresses have the name of a shortcut instead of the days.
if (params.has("range")) setParams(filters.values());
load();
