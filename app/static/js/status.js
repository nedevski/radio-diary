// What every page needs to know first: today, the stations, who is looking, and problems.

import { api, leaving } from "./api.js";
import { el, followHere, icon, main, show } from "./dom.js";
import { t } from "./i18n.js";

/** Today, timezone, stations and problems. */
export let status;
await show(main, async () => {
  status = await api("status");
});
if (!status) throw new Error(t("The page cannot be shown without the app's status."));

/** False for visitors. The server refuses what they may not do; this only leaves it out. */
export const isOwner = Boolean(status.user);

const listeners = [];

/** Call a function now, and each time the status was loaded again. */
export function onStatus(listener) {
  listeners.push(listener);
  listener();
}

/** For pages that stay open: the current day, last sync and problems. */
export async function refreshStatus() {
  const latest = await api("status");
  if (Boolean(latest.user) !== isOwner) {
    location.reload(); // the login ended, or started in another tab
    return leaving();
  }
  status = latest;
  for (const listener of listeners) listener();
}

/** Spotify's block as a newer answer has it: its end in milliseconds, or null. */
export function setSpotifyBlock(until) {
  if (status.spotify.blocked_until === until) return;
  status.spotify.blocked_until = until;
  for (const listener of listeners) listener();
}

const logoOf = (wanted) => status.stations.find(({ id }) => id === wanted)?.logo;
const logoImage = (src) => el("img", { src, alt: "", width: 24, height: 24 });

/** A station's name after its logo, if it has one. The logo is looked up if it is not given. */
export const stationName = ({ id, name, logo = logoOf(id) }) =>
  el("span", { class: "station-name" }, logo && logoImage(logo), name);

export const allStations = (name) => el("span", { class: "station-name" }, icon("radio"), name);

/** Only the logo of a station, with its name as a tooltip. */
export function stationLogo({ id, name }) {
  const logo = logoOf(id);
  return el(
    "span",
    { class: "station-logo", role: "img", title: name, "aria-label": name },
    logo ? logoImage(logo) : icon("radio"),
  );
}

/**
 * All stations and each of them, as links. "address" and "onchoose" get a station, or nothing for
 * all of them. With "onchoose", the page stays open. Set "value" to the chosen station, and
 * "counts" to a function that returns the number of a station.
 */
export function stationTabs({ address, onchoose, counted = false }) {
  const tabs = [undefined, ...status.stations].map((station) => {
    const count = counted && el("span", { class: "count" });
    const name = station ? stationName(station) : allStations(t("All"));
    const onclick = onchoose && followHere(() => onchoose(station));
    return { station, count, link: el("a", { href: address(station), onclick }, name, count) };
  });
  return {
    node: el(
      "nav",
      { class: "station-tabs", "aria-label": t("Stations") },
      tabs.map(({ link }) => link),
    ),
    set value(chosen) {
      for (const { station, link } of tabs) {
        if (station === chosen) link.setAttribute("aria-current", "page");
        else link.removeAttribute("aria-current");
      }
    },
    set counts(of) {
      for (const { station, count } of tabs) count.textContent = of(station);
    },
    /** On phones, the chosen station can be outside the line. */
    reveal() {
      for (const { link } of tabs)
        if (link.hasAttribute("aria-current")) link.scrollIntoView({ block: "nearest" });
    },
  };
}
