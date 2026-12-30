// Shared by all pages: building elements, calling the API, dates and the page header.

const PAGES = [
  ["./", "Now playing", "radio"],
  ["plays", "History", "history"],
  ["stats", "Stats", "chart"],
];

export const main = document.querySelector("main");

const isSet = (value) => value !== undefined && value !== null && value !== false;

/** Create an element. Text is always added as text, never as HTML. */
export function el(tag, props = {}, ...children) {
  const node = document.createElement(tag);
  for (const [name, value] of Object.entries(props)) {
    if (!isSet(value)) continue;
    if (name.startsWith("on")) node.addEventListener(name.slice(2), value);
    else node.setAttribute(name, value === true ? "" : value);
  }
  node.append(...children.flat(2).filter(isSet));
  return node;
}

/** The address of this page in the app, such as "plays" or "station/1". Empty on the home page. */
export const page = location.pathname.slice(new URL(document.baseURI).pathname.length);

/** The login, which returns to this page. */
const loginAddress = () => `login?next=${encodeURIComponent(page + location.search)}`;

/**
 * Call the API. A body makes it a POST, unless another method is given. "signal" can cancel it.
 */
export async function api(path, { body, method = body ? "POST" : "GET", signal } = {}) {
  let response;
  try {
    response = await fetch(`api/${path}`, {
      method,
      signal,
      headers: body && { "Content-Type": "application/json" },
      body: body && JSON.stringify(body),
    });
  } catch {
    throw new Error("The app cannot be reached.");
  }
  if (response.status === 401) {
    location.href = loginAddress();
    return new Promise(() => {}); // the page is being left
  }
  const data = await response.json().catch(() => null);
  if (!response.ok) {
    const detail = typeof data?.detail === "string" ? data.detail : "Something went wrong.";
    throw new Error(detail);
  }
  return data;
}

/** Build "?a=1&b=2" from the values that are set. */
export function query(values) {
  const set = Object.entries(values).filter(([, value]) => isSet(value) && value !== "");
  return set.length ? `?${new URLSearchParams(set)}` : "";
}

export const params = new URLSearchParams(location.search);

export function setParams(values) {
  history.replaceState(null, "", location.pathname + query(values));
}

function message(error) {
  return el("p", { class: "error", role: "alert" }, error.message);
}

/** Run a page's code and show its error on the page. */
export async function show(container, load) {
  container.setAttribute("aria-busy", "true");
  try {
    await load();
  } catch (error) {
    console.error(error);
    container.replaceChildren(message(error));
  } finally {
    container.removeAttribute("aria-busy");
  }
}

/** A button that is disabled while it works and shows an error next to it. */
export function actionButton(label, action, props = {}) {
  const button = el("button", { type: "button", ...props }, label);
  button.addEventListener("click", async () => {
    button.disabled = true;
    if (button.nextElementSibling?.matches(".error")) button.nextElementSibling.remove();
    try {
      await action(button);
    } catch (error) {
      console.error(error);
      button.after(message(error));
    } finally {
      button.disabled = false;
    }
  });
  return button;
}

export const icon = (name) => el("span", { class: `icon icon-${name}`, "aria-hidden": "true" });

/** Close a menu with a click outside it or the Escape key. */
export function closeOutside(menu) {
  document.addEventListener("click", ({ target }) => {
    if (!menu.contains(target)) menu.open = false;
  });
  menu.addEventListener("keydown", ({ key }) => {
    if (key !== "Escape" || !menu.open) return;
    menu.open = false;
    menu.querySelector("summary").focus();
  });
  return menu;
}

function userMenu() {
  const link = (href, symbol, name) =>
    el("a", { href, "aria-current": current === href && "page" }, icon(symbol), name);
  const menu = el(
    "details",
    { class: "user-menu" },
    el(
      "summary",
      {},
      el("span", { class: "avatar", "aria-hidden": "true" }, [...status.user][0].toUpperCase()),
      el("span", { class: "user-name" }, status.user),
      icon("chevron-down"),
    ),
    el(
      "div",
      { class: "menu" },
      el(
        "div",
        { class: "signed-in" },
        el("span", { class: "muted" }, "Logged in as"),
        el("strong", {}, status.user),
      ),
      link("favourites", "star", "Favourites"),
      link("match", "match", "Match songs"),
      link("admin", "admin", "Admin"),
      el(
        "form",
        { method: "post", action: "logout" },
        el("button", {}, icon("log-out"), "Log out"),
      ),
    ),
  );
  return closeOutside(menu);
}

// The stations are tabs of the home page.
const current = !page || page.startsWith("station/") ? "./" : page;

