// Shared by all pages: building elements, calling the API, dates and the page header.

const PAGES = [
  ["./", "Stations"],
  ["plays", "Songs"],
  ["stats", "Stats"],
  ["favourites", "Favourites"],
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

/** Call the API. A body makes it a POST, unless another method is given. */
export async function api(path, { body, method = body ? "POST" : "GET" } = {}) {
  let response;
  try {
    response = await fetch(`api/${path}`, {
      method,
      headers: body && { "Content-Type": "application/json" },
      body: body && JSON.stringify(body),
    });
  } catch {
    throw new Error("The app cannot be reached.");
  }
  if (response.status === 401) {
    const page = location.pathname.split("/").pop() + location.search;
    location.href = `login?next=${encodeURIComponent(page)}`;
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

const icon = (name) => el("span", { class: `icon icon-${name}`, "aria-hidden": "true" });

function userMenu(current) {
  const menu = el(
    "details",
    { class: "user-menu" },
    el(
      "summary",
      {},
      el("span", { class: "avatar" }, icon("user")),
      el("span", { class: "user-name" }),
      icon("chevron-down"),
    ),
    el(
      "div",
      { class: "menu" },
      el("a", { href: "admin", "aria-current": current === "admin" && "page" }, "Admin"),
      el("form", { method: "post", action: "logout" }, el("button", {}, "Log out")),
    ),
  );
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

function header() {
  const current = location.pathname.split("/").pop() || "./";
  return el(
    "header",
    { class: "site-header" },
    el(
      "a",
      { class: "brand", href: "./" },
      el("img", { src: "static/icon.svg", alt: "", width: 24, height: 24 }),
      el("span", {}, "Radio songs"),
    ),
    el(
      "nav",
      { "aria-label": "Pages" },
      PAGES.map(([href, name]) =>
        el("a", { href, "aria-current": href === current && "page" }, name),
      ),
    ),
    el("span", { class: "muted last-sync" }),
    userMenu(current),
  );
}

document.body.prepend(header());

/** Today, timezone, stations and problems. */
export let status;
await show(main, async () => {
  status = await api("status");
});
if (!status) throw new Error("The page cannot be shown without the app's status.");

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
  const syncing = status.sync_problems.map(
    ({ station, error, last_ok }) =>
      `${station} is not syncing: ${error}. ` +
      (last_ok ? `Last success: ${formatMoment(last_ok)}.` : "It has never worked."),
  );
  const { error } = status.spotify;
  return error ? [...syncing, `Songs are not being matched: ${error}`] : syncing;
}

function lastSync(moment) {
  if (!moment) return "Not synced yet";
  const isToday = formatDate(moment) === formatDay(status.today);
  return `Synced ${isToday ? formatTime(moment) : formatMoment(moment)}`;
}

document.querySelector(".user-name").textContent = status.user;
const problems = warnings();
const syncText = document.querySelector(".last-sync");
syncText.textContent = lastSync(status.last_sync);
syncText.classList.toggle("problem", problems.length > 0 || !status.last_sync);
if (problems.length) {
  main.before(
    el(
      "ul",
      { class: "warnings", role: "status" },
      problems.map((text) => el("li", {}, text)),
    ),
  );
}

export function stationSelect(selected, onchange) {
  return el(
    "select",
    { onchange, "aria-label": "Station" },
    el("option", { value: "" }, "All stations"),
    status.stations.map(({ id, name }) =>
      el("option", { value: id, selected: String(id) === String(selected ?? "") }, name),
    ),
  );
}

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

/** A button that only has an icon. */
export function iconButton(name, label, onclick) {
  return el(
    "button",
    { type: "button", class: "icon-button", title: label, "aria-label": label, onclick },
    icon(name),
  );
}

/** Play a song in Spotify's player at the bottom of the page. */
function play(song) {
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

/** A star that is filled for favourites. All stars of the same song change together. */
export function favouriteButton(song) {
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
      for (const star of document.querySelectorAll(`.favourite[data-song="${song.id}"]`)) {
        update(star, wanted);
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

/** Star and links to Spotify and YouTube. Songs that are not matched get a Spotify search. */
export function songLinks(song, { withText = false } = {}) {
  const search = encodeURIComponent(`${song.artist} ${song.title}`);
  const found = song.spotify_id;
  return el(
    "span",
    { class: "links" },
    favouriteButton(song),
    found
      ? external(`https://open.spotify.com/track/${found}`, "spotify", "Spotify", withText)
      : external(`https://open.spotify.com/search/${search}`, "search", "Search Spotify", withText),
    external(
      `https://www.youtube.com/results?search_query=${search}`,
      "youtube",
      "YouTube",
      withText,
    ),
  );
}

export function playButton(song) {
  return el(
    "button",
    { type: "button", class: "primary", onclick: () => play(song) },
    icon("play"),
    "Play",
  );
}

/** The album cover, which plays the song. */
function cover(song) {
  if (!song.spotify_id) return el("span", { class: "cover" }, icon("music"));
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
    song.cover_url && el("img", { src: song.cover_url, alt: "", loading: "lazy" }),
    icon("play"),
  );
}

/** "Heroes - 2017 Remaster", with the version less prominent. */
export function titleParts(title) {
  const [name, version] = title.split(/\s+-\s+(.*)/);
  return version ? [name, el("span", { class: "version" }, ` - ${version}`)] : [title];
}

export function songName(song) {
  return el(
    "span",
    { class: "song" },
    cover(song),
    el(
      "span",
      { class: "label" },
      el("a", { class: "title", href: `song?id=${song.id}` }, titleParts(song.title)),
      el("span", { class: "muted" }, song.artist),
    ),
  );
}

/** A box to paste the right Spotify link for a name on the radio. */
export function trackForm(nameId, song, onsaved) {
  const link = el("input", {
    required: true,
    "aria-label": `Spotify link for ${song.artist} - ${song.title}`,
    placeholder: "https://open.spotify.com/track/…",
  });
  const form = el("form", { class: "actions", onsubmit: (event) => event.preventDefault() }, link);
  form.append(
    actionButton(
      "Save",
      async () => {
        if (!form.reportValidity()) return;
        const body = { link: link.value };
        onsaved(await api(`admin/names/${nameId}/track`, { method: "PUT", body }));
      },
      { type: "submit" },
    ),
  );
  return form;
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

/** A numbered list with a bar for each count. The first entry has the highest count. */
export function rankedList() {
  const element = el("ol", { class: "top" });
  let most;
  const add = (entries) => {
    for (const [name, plays, extra] of entries) {
      most ??= plays;
      element.append(
        el(
          "li",
          {},
          el("span", { class: "rank muted" }, element.children.length + 1),
          name,
          extra,
          el("span", { class: "meter", style: `--share: ${plays / most}` }),
          el("span", { class: "count", title: plural(plays, "play") }, formatNumber(plays)),
        ),
      );
    }
  };
  return { element, add };
}
