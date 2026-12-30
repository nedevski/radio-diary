// Showing songs, and what can be done with them: play, find, match and keep as a favourite.

import { api, query } from "./api.js";
import { actionButton, el, icon, iconButton } from "./dom.js";
import { formatNumber, plural, songText } from "./format.js";
import { t } from "./i18n.js";
import { isOwner, status } from "./status.js";

/** An icon that opens another site, with its name next to it or as a tooltip. */
function external(href, name, label, withText) {
  return el(
    "a",
    {
      href,
      target: "_blank",
      rel: "noopener",
      class: withText ? "icon-button with-text" : "icon-button",
      title: !withText && label,
      "aria-label": !withText && label,
    },
    icon(name),
    withText && label,
  );
}

/** Songs with an ISRC can be found on Spotify, also before the app knows their Spotify ID. */
const canBePlayed = (song) => Boolean(song.spotify_id || (song.isrc && !song.not_on_spotify));

/** The song, after the app looked up its Spotify ID. Nothing if Spotify cannot be used now. */
export async function withSpotifyId(song) {
  if (song.spotify_id || !canBePlayed(song) || !status.spotify.available) return null;
  const answer = await api(`songs/${song.id}/spotify`, { method: "POST" });
  status.spotify.available = answer.available;
  return answer.song;
}

/** Play a song here or, if its Spotify ID cannot be looked up now, find it on Spotify's site. */
async function play(song) {
  if (!song.spotify_id) {
    try {
      Object.assign(song, await withSpotifyId(song));
    } catch (error) {
      console.error(error);
    }
  }
  if (song.spotify_id) openPlayer(song);
  else window.open(isrcSearch(song), "_blank", "noopener");
}

/** Spotify's player at the bottom of the page. */
function openPlayer(song) {
  const player = el(
    "aside",
    { class: "player", "aria-label": t("Player") },
    el("iframe", {
      src: `https://open.spotify.com/embed/track/${song.spotify_id}`,
      title: t("Spotify player: {song}", { song: songText(song) }),
      allow: "autoplay; encrypted-media; clipboard-write; fullscreen; picture-in-picture",
      height: 80,
    }),
    iconButton("close", t("Close the player"), () => player.remove()),
  );
  document.querySelector(".player")?.remove();
  document.body.append(player);
}

/** Songs that need the owner: nothing was found, the lookup failed, or the match is uncertain. */
export const needsReview = ({ state }) => ["review", "failed", "weak"].includes(state);

/** An element that shows a song, and is drawn again when the song gets a match on this page. */
export function songElement(song, render) {
  const node = render(song);
  if (needsReview(song)) {
    node.dataset.review = song.id;
    node.addEventListener("matched", ({ detail }) => node.replaceWith(render(detail) || ""));
  }
  return node;
}

/** Choose the right song for one name on the radio. The page is updated after saving. */
export async function openPicker(options) {
  const { pickerDialog } = await import("./picker.js");
  pickerDialog(options);
}

/** Finds the right song for one that needs a review. Nothing for other songs. */
export function matchButton(song, { withText = false } = {}) {
  if (!isOwner || !needsReview(song)) return false;
  return songElement(song, (current) => {
    if (current !== song) return false;
    const button = iconButton("match", t("Find the right song"), () =>
      openPicker({
        song,
        onsaved: (saved) => {
          for (const node of document.querySelectorAll(`[data-review="${song.id}"]`)) {
            node.dispatchEvent(new CustomEvent("matched", { detail: saved }));
          }
        },
      }),
    );
    if (withText) {
      button.classList.add("with-text");
      button.append(t("Match"));
    }
    return button;
  });
}

/** A star that is filled for favourites. All stars of the same song change together. */
export const favouriteButton = (song) => isOwner && songElement(song, star);

function star(song) {
  const update = (button, on) => {
    button.replaceChildren(icon(on ? "star-filled" : "star"));
    button.setAttribute("aria-pressed", on);
    button.title = on ? t("Remove from favourites") : t("Add to favourites");
  };
  const button = actionButton(
    "",
    async () => {
      const wanted = button.getAttribute("aria-pressed") !== "true";
      await api(`songs/${song.id}/favourite`, { method: "PUT", body: { favourite: wanted } });
      song.favourite = wanted;
      for (const other of document.querySelectorAll(`.favourite[data-song="${song.id}"]`)) {
        update(other, wanted);
      }
    },
    {
      class: "favourite icon-button",
      "data-song": song.id,
      "aria-label": t("Favourite: {song}", { song: songText(song) }),
    },
  );
  update(button, song.favourite);
  return button;
}

export const spotifyLink = (id, withText) =>
  external(`https://open.spotify.com/track/${id}`, "spotify", "Spotify", withText);
export const deezerLink = (id, withText) =>
  external(`https://www.deezer.com/track/${id}`, "music", "Deezer", withText);

