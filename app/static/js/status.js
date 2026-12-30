// What every page needs to know first: today, the stations, who is looking, and problems.

import { api, leaving } from "./api.js";
import { el, icon, main, show } from "./dom.js";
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
