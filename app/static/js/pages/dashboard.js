// The home page: the last songs of all stations or one, and the most played songs next to them.

import { api, page, params, query } from "../api.js";
import { choices, el, main, note, show, titleRow } from "../dom.js";
import { formatMonthName, formatTime, todayNow } from "../format.js";
import { t } from "../i18n.js";
import { favouriteButton, matchButton, rankedList, songName, timelineItem } from "../songs.js";
import { allStations, refreshStatus, stationLogo, stationName, status } from "../status.js";

const REFRESH = 5 * 60 * 1000;
const CHECK = 60 * 1000;

const { stations } = status;
// Stations used to be at "/?station=1".
const wanted = page ? Number(page.split("/")[1]) : Number(params.get("station"));
/** Nothing for all stations */
const station = stations.find(({ id }) => id === wanted);
const address = ({ id }) => `station/${id}`;
if (page ? !station : wanted) location.replace(station ? address(station) : "./");

const lastPlayed = (plays) =>
  el(
    "section",
    { class: "last-played" },
    titleRow(
      el("h2", {}, t("Last played")),
      el(
        "a",
        { href: `plays${query({ station: station?.id, day: status.today })}` },
        t("All songs today"),
      ),
    ),
    plays.length
      ? el(
          "ol",
          { class: "timeline" },
          plays.map(({ started_at, song, station_id: id, station: name }) =>
            timelineItem([!station && stationLogo({ id, name }), formatTime(started_at)], song),
          ),
        )
      : note(t("No songs yet.")),
  );

const topSongs = (songs) =>
  songs.length
    ? rankedList(
        songs.map(({ song, plays }) => [
          songName(song),
          plays,
          favouriteButton(song),
          matchButton(song),
        ]),
      )
    : note(t("No songs yet."));

/** The chosen period stays the same on the other stations, until the browser tab is closed. */
const PERIOD = "dashboard-period";

/** One top 10 at a time. Each period has a name, its songs, and its dates on the stats page. */
function mostPlayed(periods) {
  const lists = periods.map(({ songs }) => el("div", {}, topSongs(songs)));
  const link = el("a", {}, t("Stats"));
  const select = (index) => {
    sessionStorage.setItem(PERIOD, index);
    link.href = `stats${query({ station: station?.id, ...periods[index].dates })}`;
    buttons.value = index;
    lists.forEach((list, number) => {
      list.hidden = number !== index;
    });
  };
  const buttons = choices(
    t("Period"),
    periods.map(({ name }, index) => [index, name]),
    select,
  );
  const saved = Number(sessionStorage.getItem(PERIOD));
  select(periods[saved] ? saved : 0);
  return el(
    "section",
    { class: "most-played" },
    titleRow(el("h2", {}, t("Most played")), link),
    buttons.node,
    lists,
  );
}

const left = el("div");
const right = el("div", { class: "top-songs" });
let loadedAt;

async function load() {
  loadedAt = Date.now();
  const { recent, top } = await api(`dashboard${query({ station: station?.id })}`);
  const { today: to } = status;
  const year = to.slice(0, 4);
  left.replaceChildren(lastPlayed(recent));
  right.replaceChildren(
    mostPlayed([
      { name: formatMonthName(to), songs: top.month, dates: { from: `${to.slice(0, 7)}-01`, to } },
      { name: year, songs: top.year, dates: { from: `${year}-01-01`, to } },
      { name: t("Lifetime"), songs: top.lifetime, dates: { range: "lifetime" } },
    ]),
  );
}

/** Keeps an open dashboard current, also when a new day starts or the tab was in the background. */
async function refresh() {
  if (document.hidden) return;
  if (Date.now() - loadedAt < REFRESH && todayNow() <= status.today) return;
  try {
    await refreshStatus();
    await load();
  } catch (error) {
    console.error(error); // the old data stays
  }
}

const tab = (href, isCurrent, name) => el("a", { href, "aria-current": isCurrent && "page" }, name);

if (stations.length) {
  main.append(
    el("h1", { class: "visually-hidden" }, station?.name ?? t("All stations")),
    el(
      "div",
      { class: "dashboard" },
      el(
        "div",
        { class: "station" },
        el(
          "nav",
          { class: "station-tabs", "aria-label": t("Stations") },
          tab("./", !station, allStations(t("All stations"))),
          stations.map((entry) => tab(address(entry), entry === station, stationName(entry))),
        ),
        station?.active === false && note(t("Paused, so new songs are not collected.")),
        left,
      ),
      right,
    ),
  );
  document.querySelector(".station-tabs [aria-current]").scrollIntoView({ block: "nearest" });
  show(left, load);
  setInterval(refresh, CHECK);
  document.addEventListener("visibilitychange", refresh);
} else {
  main.append(el("h1", {}, t("Now playing")), note(t("There are no stations yet.")));
}