const spotifySearch = (text) => `https://open.spotify.com/search/${encodeURIComponent(text)}`;
const isrcSearch = ({ isrc }) => spotifySearch(`isrc:${isrc}`);

/**
 * Links to other sites. Songs without a match get a Spotify search. In lists, the match button is
 * before them. It leaves an empty place when it is missing, so that the icons are in columns.
 */
export const songLinks = (song, options) => songElement(song, (current) => links(current, options));

function links(song, { withText = false } = {}) {
  const names = `${song.artist} ${song.title}`;
  return el(
    "span",
    { class: "links" },
    !withText && isOwner && el("span", { class: "match-place" }, matchButton(song)),
    (song.spotify_id && spotifyLink(song.spotify_id, withText)) ||
      (canBePlayed(song) && external(isrcSearch(song), "search", t("Find on Spotify"), withText)) ||
      (song.deezer_id && deezerLink(song.deezer_id, withText)) ||
      external(spotifySearch(names), "search", t("Search Spotify"), withText),
    external(
      `https://www.youtube.com/results?search_query=${encodeURIComponent(names)}`,
      "youtube",
      "YouTube",
      withText,
    ),
  );
}

export function playButton(song) {
  if (!isOwner || !canBePlayed(song)) return false;
  return el(
    "button",
    { type: "button", class: "primary", onclick: () => play(song) },
    icon("play"),
    t("Play"),
  );
}

export const coverImage = ({ cover_url: src }) =>
  src && el("img", { src, alt: "", loading: "lazy" });

/** The album cover, which plays the song for the owner. */
function cover(song) {
  if (!isOwner || !canBePlayed(song))
    return el("span", { class: "cover" }, coverImage(song) || icon("music"));
  const label = t("Play {song}", { song: song.title });
  return el(
    "button",
    {
      type: "button",
      class: "cover",
      title: label,
      "aria-label": label,
      onclick: () => play(song),
    },
    coverImage(song),
    icon("play"),
  );
}

/** "Heroes - 2017 Remaster", with the version less prominent. */
export function titleParts(title) {
  const [name, version] = title.split(/\s+-\s+(.*)/);
  return version ? [name, el("span", { class: "version" }, ` - ${version}`)] : [title];
}

const LONGEST_SEARCH = 100; // the API refuses longer ones

/**
 * The name of an artist, which opens the history of their songs. With several artists, it searches
 * for the first one, as the whole text would only find the songs that they made together.
 */
export function artistLink(artist, className = "") {
  const q = (artist.split(",")[0].trim() || artist).slice(0, LONGEST_SEARCH);
  return el(
    "a",
    { class: `artist-link ${className}`.trim(), href: `plays${query({ q })}` },
    artist,
  );
}

/** The title above the artist. Both are links if the title gets an address. */
export const songLabel = ({ title, artist }, href) =>
  el(
    "span",
    { class: "label" },
    el(href ? "a" : "span", { class: "title", href }, titleParts(title)),
    href ? artistLink(artist, "muted") : el("span", { class: "muted" }, artist),
  );

export const songName = (song) => songElement(song, name);

function name(song) {
  return el("span", { class: "song" }, cover(song), songLabel(song, `song/${song.id}`));
}

/** A song in a timeline: the time or number of plays on the line, the song, and its buttons. */
export function timelineItem(marker, song) {
  return el(
    "li",
    {},
    el("span", { class: "marker muted" }, marker),
    songName(song),
    el("span", { class: "links" }, songLinks(song), favouriteButton(song)),
  );
}

/**
 * A numbered list with a bar for each count. The first entry has the highest count. Each entry is
 * a list with the name, the number of plays, and elements before and after the name, if any.
 */
export function rankedList(entries) {
  const most = entries[0][1];
  return el(
    "ol",
    { class: "list top", style: `--digits: ${formatNumber(most).length}` },
    entries.map(([name, plays, before, after], index) =>
      el(
        "li",
        {},
        el("span", { class: "rank muted" }, index + 1),
        before,
        name,
        after,
        el("span", { class: "meter", style: `--share: ${plays / most}` }),
        el("span", { class: "count", title: plural(plays, "play") }, formatNumber(plays)),
      ),
    ),
  );
}

/** Songs below each other, with what comes before and after them in columns. */
export const songRows = () => el("ul", { class: "rows" });

/**
 * A song in such a list, everywhere in the same order: the time, star, song, details and links.
 * Without the login there is no star, and its place stays empty.
 */
export const songRow = (song, { before, details, hint }) =>
  el(
    "li",
    {},
    el("span", { class: "time muted" }, before),
    el("span", { class: "star" }, favouriteButton(song)),
    el("span", { class: "name", title: hint }, songName(song)),
    el("span", { class: "details" }, details),
    songLinks(song),
  );
