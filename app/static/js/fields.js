// Filters that the browser's own fields cannot show: lists with icons, and days as dd-mm-yyyy.

import { closeOutside, el, icon, iconButton } from "./dom.js";
import { addDays, formatLongMonth, WEEKDAYS } from "./format.js";
import { t } from "./i18n.js";
import { allStations, stationName, status } from "./status.js";

/** A button that opens a menu. "keys" has how many buttons each arrow key moves the focus. */
function field(menu, keys, onopen) {
  const summary = el("summary", {});
  const node = closeOutside(el("details", { class: "pick" }, summary, menu));
  node.addEventListener("toggle", () => {
    menu.style.left = "";
    if (!node.open) return;
    onopen();
    // Keep it on the screen
    const outside = menu.getBoundingClientRect().right + 8 - document.documentElement.clientWidth;
    if (outside > 0) menu.style.left = `${-outside}px`;
    menu.querySelector('[aria-pressed="true"]')?.focus({ preventScroll: true });
  });
  menu.addEventListener("keydown", (event) => {
    const buttons = [...menu.querySelectorAll("[aria-pressed]:not(:disabled)")];
    const index = buttons.indexOf(document.activeElement);
    if (index < 0 || !keys[event.key]) return;
    event.preventDefault();
    buttons[index + keys[event.key]]?.focus();
  });
  return {
    node,
    describe(label, text, ...content) {
      summary.replaceChildren(...content, icon("chevron-down"));
      summary.setAttribute("aria-label", `${label}: ${text}`);
    },
    close() {
      node.open = false;
      summary.focus();
    },
  };
}

/**
 * A list to choose from. Each option has a value, a text, and "content", which makes what is
 * shown. The first one is used if the selected value does not exist. With "clearLabel", a button
 * goes back to the first one. Setting "value" does not call "onchange".
 */
export function choice(label, options, selected, onchange, clearLabel) {
  const buttons = options.map((option) =>
    el(
      "button",
      {
        type: "button",
        onclick: () => {
          choose(option);
          menu.close();
          onchange(option.value);
        },
      },
      option.content(),
    ),
  );
  const list = el("div", { class: "menu", role: "group", "aria-label": label }, buttons);
  const menu = field(list, { ArrowUp: -1, ArrowDown: 1 }, () => {});
  const clear =
    clearLabel &&
    iconButton("close", clearLabel, () => {
      choose(options[0]);
      menu.close();
      onchange(options[0].value);
    });
  const choose = (option) => {
    if (clear) clear.hidden = option === options[0];
    buttons.forEach((button, index) => {
      button.setAttribute("aria-pressed", options[index] === option);
    });
    menu.describe(label, option.text, option.content());
  };
  const select = (wanted) =>
    choose(options.find(({ value }) => value === String(wanted ?? "")) ?? options[0]);
  select(selected);
  return {
    node: clear ? el("div", { class: "clearable" }, menu.node, clear) : menu.node,
    set value(value) {
      select(value);
    },
  };
}

export const stationChoice = (selected, onchange) =>
  choice(
    t("Station"),
    [
      {
        value: "",
        text: t("All stations"),
        content: () => allStations(t("All stations")),
      },
      ...status.stations.map((station) => ({
        value: String(station.id),
        text: station.name,
        content: () => stationName(station),
      })),
    ],
    selected,
    onchange,
    t("Show all stations"),
  );

/** A day up to today, as "2026-12-30". It is shown as 30-12-2026, and weeks start on Monday. */
export function dateField(label, onchange) {
  let value = "";
  let month; // its first day
  const title = el("strong", { "aria-live": "polite" });
  const days = el("div", { class: "days" });
  const move = (count) => {
    const date = new Date(month);
    date.setUTCMonth(date.getUTCMonth() + count);
    month = date.toISOString().slice(0, 10);
    draw();
  };
  const next = iconButton("chevron-right", t("Next month"), () => move(1));
  const menu = field(
    el(
      "div",
      { class: "menu calendar", role: "group", "aria-label": label },
      el(
        "div",
        { class: "month" },
        iconButton("chevron-left", t("Previous month"), () => move(-1)),
        title,
        next,
      ),
      days,
    ),
    { ArrowLeft: -1, ArrowRight: 1, ArrowUp: -7, ArrowDown: 7 },
    () => {
      month = `${(value || status.today).slice(0, 7)}-01`;
      draw();
    },
  );

  function draw() {
    title.textContent = formatLongMonth(month);
    next.disabled = month.slice(0, 7) >= status.today.slice(0, 7);
    const buttons = [];
    for (let day = month; day.slice(0, 7) === month.slice(0, 7); day = addDays(day, 1)) {
      buttons.push(
        el(
          "button",
          {
            type: "button",
            disabled: day > status.today,
            "aria-pressed": String(day === value),
            "aria-label": shown(day),
            "aria-current": day === status.today && "date",
            onclick: () => {
              set(day);
              menu.close();
              onchange(day);
            },
          },
          Number(day.slice(8)),
        ),
      );
    }
    buttons[0].style.gridColumnStart = ((new Date(month).getUTCDay() + 6) % 7) + 1;
    days.replaceChildren(
      ...WEEKDAYS.map(({ short }) =>
        el("span", { class: "muted", "aria-hidden": "true" }, short.slice(0, 2)),
      ),
      ...buttons,
    );
  }

  const shown = (day) => day.split("-").reverse().join("-");
  function set(day) {
    value = day;
    const text = day ? shown(day) : t("Any day");
    menu.describe(label, text, el("span", { class: "date" }, text));
  }
  set("");
  return {
    node: menu.node,
    get value() {
      return value;
    },
    set value(day) {
      set(day);
    },
  };
}
