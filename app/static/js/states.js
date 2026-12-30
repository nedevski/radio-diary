// How far the match of a song is, shown as a small shape in a color.

import { el } from "./dom.js";
import { t } from "./i18n.js";

/** The name in the filter, and what the shape means. Complete songs have no shape. */
export const STATES = {
  waiting: [t("Waiting for search"), t("Will be looked up soon")],
  waiting_spotify: [t("Waiting for Spotify"), t("Not found on Deezer, waiting for Spotify")],
  error: [t("Error, will retry"), t("The lookup failed with an error, and will be tried again")],
  failed: [t("Failed"), t("The lookup failed three times, to be matched by hand")],
  review: [t("Needs manual review"), t("Not found, to be matched by hand")],
  weak: [t("Weak match"), t("Uncertain match, please check it")],
  no_link: [t("Spotify link missing"), t("Matched, but not looked up on Spotify yet")],
  not_on_spotify: [t("Not on Spotify"), t("Matched, but not found on Spotify")],
  no_match: [t("No match"), t("Marked as having no match")],
  complete: [t("Complete"), null],
};

/** Only the shape. It keeps its place if there is none, so that the text after it is aligned. */
export const shape = (state) => el("span", { class: `state ${state}`, "aria-hidden": "true" });

/** The shape of a song, with its meaning as a tooltip. */
export function songState({ state, failed }) {
  const [, text] = STATES[state] ?? [];
  if (!text) return shape(state);
  const matched = ["weak", "no_link", "not_on_spotify"].includes(state);
  const meaning =
    matched && failed ? t("{state}. The last lookup failed with an error", { state: text }) : text;
  return el("span", {
    class: `state ${state}`,
    title: meaning,
    role: "img",
    "aria-label": meaning,
  });
}
