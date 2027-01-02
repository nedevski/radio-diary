// Going through the unidentified songs one by one.

import { api, params, query, setParams } from "../api.js";
import { el, main, note, pageHeader, show, titleRow } from "../dom.js";
import { formatNumber, plural, songText } from "../format.js";
import { t } from "../i18n.js";
import { fetchSuggestions, picker } from "../picker.js";
import { songName } from "../songs.js";
import { liveBlockNotice } from "../spotify-block.js";
import { refreshStatus, stationName, stationTabs, status } from "../status.js";

const CHECK = 60 * 1000;
const stations = new Map(status.stations.map((station) => [station.id, station]));

const count = el("span", { class: "muted", "aria-live": "polite" });
const address = (station) => `match${query({ station: station?.id })}`;
const tabs = stationTabs({ address, onchoose: choose, counted: true });
const result = note();
result.setAttribute("aria-live", "polite");
const card = el("section", { class: "match-card panel" });
const list = el("section");

/** Nothing for all stations */
let chosen = stations.get(Number(params.get("station")));
let queue = []; // the first one is open
let seen = new Set();
let skipped = 0;
let left = 0;
let loading = 0;
let suggestions = new Map();

/** Suggestions are loaded one song ahead, so there is no waiting after a click. */
function suggestionsFor(nameId) {
  if (!suggestions.has(nameId)) {
    const request = fetchSuggestions(nameId);
    request.catch(() => suggestions.delete(nameId));
    suggestions.set(nameId, request);
  }
  return suggestions.get(nameId);
}

/** Update the counts and add the next songs. Saved songs are gone from the server's list. */
async function fetchMore(add = true) {
  const current = loading;
  const offset = queue.length + skipped;
  const page = await api(`admin/unmatched${query({ offset, station: chosen?.id })}`);
  if (current !== loading) return false; // the filter changed
  left = page.total;
  const counts = new Map(page.stations.map(({ id, songs }) => [id, songs]));
  tabs.counts = (station) => formatNumber(station ? (counts.get(station.id) ?? 0) : page.all);
  for (const entry of add ? page.songs : []) {
    if (!seen.has(entry.song.id)) queue.push(entry);
    seen.add(entry.song.id);
  }
  return true;
}

function choose(station) {
  chosen = station;
  setParams({ station: station?.id });
  tabs.value = station;
  start().then(tabs.reveal);
}

/** The songs after the open one get suggestions from Spotify too. */
function suggestAgain() {
  const [entry, following] = queue;
  for (const nameId of suggestions.keys())
    if (nameId !== entry?.name_id) suggestions.delete(nameId);
  if (following) suggestionsFor(following.name_id);
}

/** A block by Spotify can start or end while the page is open. */
async function checkBlock() {
  if (document.hidden) return;
  try {
    await refreshStatus();
  } catch (error) {
    console.error(error); // the next check can work again
  }
}

function remove(entry) {
  queue = queue.filter((other) => other !== entry);
}

async function next() {
  if (!(await fetchMore(queue.length < 2))) return;
  draw();
  card.querySelector("h2")?.focus({ preventScroll: true });
}

function open(entry) {
  remove(entry);
  queue.unshift(entry);
  draw();
  card.scrollIntoView({ block: "nearest" });
}

function draw() {
  count.textContent = t("{songs} to identify.", { songs: plural(left, "song") });
  const [entry, following] = queue;
  if (!entry) {
    const rest =
      skipped === 1
        ? t("Only the song you skipped is left.")
        : t("Only the {count} songs you skipped are left.", { count: skipped });
    card.replaceChildren(
      note(skipped ? rest : t("There are no songs to identify here.")),
      skipped ? el("button", { type: "button", onclick: start }, t("Show them again")) : "",
    );
    list.replaceChildren();
    return;
  }
  const { song, station_id, plays, name_id } = entry;
  const run = loading;
  card.replaceChildren(
    titleRow(
      el(
        "div",
        {},
        el("h2", { tabindex: -1 }, song.title),
        el("span", { class: "muted" }, song.artist),
      ),
      el(
        "span",
        { class: "muted" },
        stationName(stations.get(station_id)),
        ` · ${plural(plays, "play")}`,
      ),
    ),
    picker({
      nameId: name_id,
      first: suggestionsFor(name_id),
      notice: false,
      buttons: el(
        "button",
        {
          type: "button",
          onclick: () => {
            remove(entry);
            skipped++;
            show(list, next);
          },
        },
        t("Skip"),
      ),
      onsaved: (saved) => {
        const identified = saved.spotify_id || saved.deezer_id;
        result.replaceChildren(
          identified ? `${t("Saved")}: ` : `${t("No match")}: `,
          el("a", { href: `song/${saved.id}` }, songText(saved)),
        );
        if (run !== loading) return start(); // the filter changed while saving
        remove(entry);
        show(list, next);
      },
    }),
  );
  if (following) suggestionsFor(following.name_id);
  drawList();
}

/** The songs after the open one, under the station that plays them most. */
function drawList() {
  const waiting = queue.slice(1);
  const groups = status.stations
    .map((station) => [station, waiting.filter(({ station_id }) => station_id === station.id)])
    .filter(([, entries]) => entries.length);
  list.replaceChildren(
    ...groups.flatMap(([station, entries]) => [
      el("h2", {}, stationName(station)),
      el(
        "ul",
        { class: "list" },
        entries.map((entry) =>
          el(
            "li",
            {},
            songName(entry.song),
            el("span", { class: "muted" }, plural(entry.plays, "play")),
            el("button", { type: "button", onclick: () => open(entry) }, t("Match")),
          ),
        ),
      ),
    ]),
    queue.length + skipped < left
      ? el(
          "div",
          { class: "more" },
          el(
            "button",
            {
              type: "button",
              onclick: () =>
                show(list, async () => {
                  if (await fetchMore()) drawList();
                }),
            },
            t("Load more"),
          ),
        )
      : "",
  );
}

function start() {
  loading++;
  queue = [];
  seen = new Set();
  skipped = 0;
  suggestions = new Map();
  return show(card, async () => {
    if (await fetchMore()) draw();
  });
}

const notice = liveBlockNotice(suggestAgain);
main.append(
  pageHeader(t("Match songs"), { end: count, below: [tabs.node, notice, result] }),
  card,
  list,
);
tabs.value = chosen;
start().then(tabs.reveal); // the numbers make the stations wider
setInterval(checkBlock, CHECK);
document.addEventListener("visibilitychange", checkBlock);
