// Other names for artists.

import { actionButton, api, el, plural, query, show } from "./common.js";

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
    {},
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
