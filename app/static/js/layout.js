// What the header shows about the login and the last sync, and the warnings below it.

import { loginAddress, page } from "./api.js";
import { closeOutside, el, icon, main } from "./dom.js";
import { formatDate, formatDay, formatMoment, formatTime } from "./format.js";
import { fromServer, t } from "./i18n.js";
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
        { "aria-label": t("Menu of {user}", { user: status.user }) },
        el("span", { class: "avatar" }, [...status.user][0].toUpperCase()),
        el("span", { class: "user-name" }, status.user),
        icon("chevron-down"),
      ),
      el(
        "div",
        { class: "menu" },
        link("favourites", "star", t("Favourites")),
        link("match", "match", t("Match songs")),
        link("admin", "admin", t("Admin")),
        el(
          "form",
          { method: "post", action: "logout" },
          el("button", {}, icon("log-out"), t("Log out")),
        ),
      ),
    ),
  );
}

function problems() {
  if (!isOwner) return [];
  const syncing = status.sync_problems.map(
    ({ station, error, last_ok }) =>
      `${t("{station} is not syncing: {error}.", { station, error: fromServer(error) })} ${
        last_ok
          ? t("Last success: {moment}.", { moment: formatMoment(last_ok) })
          : t("It has never worked.")
      }`,
  );
  const { error } = status.spotify;
  return error
    ? [...syncing, t("Songs are only matched with Deezer: {error}", { error: fromServer(error) })]
    : syncing;
}

function syncText() {
  const moment = status.last_sync;
  if (!moment) return [el("span", {}, t("Not synced yet"))];
  const isToday = formatDate(moment) === formatDay(status.today);
  return [
    el("span", {}, t("Synced")),
    el("strong", {}, isToday ? formatTime(moment) : formatMoment(moment)),
  ];
}

const lastSync = el("span", { class: "last-sync muted" });
const warnings = el("div", { class: "warnings notice", role: "status" });
main.before(warnings);
const end = document.querySelector(".header-end");
end.prepend(lastSync);
end.append(isOwner ? userMenu() : el("a", { class: "log-in", href: loginAddress() }, t("Log in")));

onStatus(() => {
  const found = problems();
  lastSync.replaceChildren(...syncText());
  lastSync.classList.toggle("problem", found.length > 0 || !status.last_sync);
  warnings.hidden = !found.length;
  warnings.replaceChildren(...found.map((problem) => el("p", {}, problem)));
});
