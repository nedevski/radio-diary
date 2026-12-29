// How far the match of a song is, shown as a small shape in a color.

import { el } from "./common.js";

/** The name in the filter, and what the shape means. Complete songs have no shape. */
export const STATES = {
  waiting: ["Waiting for search", "Will be looked up soon"],
  waiting_spotify: ["Waiting for Spotify", "Not found on Deezer, waiting for Spotify"],
  error: ["Error, will retry", "The lookup failed with an error, and will be tried again"],
  failed: ["Failed", "The lookup failed three times, to be matched by hand"],
  review: ["Needs manual review", "Not found, to be matched by hand"],
  weak: ["Weak match", "Uncertain match, please check it"],
  no_link: ["Spotify link missing", "Matched, but not looked up on Spotify yet"],
  not_on_spotify: ["Not on Spotify", "Matched, but not found on Spotify"],
  no_match: ["No match", "Marked as having no match"],
  complete: ["Complete", null],
};

/** Only the shape. It keeps its place if there is none, so that the text after it is aligned. */
export const shape = (state) => el("span", { class: `state ${state}`, "aria-hidden": "true" });

/** The shape of a song, with its meaning as a tooltip. */
export function songState({ state, failed }) {
  const [, text] = STATES[state] ?? [];
  if (!text) return shape(state);
  const matched = ["weak", "no_link", "not_on_spotify"].includes(state);
  const meaning = matched && failed ? `${text}. The last lookup failed with an error` : text;
  return el("span", {
    class: `state ${state}`,
    title: meaning,
    role: "img",
    "aria-label": meaning,
  });
}
