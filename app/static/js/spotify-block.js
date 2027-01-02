// Until when Spotify refuses requests, for where songs are matched by hand.

import { el } from "./dom.js";
import { formatEnd } from "./format.js";
import { t } from "./i18n.js";
import { onStatus, status } from "./status.js";

const isLink = (text) => /open\.spotify\.com|spotify:track:/.test(text ?? "");

const blockText = () => {
  const until = status.spotify.blocked_until;
  return until
    ? t("Spotify is blocked until {moment}. Suggestions are only from Deezer.", {
        moment: formatEnd(until),
      })
    : "";
};

/** A notice as it is now, or nothing. */
export const blockNotice = () => blockText() && el("p", { class: "notice" }, blockText());

/** A notice that comes and goes with the block. "onend" is called when the block is over. */
export function liveBlockNotice(onend) {
  const node = el("div", { role: "status" });
  let shown = "";
  onStatus(() => {
    const text = blockText();
    if (text === shown) return;
    shown = text;
    node.replaceChildren(blockNotice());
    if (!text) onend();
  });
  return node;
}

/** Why a pasted link has no result, or nothing if the block is not the reason. */
export const blockedLink = (text) =>
  isLink(text) &&
  status.spotify.blocked_until &&
  t("This link cannot be looked up until {moment}.", {
    moment: formatEnd(status.spotify.blocked_until),
  });

/** Why a song from Spotify was not saved, or nothing if the block is not the reason. */
export const blockedSave = () =>
  status.spotify.blocked_until &&
  t("Not saved: Spotify is blocked until {moment}.", {
    moment: formatEnd(status.spotify.blocked_until),
  });
