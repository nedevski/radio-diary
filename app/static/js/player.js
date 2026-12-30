// Spotify's player at the bottom of the page. It stays until it is closed or another page is opened.

import { el, iconButton } from "./dom.js";
import { songText } from "./format.js";
import { t } from "./i18n.js";

const SPOTIFY = "https://open.spotify.com";

/** The song in the player, its frame, and whether Spotify's part of it can be told what to do. */
let current;

const tell = (command) => current.frame.contentWindow.postMessage({ command }, SPOTIFY);

// These are the messages of Spotify's own script for its player. It is not used, as scripts may
// only come from this app. If the messages ever change, the button in the player still works.
window.addEventListener("message", ({ origin, source, data }) => {
  if (origin !== SPOTIFY || source !== current?.frame.contentWindow) return;
  if (data?.type !== "ready" || current.ready) return;
  current.ready = true;
  tell("play");
});

function close() {
  const { player, opener } = current;
  current = undefined;
  player.remove();
  opener?.focus({ preventScroll: true }); // the keyboard goes on where it was
}

/** Play a song that has a Spotify ID. The song that is already in the player goes on. */
export function openPlayer(song) {
  const opener = document.activeElement;
  if (current?.id === song.spotify_id) {
    current.opener = opener;
    if (current.ready) tell("resume"); // otherwise it starts by itself
    return;
  }
  // A new frame for each song. Another address in the same one would be a step for "Back".
  const frame = el("iframe", {
    src: `${SPOTIFY}/embed/track/${song.spotify_id}`,
    title: t("Spotify player: {song}", { song: songText(song) }),
    allow: "autoplay; encrypted-media; clipboard-write; fullscreen; picture-in-picture",
    height: 80,
  });
  let player = current?.player;
  if (player) {
    current.frame.replaceWith(frame);
  } else {
    player = el(
      "aside",
      { class: "player", "aria-label": t("Player") },
      frame,
      iconButton("close", t("Close the player"), close),
    );
    document.body.append(player);
  }
  current = { id: song.spotify_id, player, frame, opener, ready: false };
}
