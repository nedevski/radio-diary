// Other names for artists.

import { api, query } from "./api.js";
import { actionButton, el, form, note, section, show } from "./dom.js";
import { plural } from "./format.js";
import { t } from "./i18n.js";

export function aliases() {
  const list = el("div");
  const result = note();
  result.setAttribute("aria-live", "polite");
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
            { class: "actions" },
            `${radio_artist} → ${search_artist}`,
            actionButton(t("Remove"), async () => {
              await api(`admin/aliases${query({ artist_key })}`, { method: "DELETE" });
              await reload();
            }),
          ),
        ),
      ),
    );
  }

  async function add() {
    if (!fields.reportValidity()) return;
    const body = { radio_artist: radio.value, search_artist: search.value };
    const { looked_up_again: count } = await api("admin/aliases", { body });
    result.textContent = count
      ? t("{songs} will be looked up again.", { songs: plural(count, "song") })
      : t("Saved.");
    fields.reset();
    await reload();
  }

  const fields = form(
    { class: "filters" },
    el("label", {}, `${t("On the radio")} `, radio),
    el("label", {}, `${t("On Spotify")} `, search),
    actionButton(t("Add"), add, { class: "primary", type: "submit" }),
  );
  show(list, reload);
  return section(
    t("Artist names"),
    note(t("For artists that the radio and Spotify call something completely different.")),
    list,
    fields,
    result,
  );
}
