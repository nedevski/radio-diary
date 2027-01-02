// Choosing the right song for a name on the radio: select a suggestion, then confirm it.

import { api, query } from "./api.js";
import { actionButton, el, form, iconButton, note, show, titleRow } from "./dom.js";
import { songText } from "./format.js";
import { fromServer, t } from "./i18n.js";
import { coverImage, deezerLink, needsReview, spotifyLink } from "./songs.js";
import { blockedLink, blockedSave, blockNotice } from "./spotify-block.js";
import { refreshStatus, setSpotifyBlock } from "./status.js";

/** Suggestions for a name. Another text or a Spotify link can be searched for instead. */
export async function fetchSuggestions(nameId, q) {
  const answer = await api(`admin/names/${nameId}/suggestions${query({ q })}`);
  setSpotifyBlock(answer.spotify_blocked_until); // now, as the answer may be shown much later
  return answer;
}

/** "3:07" */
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
 * match is "current", and can be kept. "notice" is false if the page itself shows that Spotify is
 * blocked.
 */
export function picker({
  nameId,
  first = fetchSuggestions(nameId),
  buttons = [],
  current: uncertain,
  notice = true,
  onsaved,
}) {
  let selected;
  const text = el("input", {
    required: true,
    maxlength: 300,
    "aria-label": t("Search for a song, or paste a Spotify link"),
    placeholder: t("Artist and title, or a Spotify link"),
  });
  const results = el("div", { class: "results" });

  async function save(options) {
    const { song_id } = await api(`admin/names/${nameId}/track`, options);
    const { song } = await api(`songs/${song_id}`);
    onsaved(song);
  }

  async function choose({ spotify_id, deezer_id }) {
    try {
      await save({ method: "PUT", body: spotify_id ? { spotify_id } : { deezer_id } });
    } catch (error) {
      if (!spotify_id || error.status !== 503) throw error;
      await refreshStatus(); // the block may have started after the suggestions were loaded
      throw new Error(blockedSave() || error.message);
    }
  }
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
    confirm.textContent = entry ? t("Confirm: {song}", { song: songText(entry) }) : "";
  };
  const hint = el("span", { class: "muted" }, t("Select a song to confirm it."));

  let request = 0;
  const load = (answer, typed) => {
    const current = ++request;
    select(null);
    results.replaceChildren(note(t("Searching…")));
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
        (notice && blockNotice()) || "",
        ...data.problems.map((problem) =>
          el("p", { class: "error", role: "alert" }, fromServer(problem)),
        ),
        data.suggestions.length
          ? el(
              "ul",
              { class: "suggestions" },
              data.suggestions.map((entry) => suggestion(entry, () => select(entry))),
            )
          : note(blockedLink(typed) || t("Nothing found. Try another spelling.")),
      );
    });
  };

  const search = form({ class: "filters" });
  search.append(
    text,
    actionButton(
      t("Search"),
      async () => {
        if (search.reportValidity()) await load(fetchSuggestions(nameId, text.value), text.value);
      },
      { type: "submit" },
    ),
  );
  load(first);
  return el(
    "div",
    { class: "picker" },
    search,
    form(
      {},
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
          uncertain && actionButton(t("Keep this match"), () => choose(uncertain)),
          actionButton(t("No match"), () => save({ method: "DELETE" }), {
            title: t("For jingles, shows and songs that cannot be found. Removes a wrong match."),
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
    { class: "picker-dialog", "aria-label": t("Find {song}", { song: songText(song) }) },
    titleRow(
      el("div", {}, el("h2", {}, song.title), el("span", { class: "muted" }, song.artist)),
      iconButton("close", t("Close"), () => dialog.close()),
    ),
    identified && note(t("Only this name on the radio will be changed.")),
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
        throw new Error(t("This song was matched in the meantime. Refresh the page to see it."));
      }
      current = details.song.state === "weak" && details.song;
      names = details.names;
      id = names[0].id;
    }
    const saved = (result) => {
      dialog.close();
      onsaved(result);
    };
    const radio = names.map(songText).join(" · ");
    content.replaceChildren(
      current
        ? note(
            `${t("Matched with {song}, which may be wrong.", { song: songText(current) })} `,
            radio && `${t("On the radio: {name}", { name: radio })}. `,
            t("Your choice applies to all radio names of this song."),
          )
        : "",
      picker({ nameId: id, current, onsaved: saved }),
    );
  });
}
