// One song: where and when it was played, and the names that the radio uses for it.

import { api, leaving, page, params, query } from "../api.js";
import {
  el,
  icon,
  insideWindow,
  loadMore,
  main,
  note,
  panel,
  section,
  show,
  table,
  tile,
} from "../dom.js";
import { formatDate, formatMoment, formatNumber, formatTime, plural, songText } from "../format.js";
import { heatmap } from "../heatmap.js";
import { t } from "../i18n.js";
import { playsGraph } from "../plays-graph.js";
import {
  artistLink,
  favouriteButton,
  matchButton,
  openPicker,
  playButton,
  songLinks,
  titleParts,
  withSpotifyId,
} from "../songs.js";
import { isOwner, stationName } from "../status.js";

const oldId = params.get("id"); // from the old address, "song?id=…"
if (oldId) {
  location.replace(`song/${encodeURIComponent(oldId)}`);
  await leaving();
}
const id = decodeURIComponent(page.split("/")[1] ?? "");

/** The song may have moved to another page, and its numbers may have changed. */
const onsaved = (saved) => {
  if (saved.id === id) location.reload();
  else location.href = `song/${saved.id}`;
};

/** An icon with the IDs of the song. They stay open after a click, so that they can be copied. */
function idsButton(song) {
  const ids = [
    ["ISRC", song.isrc],
    ["Spotify", song.spotify_id],
    ["Deezer", !song.spotify_id && song.deezer_id],
  ].filter(([, value]) => value);
  if (!ids.length) return false;

  let pinned = false;
  const tip = el(
    "dl",
    { class: "ids-tip", id: "ids-tip", hidden: true },
    ids.map(([label, value]) => [el("dt", {}, label), el("dd", {}, el("code", {}, value))]),
  );
  const button = el(
    "button",
    {
      type: "button",
      class: "icon-button",
      "aria-label": t("Song IDs"),
      "aria-expanded": "false",
      "aria-controls": "ids-tip",
    },
    icon("info"),
  );
  const node = el("span", { class: "ids-info" }, button, tip);

  const open = (shown) => {
    tip.hidden = !shown;
    button.setAttribute("aria-expanded", shown);
    if (!shown) return;
    // Keep it inside the window. It is measured outside the left edge, as anything outside the
    // right edge makes the page wider on phones.
    const width = document.documentElement.clientWidth;
    tip.style.left = `${-width}px`;
    const box = tip.getBoundingClientRect();
    const left = box.left + width; // below the icon
    tip.style.left = `${insideWindow(left, box.width) - left}px`;
  };
  const pin = (on) => {
    pinned = on;
    open(on);
  };
  button.addEventListener("click", () => pin(!pinned));
  // A finger only taps, which is a click.
  node.addEventListener("pointerenter", ({ pointerType }) => pointerType !== "touch" && open(true));
  node.addEventListener("pointerleave", () => pinned || open(false));
  document.addEventListener("click", ({ target }) => {
    if (pinned && !node.contains(target)) pin(false);
  });
  document.addEventListener("keydown", ({ key }) => key === "Escape" && pin(false));
  return node;
}

/** Everything about the song that is above the graph. */
function header(song, stations) {
  const tools = [matchButton(song, { withText: true }), favouriteButton(song), idsButton(song)];
  return el(
    "div",
    { class: "song-title" },
    song.cover_url && el("img", { src: song.cover_url, alt: "", width: 250, height: 250 }),
    el(
      "div",
      { class: "song-names" },
      el("h1", {}, titleParts(song.title)),
      el("p", { class: "artist" }, artistLink(song.artist)),
    ),
    el(
      "div",
      { class: "group" },
      playButton(song),
      songLinks(song, { withText: true }),
      tools.some(Boolean) && el("div", { class: "song-tools" }, tools),
    ),
    stations.length > 0 && totals(stations),
  );
}

function totals(stations) {
  const plays = stations.reduce((sum, station) => sum + station.plays, 0);
  const last = stations.reduce((a, b) => (b.last_played > a.last_played ? b : a));
  const counts = stations.map(({ name, plays: count }) => `${name}: ${formatNumber(count)}`);
  return el(
    "div",
    { class: "song-tiles" },
    tile(t("Total plays"), formatNumber(plays), counts.join(" · ")),
    tile(
      t("Last play"),
      formatDate(last.last_played),
      `${formatTime(last.last_played)}, ${last.name}`,
    ),
  );
}

function graph() {
  const { node, load } = playsGraph({
    title: () => t("Plays over time"),
    values: () => ({ song: id }),
    details: false,
  });
  load();
  return node;
}

function history() {
  const card = el("section");
  show(card, async () => {
    const fetchPage = (before) => api(`plays${query({ song: id, before })}`);
    const plays = table([t("Time"), t("Station")], []);
    const footer = loadMore(await fetchPage(), fetchPage, (page) =>
      plays.add(
        page.plays.map(({ started_at, station_id, station }) => [
          formatMoment(started_at),
          stationName({ id: station_id, name: station }),
        ]),
      ),
    );
    card.replaceChildren(el("h2", {}, t("Every play")), panel(plays.node), footer);
  });
  return card;
}

/** Look up a missing Spotify ID in the background, and show it. */
async function addSpotifyLink(song, stations, shown) {
  const found = isOwner && (await withSpotifyId(song));
  if (!found) return;
  // The app may have found out that it is the same song as another one.
  if (found.id !== song.id) location.replace(`song/${found.id}`);
  else shown.replaceWith(header(found, stations));
}

/** The names behind this song, each of which can be moved to the right one. */
function names(song, entries) {
  const identified = Boolean(song.spotify_id || song.deezer_id);
  const weak = song.state === "weak"; // the whole song is changed
  const correct = ({ id: nameId, artist, title: name }) =>
    el(
      "button",
      {
        type: "button",
        onclick: () =>
          openPicker({
            song: weak ? song : { artist, title: name },
            nameId,
            identified: identified && !weak,
            onsaved,
          }),
      },
      identified ? t("Wrong song?") : t("Find the right song"),
    );
  return section(
    t("Names on the radio"),
    el(
      "ul",
      { class: "names" },
      entries.map((entry) =>
        el(
          "li",
          { class: "actions" },
          `${songText(entry)} `,
          el("span", { class: "muted" }, plural(entry.plays, "play")),
          isOwner && correct(entry),
        ),
      ),
    ),
  );
}

show(main, async () => {
  if (!id) throw new Error(t("This address has no song."));
  const details = await api(`songs/${encodeURIComponent(id)}`);
  const { song, stations, names: radioNames } = details;
  document.title = `${song.title} · ${t("Radio Diary")}`;
  const shown = header(song, stations);
  main.replaceChildren(shown);
  addSpotifyLink(song, stations, shown).catch(console.error);
  if (stations.length) main.append(graph(), heatmap(details.heatmap));
  else main.append(note(t("No current station has played this song.")));
  main.append(names(song, radioNames));
  if (stations.length) main.append(history());
});
