import {
  api,
  el,
  favouriteButton,
  formatDate,
  formatMoment,
  formatNumber,
  formatTime,
  icon,
  isOwner,
  loadMore,
  main,
  matchButton,
  openPicker,
  page,
  params,
  playButton,
  plural,
  query,
  show,
  songLinks,
  stationName,
  titleParts,
  withSpotifyId,
} from "./common.js";
import { heatmap } from "./heatmap.js";
import { playsGraph } from "./plays-graph.js";

const oldId = params.get("id"); // from the old address, "song?id=…"
if (oldId) {
  location.replace(`song/${encodeURIComponent(oldId)}`);
  await new Promise(() => {}); // the page is being left
}
const id = decodeURIComponent(page.split("/")[1] ?? "");

/** The song may have moved to another page, and its numbers may have changed. */
const onsaved = (saved) => {
  if (saved.id === id) location.reload();
  else location.href = `song/${saved.id}`;
};

/** Up to 250 pixels, the size of Deezer's covers. */
function largeCover({ cover_url: saved }) {
  if (!saved) return false;
  // Spotify's saved covers have 64 pixels. The same cover with 300 has another start of its name.
  const src = saved.replace("/ab67616d00004851", "/ab67616d00001e02");
  const image = el("img", { src, alt: "", width: 250, height: 250 });
  if (src !== saved) {
    image.addEventListener("error", () => image.setAttribute("src", saved), { once: true });
  }
  return image;
}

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
      "aria-label": "Song IDs",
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
    tip.style.left = `${Math.max(8, Math.min(left, width - 8 - box.width)) - left}px`;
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
    largeCover(song),
    el(
      "div",
      { class: "song-names" },
      el("h1", {}, titleParts(song.title)),
      el("p", { class: "artist" }, song.artist),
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

const tile = (label, value, note) =>
  el(
    "div",
    { class: "tile" },
    el("span", { class: "muted" }, label),
    el("strong", {}, value),
    el("span", { class: "muted" }, note),
  );

function totals(stations) {
  const plays = stations.reduce((sum, station) => sum + station.plays, 0);
  const last = stations.reduce((a, b) => (b.last_played > a.last_played ? b : a));
  const counts = stations.map(({ name, plays: count }) => `${name}: ${formatNumber(count)}`);
  return el(
    "div",
    { class: "song-tiles" },
    tile("Total plays", formatNumber(plays), counts.join(" · ")),
    tile(
      "Last played",
      formatDate(last.last_played),
      `${formatTime(last.last_played)}, ${last.name}`,
    ),
  );
}

function graph() {
  const { node, load } = playsGraph({
    title: () => "Plays over time",
    values: () => ({ song: id }),
    details: false,
  });
  load();
  return node;
}

function history() {
  const card = el("section", {});
  show(card, async () => {
    const fetchPage = (before) => api(`plays${query({ song: id, before })}`);
    const body = el("tbody");
    const footer = loadMore(await fetchPage(), fetchPage, ({ plays }) =>
      body.append(
        ...plays.map(({ started_at, station_id, station }) =>
          el(
            "tr",
            {},
            el("td", { class: "time" }, formatMoment(started_at)),
            el("td", {}, stationName({ id: station_id, name: station })),
          ),
        ),
      ),
    );
    card.replaceChildren(
      el("h2", {}, "Every play"),
      el(
        "table",
        {},
        el(
          "thead",
          {},
          el("tr", {}, el("th", { scope: "col" }, "Time"), el("th", { scope: "col" }, "Station")),
        ),
        body,
      ),
      footer,
    );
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
      identified ? "Wrong song?" : "Find the right song",
    );
  return el(
    "section",
    {},
    el("h2", {}, "Names on the radio"),
    el(
      "ul",
      { class: "names" },
      entries.map((entry) =>
        el(
          "li",
          { class: "actions" },
          `${entry.artist} - ${entry.title} `,
          el("span", { class: "muted" }, plural(entry.plays, "play")),
          isOwner && correct(entry),
        ),
      ),
    ),
  );
}

show(main, async () => {
  if (!id) throw new Error("This address has no song.");
  const details = await api(`songs/${encodeURIComponent(id)}`);
  const { song, stations, names: radioNames } = details;
  document.title = `${song.title} · Radio Diary`;
  const shown = header(song, stations);
  main.replaceChildren(shown);
  addSpotifyLink(song, stations, shown).catch(console.error);
  if (stations.length) main.append(graph(), heatmap(details.heatmap));
  else main.append(el("p", { class: "muted" }, "No current station has played this song."));
  main.append(names(song, radioNames));
  if (stations.length) main.append(history());
});
