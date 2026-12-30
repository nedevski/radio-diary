// What the header shows about the login and the last sync, and the warnings below it.

import { loginAddress, page } from "./api.js";
import { closeOutside, el, icon, main } from "./dom.js";
import { formatDate, formatDay, formatMoment, formatTime } from "./format.js";
import { isOwner, onStatus, status } from "./status.js";

function userMenu() {
  const link = (href, symbol, name) =>
    el("a", { href, "aria-current": page === href && "page" }, icon(symbol), name);
  return closeOutside(
    el(
      "details",
      { class: "user-menu" },
      el(
        "summary",
        { "aria-label": `Menu of ${status.user}` },
        el("span", { class: "avatar" }, [...status.user][0].toUpperCase()),
        el("span", { class: "user-name" }, status.user),
        icon("chevron-down"),
      ),
      el(
        "div",
        { class: "menu" },
        link("favourites", "star", "Favourites"),
        link("match", "match", "Match songs"),
        link("admin", "admin", "Admin"),
        el(
          "form",
          { method: "post", action: "logout" },
          el("button", {}, icon("log-out"), "Log out"),
        ),
      ),
    ),
  );
}

function problems() {
  if (!isOwner) return [];
  const syncing = status.sync_problems.map(
    ({ station, error, last_ok }) =>
      `${station} is not syncing: ${error}. ` +
      (last_ok ? `Last success: ${formatMoment(last_ok)}.` : "It has never worked."),
  );
  const { error } = status.spotify;
  return error ? [...syncing, `Songs are only matched with Deezer: ${error}`] : syncing;
}

function syncText() {
  const moment = status.last_sync;
  if (!moment) return ["Not synced yet"];
  const isToday = formatDate(moment) === formatDay(status.today);
  return ["Synced", el("strong", {}, isToday ? formatTime(moment) : formatMoment(moment))];
}

const lastSync = el("span", { class: "last-sync muted" });
const warnings = el("div", { class: "warnings", role: "status" });
main.before(warnings);
document
  .querySelector(".header-end")
  .append(
    lastSync,
    isOwner ? userMenu() : el("a", { class: "log-in", href: loginAddress() }, "Log in"),
  );

onStatus(() => {
  const found = problems();
  lastSync.replaceChildren(...syncText());
  lastSync.classList.toggle("problem", found.length > 0 || !status.last_sync);
  warnings.hidden = !found.length;
  warnings.replaceChildren(...found.map((problem) => el("p", {}, problem)));
});
