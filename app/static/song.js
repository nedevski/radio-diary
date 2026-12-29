import { playsChart } from "./chart.js";
import {
  api,
  el,
  favouriteButton,
  formatDate,
  formatMoment,
  formatNumber,
  formatTime,
  isOwner,
  loadMore,
  main,
  openPicker,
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

const SIZES = [
  ["day", "Daily"],
  ["week", "Weekly"],
  ["month", "Monthly"],
];
const id = params.get("id") ?? "";

/** The song may have moved to another page, and its numbers may have changed. */
const onsaved = (saved) => {
  location.href = `song?id=${saved.id}`;
};

function title(song) {
  const ids = [
    ["ISRC", song.isrc],
    ["Spotify", song.spotify_id],
    ["Deezer", !song.spotify_id && song.deezer_id],
  ].filter(([, value]) => value);
  return el(
    "div",
    { class: "song-title" },
    song.cover_url && el("img", { src: song.cover_url, alt: "", width: 88, height: 88 }),
    el(
      "div",
      {},
      el("h1", {}, titleParts(song.title)),
      el("p", { class: "artist" }, song.artist),
      ids.length > 0 &&
        el(
          "span",
          { class: "ids" },
          ids.map(([label, value]) => el("span", {}, `${label} `, el("code", {}, value))),
        ),
    ),
    el(
      "div",
      { class: "group" },
      playButton(song),
      favouriteButton(song),
      songLinks(song, { withText: true }),
    ),
  );
}

const tile = (label, value, note) =>
  el(
    "div",
    { class: "tile" },
    el("span", { class: "muted" }, label),
    el("strong", {}, value),
    note && el("span", { class: "muted" }, note),
  );

function totals(stations) {
  const plays = stations.reduce((sum, station) => sum + station.plays, 0);
  const first = stations.reduce((a, b) => (b.first_played < a.first_played ? b : a));
  const last = stations.reduce((a, b) => (b.last_played > a.last_played ? b : a));
  const counts = stations.map(({ name, plays: count }) => `${name}: ${formatNumber(count)}`);
  return el(
    "div",
    { class: "tiles song-tiles" },
    tile("Plays", formatNumber(plays), counts.join(" · ")),
    tile(
      "First played",
      formatDate(first.first_played),
      `${formatTime(first.first_played)}, ${first.name}`,
    ),
    tile(
      "Last played",
      formatDate(last.last_played),
      `${formatTime(last.last_played)}, ${last.name}`,
    ),
  );
}

function graph() {
  const content = el("div");
  const sizes = el(
    "div",
    { class: "choices", role: "group", "aria-label": "Bars" },
    SIZES.map(([value, name]) =>
      el("button", { type: "button", "data-value": value, onclick: () => load(value) }, name),
    ),
  );
  let chart;
  let request = 0;
  const load = (bucket) => {
    const current = ++request;
    return show(content, async () => {
      const data = await api(`stats${query({ song: id, range: "lifetime", bucket })}`);
      if (current !== request) return;
      for (const button of sizes.children) {
        button.setAttribute("aria-pressed", button.dataset.value === data.bucket);
        button.disabled = !data.allowed_buckets.includes(button.dataset.value);
      }
      chart?.destroy();
      chart = playsChart(data, { details: false });
      content.replaceChildren(chart.container);
    });
  };
  load();
  return el(
    "section",
    {},
    el("div", { class: "section-title" }, el("h2", {}, "Plays over time"), sizes),
    content,
  );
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
async function addSpotifyLink(song, shown) {
  const found = isOwner && (await withSpotifyId(song));
  if (!found) return;
  // The app may have found out that it is the same song as another one.
  if (found.id !== song.id) location.replace(`song?id=${found.id}`);
  else shown.replaceWith(title(found));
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
  const { song, stations, names: radioNames } = await api(`songs/${encodeURIComponent(id)}`);
  document.title = `${song.title} · Radio Diary`;
  const shown = title(song);
  main.replaceChildren(shown);
  addSpotifyLink(song, shown).catch(console.error);
  if (stations.length) main.append(totals(stations), graph());
  else main.append(el("p", { class: "muted" }, "No current station has played this song."));
  main.append(names(song, radioNames));
  if (stations.length) main.append(history());
});