function header() {
  return el(
    "header",
    { class: "site-header" },
    el(
      "a",
      { class: "brand", href: "./" },
      el("img", { src: "static/icon.svg", alt: "", width: 34, height: 34 }),
      el("span", {}, "Radio Diary"),
    ),
    el(
      "nav",
      { "aria-label": "Pages" },
      PAGES.map(([href, name, symbol]) =>
        el("a", { href, "aria-current": href === current && "page" }, icon(symbol), name),
      ),
    ),
    el("div", { class: "header-end" }, el("span", { class: "muted last-sync" })),
  );
}

/** The right side of the header, which depends on the login. */
function account() {
  return isOwner ? userMenu() : el("a", { class: "log-in", href: loginAddress() }, "Log in");
}

document.body.prepend(header());

/** Today, timezone, stations and problems. */
export let status;
await show(main, async () => {
  status = await api("status");
});
if (!status) throw new Error("The page cannot be shown without the app's status.");

/** False for visitors. The server refuses what they may not do; this only leaves it out. */
export const isOwner = Boolean(status.user);
document.querySelector(".header-end").append(account());

const timeZone = status.timezone;
const formats = {
  time: { hour: "2-digit", minute: "2-digit", hourCycle: "h23" },
  date: { day: "numeric", month: "short", year: "numeric" },
};
const timeFormat = new Intl.DateTimeFormat("en-GB", { ...formats.time, timeZone });
const dateFormat = new Intl.DateTimeFormat("en-GB", { ...formats.date, timeZone });
const dayFormat = new Intl.DateTimeFormat("en-GB", { ...formats.date, timeZone: "UTC" });

const longDateFormat = new Intl.DateTimeFormat("en-GB", {
  weekday: "long",
  day: "numeric",
  month: "long",
  year: "numeric",
  timeZone,
});

/** Moments, in milliseconds */
export const formatTime = (moment) => timeFormat.format(moment);
export const formatDate = (moment) => dateFormat.format(moment);
export const formatLongDate = (moment) => longDateFormat.format(moment);
export const formatMoment = (moment) => `${formatDate(moment)}, ${formatTime(moment)}`;
/** With seconds, for logs */
export const secondsFormat = new Intl.DateTimeFormat("en-GB", {
  ...formats.time,
  second: "2-digit",
  timeZone,
});
export const formatSeconds = (moment) => `${formatDate(moment)}, ${secondsFormat.format(moment)}`;
/** Days, as "2026-12-29" */
export const formatDay = (day) => dayFormat.format(new Date(day));
export const addDays = (day, count) => {
  const date = new Date(day);
  date.setUTCDate(date.getUTCDate() + count);
  return date.toISOString().slice(0, 10);
};
export const formatNumber = (number) => number.toLocaleString("en-US");
export const plural = (count, one, many = `${one}s`) =>
  `${formatNumber(count)} ${count === 1 ? one : many}`;
/** The size of a change, without its direction. */
export const percent = (change, base) => {
  const share = Math.abs(change / base) * 100;
  return share > 0 && share < 1 ? "<1%" : `${formatNumber(Math.round(share))}%`;
};

function warnings() {
  if (!isOwner) return [];
  const syncing = status.sync_problems.map(
    ({ station, error, last_ok }) =>
      `${station} is not syncing: ${error}. ` +
      (last_ok ? `Last success: ${formatMoment(last_ok)}.` : "It has never worked."),
  );
  const { error } = status.spotify;
  return error ? [...syncing, `Songs are only matched with Deezer: ${error}`] : syncing;
}

function lastSync(moment) {
  if (!moment) return ["Not synced yet"];
  const isToday = formatDate(moment) === formatDay(status.today);
  return ["Synced", el("strong", {}, isToday ? formatTime(moment) : formatMoment(moment))];
}

function showSync() {
  const problems = warnings();
  const text = document.querySelector(".last-sync");
  text.replaceChildren(...lastSync(status.last_sync));
  text.classList.toggle("problem", problems.length > 0 || !status.last_sync);
  document.querySelector(".warnings")?.remove();
  if (!problems.length) return;
  main.before(
    el(
      "ul",
      { class: "warnings", role: "status" },
      problems.map((problem) => el("li", {}, problem)),
    ),
  );
}
showSync();

/** For pages that stay open: the current day, last sync and problems. */
export async function refreshStatus() {
  const latest = await api("status");
  if (Boolean(latest.user) !== isOwner) {
    location.reload(); // the login ended, or started in another tab
    return new Promise(() => {});
  }
  status = latest;
  showSync();
}

/** Today in the app's timezone, by the clock of this computer: "2026-12-29". */
export const todayNow = () => new Intl.DateTimeFormat("en-CA", { timeZone }).format();

