// Choosing the right song for a name on the radio: select a suggestion, then confirm it.

import {
  actionButton,
  api,
  coverImage,
  deezerLink,
  el,
  iconButton,
  needsReview,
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
 * "onsaved" gets the song that the name belongs to now, also if it has no match. An uncertain
 * match is "current", and can be kept.
 */
export function picker({
  nameId,
  first = fetchSuggestions(nameId),
  buttons = [],
  current: uncertain,
  onsaved,
}) {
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

  const choose = ({ spotify_id, deezer_id }) =>
    save({ method: "PUT", body: spotify_id ? { spotify_id } : { deezer_id } });
  const confirm = actionButton(
    "",
    async () => {
      if (selected) await choose(selected);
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
          uncertain && actionButton("Keep this match", () => choose(uncertain)),
          actionButton("No match", () => save({ method: "DELETE" }), {
            title: "For jingles, shows and songs that cannot be found. Removes a wrong match.",
          }),
        ),
      ),
    ),
  );
}

/** The picker on top of the page, for one name or for all names of a song that needs a review. */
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
    let current = song.state === "weak" && song;
    let names = [];
    if (!id) {
      const details = await api(`songs/${song.id}`);
      if (!needsReview(details.song)) {
        throw new Error("This song was matched in the meantime. Refresh the page to see it.");
      }
      current = details.song.state === "weak" && details.song;
      names = details.names;
      id = names[0].id;
    }
    const saved = (result) => {
      dialog.close();
      onsaved(result);
    };
    const radio = names.map(({ artist, title }) => `${artist} - ${title}`).join(" · ");
    content.replaceChildren(
      current
        ? el(
            "p",
            { class: "muted" },
            `Matched with ${current.artist} - ${current.title}, which may be wrong. `,
            radio && `On the radio: ${radio}. `,
            "Your choice applies to all radio names of this song.",
          )
        : "",
      picker({ nameId: id, current, onsaved: saved }),
    );
  });
}
