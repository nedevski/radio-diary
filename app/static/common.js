// Shared by all pages: building elements, calling the API, dates and the page header.

const PAGES = [
  ["./", "Stations"],
  ["plays", "Songs"],
  ["stats", "Stats"],
  ["favourites", "Favourites"],
  ["admin", "Admin"],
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

function header() {
  const current = location.pathname.split("/").pop() || "./";
  return el(
    "header",
    { class: "site-header" },
    el(
      "a",
      { class: "brand", href: "./" },
      el("img", { src: "static/icon.svg", alt: "", width: 24, height: 24 }),
      "Radio songs",
    ),
    el(
      "nav",
      { "aria-label": "Pages" },
      PAGES.map(([href, name]) =>
        el("a", { href, "aria-current": href === current && "page" }, name),
      ),
    ),
    el("span", { class: "muted last-sync" }),
    el("form", { method: "post", action: "logout" }, el("button", {}, "Log out")),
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

/** Moments, in milliseconds */
export const formatTime = (moment) => timeFormat.format(moment);
export const formatDate = (moment) => dateFormat.format(moment);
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

document.querySelector(".last-sync").textContent = status.last_sync
  ? `Synced ${formatMoment(status.last_sync)}`
  : "Not synced yet";
const problems = warnings();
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
    { onchange },
    el("option", { value: "" }, "All stations"),
    status.stations.map(({ id, name }) =>
      el("option", { value: id, selected: String(id) === String(selected ?? "") }, name),
    ),
  );
}

export function external(href, label) {
  return el("a", { href, target: "_blank", rel: "noopener" }, label);
}

/** Play a song in Spotify's player at the bottom of the page. */
function play(song) {
  const close = el("button", { type: "button", onclick: () => player.remove() }, "Close");
  const player = el(
    "aside",
    { class: "player", "aria-label": "Player" },
    el("iframe", {
      src: `https://open.spotify.com/embed/track/${song.spotify_id}`,
      title: `Spotify player: ${song.artist} - ${song.title}`,
      allow: "autoplay; encrypted-media; clipboard-write; fullscreen; picture-in-picture",
      height: 80,
    }),
    close,
  );
  document.querySelector(".player")?.remove();
  document.body.append(player);
}

/** A star that is filled for favourites. All stars of the same song change together. */
export function favouriteButton(song) {
  const update = (button, on) => {
    button.textContent = on ? "★" : "☆";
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
      class: "favourite",
      "data-song": song.id,
      "aria-label": `Favourite: ${song.artist} - ${song.title}`,
    },
  );
  update(button, song.favourite);
  return button;
}

/** Star, play button and Spotify link if the song is matched, otherwise search links. */
export function songLinks(song) {
  const search = encodeURIComponent(`${song.artist} ${song.title}`);
  return el(
    "span",
    { class: "links" },
    favouriteButton(song),
    song.spotify_id &&
      el(
        "button",
        {
          type: "button",
          class: "play",
          "aria-label": `Play ${song.title}`,
          onclick: () => play(song),
        },
        "▶ Play",
      ),
    song.spotify_id
      ? external(`https://open.spotify.com/track/${song.spotify_id}`, "Spotify")
      : external(`https://open.spotify.com/search/${search}`, "Search Spotify"),
    external(`https://www.youtube.com/results?search_query=${search}`, "YouTube"),
  );
}

export function songName(song) {
  return el(
    "span",
    { class: "song" },
    el("a", { class: "title", href: `song?id=${song.id}` }, song.title),
    el("span", { class: "muted" }, song.artist),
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
          el("span", { class: "count", title: plural(plays, "play") }, formatNumber(plays)),
          el("span", { class: "meter", style: `--share: ${plays / most}` }),
        ),
      );
    }
  };
  return { element, add };
}