/** A station's name after its logo, if it has one. The logo is looked up if it is not given. */
export function stationName({
  id,
  name,
  logo = status.stations.find((station) => station.id === id)?.logo,
}) {
  return el(
    "span",
    { class: "station-name" },
    logo && el("img", { src: logo, alt: "", width: 24, height: 24 }),
    name,
  );
}

/** An icon that opens another site, with its name next to it or as a tooltip. */
export function external(href, name, label, withText) {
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

/** A button that only has an icon. */
export function iconButton(name, label, onclick) {
  return el(
    "button",
    { type: "button", class: "icon-button", title: label, "aria-label": label, onclick },
    icon(name),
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
  else window.open(songAddress(song), "_blank", "noopener");
}

/** Spotify's player at the bottom of the page. */
function openPlayer(song) {
  const player = el(
    "aside",
    { class: "player", "aria-label": "Player" },
    el("iframe", {
      src: `https://open.spotify.com/embed/track/${song.spotify_id}`,
      title: `Spotify player: ${song.artist} - ${song.title}`,
      allow: "autoplay; encrypted-media; clipboard-write; fullscreen; picture-in-picture",
      height: 80,
    }),
    iconButton("close", "Close the player", () => player.remove()),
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
    const button = iconButton("match", "Find the right song", () =>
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
      button.append("Match");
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
    button.title = on ? "Remove from favourites" : "Add to favourites";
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
      "aria-label": `Favourite: ${song.artist} - ${song.title}`,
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

/** The song on Spotify, or a search for its ISRC there, or the song on Deezer. */
function songAddress(song) {
  if (song.spotify_id) return `https://open.spotify.com/track/${song.spotify_id}`;
  if (canBePlayed(song)) return spotifySearch(`isrc:${song.isrc}`);
  return `https://www.deezer.com/track/${song.deezer_id}`;
}

/**
 * Links to other sites. Songs without a match get a Spotify search. In lists, the match button is
 * before them. It leaves an empty place when it is missing, so that the icons are in columns.
 */
export const songLinks = (song, options) => songElement(song, (current) => links(current, options));

function links(song, { withText = false } = {}) {
  const search = encodeURIComponent(`${song.artist} ${song.title}`);
  return el(
    "span",
    { class: "links" },
    !withText && isOwner && el("span", { class: "match-place" }, matchButton(song)),
    (song.spotify_id && spotifyLink(song.spotify_id, withText)) ||
      (canBePlayed(song) && external(songAddress(song), "search", "Find on Spotify", withText)) ||
      (song.deezer_id && deezerLink(song.deezer_id, withText)) ||
      external(spotifySearch(`${song.artist} ${song.title}`), "search", "Search Spotify", withText),
    external(
      `https://www.youtube.com/results?search_query=${search}`,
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
    "Play",
  );
}

export const coverImage = ({ cover_url: src }) =>
  src && el("img", { src, alt: "", loading: "lazy" });

/** The album cover, which plays the song for the owner. */
function cover(song) {
  if (!isOwner || !canBePlayed(song))
    return el("span", { class: "cover" }, coverImage(song) || icon("music"));
  const label = `Play ${song.title}`;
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

export const songName = (song) => songElement(song, name);

function name(song) {
  return el(
    "span",
    { class: "song" },
    cover(song),
    el(
      "span",
      { class: "label" },
      el("a", { class: "title", href: `song/${song.id}` }, titleParts(song.title)),
      el("span", { class: "muted" }, song.artist),
    ),
  );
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

/** Show the first page of a list and a "Load more" button for the rest. */
export function loadMore(first, fetchPage, addRows) {
  const footer = el("div", { class: "more" });
  const add = (page) => {
    addRows(page);
    footer.replaceChildren(
      page.next
        ? actionButton("Load more", async () => add(await fetchPage(page.next)))
        : el("span", { class: "muted" }, "That's everything."),
    );
  };
  add(first);
  return footer;
}

/**
 * A numbered list with a bar for each count. The first entry has the highest count. On wide
 * screens, it can have two columns.
 */
export function rankedList() {
  const element = el("ol", { class: "top" });
  let most;
  const add = (entries) => {
    const half = Math.ceil(entries.length / 2);
    entries.forEach(([name, plays, extra, star], index) => {
      if (most === undefined) {
        most = plays;
        element.style.setProperty("--digits", formatNumber(most).length);
      }
      element.append(
        el(
          "li",
          {
            style: `--row: ${(index % half) + 1}; --column: ${index < half ? 1 : 2}`,
          },
          el("span", { class: "rank muted" }, element.children.length + 1),
          star,
          name,
          extra,
          el("span", { class: "meter", style: `--share: ${plays / most}` }),
          el("span", { class: "count", title: plural(plays, "play") }, formatNumber(plays)),
        ),
      );
    });
    element.style.setProperty("--rank-digits", String(element.children.length).length);
  };
  return { element, add };
}
