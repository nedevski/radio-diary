// Choosing the right song for a name on the radio: select a suggestion, then confirm it.

import {
  actionButton,
  api,
  coverImage,
  deezerLink,
  el,
  iconButton,
  query,
  show,
  spotifyLink,
} from "./common.js";

/** Suggestions for a name. Another text or a Spotify link can be searched for instead. */
export const fetchSuggestions = (nameId, q) =>
  api(`admin/names/${nameId}/suggestions${query({ q })}`);

const length = (seconds) => `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, "0")}`;

function suggestion(entry, onselect) {
  const { spotify_id, deezer_id, artist, title, album, year, duration_s, isrc } = entry;
  const details = [album, year, duration_s && length(duration_s)].filter(Boolean);
  return el(
    "li",
    {},
    el(
      "label",
      {},
      el("input", { type: "radio", name: "suggestion", required: true, onchange: onselect }),
      el("span", { class: "cover" }, coverImage(entry)),
      el(
        "span",
        { class: "label" },
        el("span", { class: "title" }, title),
        el("span", { class: "muted" }, artist),
        el("span", { class: "muted details" }, details.join(" · ")),
        isrc && el("span", { class: "ids" }, "ISRC ", el("code", {}, isrc)),
      ),
    ),
    spotify_id ? spotifyLink(spotify_id) : deezerLink(deezer_id),
  );
}

/**
 * The search box, suggestions and buttons. "first" is a request that was already made, and
 * "onsaved" gets the song that the name belongs to now, also if it has no match.
 */
export function picker({ nameId, first = fetchSuggestions(nameId), buttons = [], onsaved }) {
  let selected;
  const text = el("input", {
    required: true,
    maxlength: 300,
    "aria-label": "Search for a song, or paste a Spotify link",
    placeholder: "Artist and title, or a Spotify link",
  });
  const results = el("div", { class: "results" });

  async function save(options) {
    const { song_id } = await api(`admin/names/${nameId}/track`, options);
    const { song } = await api(`songs/${song_id}`);
    onsaved(song);
  }

  const confirm = actionButton(
    "",
    async () => {
      if (!selected) return;
      const { spotify_id, deezer_id } = selected;
      const body = spotify_id ? { spotify_id } : { deezer_id };
      await save({ method: "PUT", body });
    },
    { type: "submit", class: "primary" },
  );
  const select = (entry) => {
    selected = entry;
    confirm.hidden = !entry;
    hint.hidden = Boolean(entry);
    confirm.textContent = entry ? `Confirm: ${entry.artist} - ${entry.title}` : "";
  };
  const hint = el("span", { class: "muted" }, "Select a song to confirm it.");

  let request = 0;
  const load = (answer) => {
    const current = ++request;
    select(null);
    results.replaceChildren(el("p", { class: "muted" }, "Searching…"));
    return show(results, async () => {
      let data;
      try {
        data = await answer;
      } catch (error) {
        if (current !== request) return;
        throw error;
      }
      if (current !== request) return; // another search was started
      text.value = data.search;
      results.replaceChildren(
        ...data.problems.map((problem) => el("p", { class: "error", role: "alert" }, problem)),
        data.suggestions.length
          ? el(
              "ul",
              { class: "suggestions" },
              data.suggestions.map((entry) => suggestion(entry, () => select(entry))),
            )
          : el("p", { class: "muted" }, "Nothing found. Try another spelling."),
      );
    });
  };

  const search = el("form", { class: "filters", onsubmit: (event) => event.preventDefault() });
  search.append(
    text,
    actionButton(
      "Search",
      async () => {
        if (search.reportValidity()) await load(fetchSuggestions(nameId, text.value));
      },
      { type: "submit" },
    ),
  );
  load(first);
  return el(
    "div",
    { class: "picker" },
    search,
    el(
      "form",
      { onsubmit: (event) => event.preventDefault() },
      results,
      el(
        "div",
        { class: "picker-actions" },
        confirm,
        hint,
        el(
          "div",
          { class: "group" },
          buttons,
          actionButton("No match", () => save({ method: "DELETE" }), {
            title: "For jingles, shows and songs that cannot be found. Removes a wrong match.",
          }),
        ),
      ),
    ),
  );
}

/** The picker on top of the page, for one name or for all names of an unidentified song. */
export function pickerDialog({ song, nameId, identified = false, onsaved }) {
  const content = el("div", {});
  const dialog = el(
    "dialog",
    { class: "picker-dialog", "aria-label": `Find ${song.artist} - ${song.title}` },
    el(
      "div",
      { class: "section-title" },
      el("div", {}, el("h2", {}, song.title), el("span", { class: "muted" }, song.artist)),
      iconButton("close", "Close", () => dialog.close()),
    ),
    identified && el("p", { class: "muted" }, "Only this name on the radio will be changed."),
    content,
  );
  dialog.addEventListener("close", () => dialog.remove());
  dialog.addEventListener("click", ({ target }) => {
    if (target === dialog) dialog.close(); // outside its content
  });
  document.body.append(dialog);
  dialog.showModal();
  show(content, async () => {
    let id = nameId;
    if (!id) {
      const details = await api(`songs/${song.id}`);
      if (details.song.spotify_id || details.song.deezer_id) {
        throw new Error("This song was identified in the meantime. Reload the page to see it.");
      }
      id = details.names[0].id;
    }
    const saved = (result) => {
      dialog.close();
      onsaved(result);
    };
    content.replaceChildren(picker({ nameId: id, onsaved: saved }));
  });
}
