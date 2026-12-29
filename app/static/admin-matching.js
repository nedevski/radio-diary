// Songs the app could not find on Spotify, and other names for artists.

import {
  actionButton,
  api,
  el,
  formatNumber,
  loadMore,
  plural,
  query,
  show,
  songLinks,
  songName,
  status,
  trackForm,
} from "./common.js";

function unmatchedRow({ song, plays, name_id }) {
  const row = el(
    "tr",
    {},
    el("td", {}, songName(song)),
    el("td", {}, formatNumber(plays)),
    el("td", {}, songLinks(song)),
    el(
      "td",
      {},
      trackForm(name_id, song, ({ song_id }) => {
        row.replaceChildren(
          el("td", { colspan: 4 }, "Saved: ", el("a", { href: `song?id=${song_id}` }, song.title)),
        );
      }),
    ),
  );
  return row;
}

export function unmatched() {
  const content = el("div");
  const { configured, pending } = status.spotify;
  const waiting = configured
    ? `${plural(pending, "song")} waiting to be looked up.`
    : "Songs are not looked up, because the Spotify keys are not set in .env.";
  show(content, async () => {
    const fetchPage = (offset) => api(`admin/unmatched${query({ offset })}`);
    const page = await fetchPage();
    if (!page.songs.length) {
      content.append(el("p", { class: "muted" }, "There are no unmatched songs."));
      return;
    }
    const body = el("tbody");
    const footer = loadMore(page, fetchPage, ({ songs }) =>
      body.append(...songs.map(unmatchedRow)),
    );
    content.append(
      el(
        "table",
        { class: "stack" },
        el(
          "thead",
          {},
          el(
            "tr",
            {},
            ["Song", "Plays", "Find it", "Spotify link"].map((name) =>
              el("th", { scope: "col" }, name),
            ),
          ),
        ),
        body,
      ),
      footer,
    );
  });
  return el(
    "section",
    { class: "card" },
    el("h2", {}, "Songs not found on Spotify"),
    (!configured || pending > 0) && el("p", { class: "muted" }, waiting),
    content,
  );
}

export function aliases() {
  const list = el("div");
  const result = el("p", { class: "muted", "aria-live": "polite" });
  const radio = el("input", { required: true, placeholder: "ЕЛ ЗЕТ" });
  const search = el("input", { required: true, placeholder: "LZ" });

  async function reload() {
    const { aliases: entries } = await api("admin/aliases");
    list.replaceChildren(
      el(
        "ul",
        { class: "names" },
        entries.map(({ artist_key, radio_artist, search_artist }) =>
          el(
            "li",
            {},
            el(
              "div",
              { class: "actions" },
              `${radio_artist} → ${search_artist}`,
              actionButton("Remove", async () => {
                await api(`admin/aliases${query({ artist_key })}`, { method: "DELETE" });
                await reload();
              }),
            ),
          ),
        ),
      ),
    );
  }

  const form = el("form", { class: "filters", onsubmit: (event) => event.preventDefault() });
  form.append(
    el("label", {}, "On the radio ", radio),
    el("label", {}, "On Spotify ", search),
    actionButton(
      "Add",
      async () => {
        if (!form.reportValidity()) return;
        const body = { radio_artist: radio.value, search_artist: search.value };
        const { looked_up_again: count } = await api("admin/aliases", { body });
        result.textContent = count ? `${plural(count, "song")} will be looked up again.` : "Saved.";
        form.reset();
        await reload();
      },
      { class: "primary", type: "submit" },
    ),
  );
  show(list, reload);
  return el(
    "section",
    { class: "card" },
    el("h2", {}, "Artist names"),
    el(
      "p",
      { class: "muted" },
      "For artists that the radio and Spotify call something completely different.",
    ),
    list,
    form,
    result,
  );
}
