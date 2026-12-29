// The search field of the song list, with a few artists and songs while typing.

import { api, coverImage, el, icon, iconButton, query, titleParts } from "./common.js";

const MIN_LETTERS = 2;
const WAIT_MS = 250; // after the last letter, so that a word is one request

/**
 * "onsearch" gets the text after Enter, or "" to show everything. "onchoose" gets the filter for
 * the chosen artist or song.
 */
export function searchField({ onsearch, onchoose }) {
  const answers = new Map(); // by text, until the page is closed
  let options = [];
  let active = -1;
  let timer;
  let running; // the request that can be cancelled
  let filtered = false;

  const input = el("input", {
    type: "text",
    role: "combobox",
    placeholder: "Search artists and songs",
    "aria-label": "Search artists and songs",
    "aria-autocomplete": "list",
    "aria-controls": "suggestions",
    "aria-expanded": "false",
    autocomplete: "off",
    autocapitalize: "none",
    spellcheck: "false",
    enterkeyhint: "search",
    maxlength: 100,
    oninput: () => {
      close();
      showClear();
      if (text().length >= MIN_LETTERS) timer = setTimeout(suggest, WAIT_MS);
    },
    onkeydown: press,
    onblur: () => close(),
  });
  const clear = iconButton("close", "Clear search", () => {
    set("");
    if (filtered) onsearch("");
    input.focus();
  });
  const list = el("div", {
    class: "menu",
    id: "suggestions",
    role: "listbox",
    "aria-label": "Suggestions",
    hidden: true,
    // Keep the focus in the field, also when the list is scrolled
    onmousedown: (event) => event.preventDefault(),
  });
  const node = el("div", { class: "search", role: "search" }, icon("search"), input, clear, list);

  const text = () => input.value.trim();

  function showClear() {
    clear.hidden = !input.value && !filtered;
  }

  function set(value) {
    close();
    input.value = value;
    showClear();
  }

  /** Close the list, and forget the suggestions that are on their way. */
  function close() {
    clearTimeout(timer);
    running?.abort();
    running = undefined;
    list.hidden = true;
    options = [];
    active = -1;
    input.setAttribute("aria-expanded", "false");
    input.removeAttribute("aria-activedescendant");
  }

  async function suggest() {
    close();
    const wanted = text();
    const key = wanted.toLowerCase();
    if (!answers.has(key)) {
      const request = new AbortController();
      running = request;
      try {
        const answer = await api(`search${query({ q: wanted })}`, { signal: request.signal });
        if (request.signal.aborted) return;
        answers.set(key, answer);
      } catch (error) {
        if (!request.signal.aborted)
          open(el("p", { class: "error", role: "alert" }, error.message));
        return;
      }
    }
    const { artists, songs } = answers.get(key);
    open(
      group("Artists", artists, ({ key: artist, name }) =>
        option({ artist }, name, icon("user"), el("span", { class: "title" }, name)),
      ),
      group("Songs", songs, (song) =>
        option(
          { song: song.id },
          `${song.artist} - ${song.title}`,
          el("span", { class: "cover" }, coverImage(song) || icon("music")),
          el(
            "span",
            { class: "label" },
            el("span", { class: "title" }, titleParts(song.title)),
            el("span", { class: "muted" }, song.artist),
          ),
        ),
      ),
      !artists.length && !songs.length && el("p", { class: "muted" }, "Nothing found"),
    );
  }

  function open(...content) {
    list.replaceChildren(...content.filter(Boolean));
    options = [...list.querySelectorAll('[role="option"]')];
    options.forEach((node, index) => {
      node.id = `suggestion-${index}`;
    });
    list.hidden = false;
    input.setAttribute("aria-expanded", "true");
  }

  const group = (name, items, make) =>
    items.length > 0 &&
    el(
      "div",
      { role: "group", "aria-label": name },
      el("div", { class: "group-name muted", "aria-hidden": "true" }, name),
      items.map(make),
    );

  const option = (filter, name, ...content) =>
    el(
      "div",
      {
        role: "option",
        "aria-selected": "false",
        onclick: () => {
          set(name);
          onchoose(filter);
        },
      },
      content,
    );

  /** Select an option with the keyboard. -1 is the field itself. */
  function select(index) {
    active = index;
    options.forEach((node, position) => {
      node.setAttribute("aria-selected", String(position === index));
    });
    const chosen = options[index];
    if (chosen) input.setAttribute("aria-activedescendant", chosen.id);
    else input.removeAttribute("aria-activedescendant");
    chosen?.scrollIntoView({ block: "nearest" });
  }

  function press(event) {
    if (event.isComposing) return;
    if (event.key === "Enter") {
      event.preventDefault();
      if (options[active]) {
        options[active].click();
        return;
      }
      close();
      if (text() || filtered) onsearch(text());
    } else if (event.key === "Escape" && !list.hidden) {
      event.preventDefault();
      close();
    } else if (event.key === "ArrowDown" || event.key === "ArrowUp") {
      event.preventDefault();
      if (list.hidden) {
        if (text().length >= MIN_LETTERS) suggest();
        return;
      }
      const places = options.length + 1;
      const step = event.key === "ArrowDown" ? 1 : -1;
      select(((active + 1 + step + places) % places) - 1);
    }
  }

  showClear();
  return {
    node,
    set,
    /** Whether the list below is limited by a search, which the clear button can undo. */
    set filtered(value) {
      filtered = value;
      showClear();
    },
  };
}
