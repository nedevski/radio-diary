// The filters for station and days, on Stats and above the graph of all plays.

import { addDays, el, params, refreshStatus, status, todayNow } from "./common.js";
import { dateField, stationChoice } from "./fields.js";

/** The first day with plays, of one station or all of them. */
function firstDay(station) {
  const days = status.stations
    .filter(({ id, first_day }) => first_day && (!station || String(id) === station))
    .map(({ first_day }) => first_day);
  return days.sort()[0] ?? status.today;
}

const RANGES = [
  // Value, name, name on phones, first day
  ["week", "Week", "1W", () => addDays(status.today, -6)],
  ["month", "Month", "1M", () => addDays(status.today, -29)],
  ["3months", "3 months", "3M", () => addDays(status.today, -90)],
  ["6months", "6 months", "6M", () => addDays(status.today, -181)],
  ["year", "Year", "1Y", () => addDays(status.today, -364)],
  ["ytd", "Year to date", "YTD", () => `${status.today.slice(0, 4)}-01-01`],
  ["lifetime", "Lifetime", "All", firstDay],
];

/**
 * The shortcuts only fill in the two days, and "values" always has both. They start with what is
 * in the address, or else the last month.
 */
export function periodFilters(onchange) {
  const get = (name) => params.get(name) ?? "";
  let station = get("station");
  let range = "";

  const from = dateField("From", () => changeDays());
  const to = dateField("To", () => changeDays());
  const buttons = RANGES.map(([value, name, short]) =>
    el(
      "button",
      { type: "button", "aria-label": name, onclick: () => choose(value) },
      el("span", { class: "long" }, name),
      el("span", { class: "short" }, short),
    ),
  );

  function mark(selected) {
    range = selected;
    RANGES.forEach(([value], index) => {
      buttons[index].setAttribute("aria-pressed", value === range);
    });
  }

  function fill(value) {
    const [, , , start] = RANGES.find(([name]) => name === value);
    from.value = start(station);
    to.value = status.today;
    mark(value);
  }

  /** The shortcut for the days that are filled in, if there is one. */
  function markDays() {
    const found = RANGES.find(([, , , start]) => start(station) === from.value);
    mark(found && to.value === status.today ? found[0] : "");
  }

  function changeDays() {
    markDays();
    onchange();
  }

  async function choose(value) {
    // A new day may have started since the page was opened.
    if (todayNow() > status.today) await refreshStatus().catch(console.error);
    fill(value);
    onchange();
  }

  const stations = stationChoice(station, (value) => {
    station = value;
    if (range === "lifetime")
      fill(range); // each station has its own first day
    else markDays();
    onchange();
  });

  if (get("from") || get("to")) {
    from.value = get("from") || firstDay(station);
    to.value = get("to") || status.today;
    markDays();
  } else {
    // Old addresses have the name of the shortcut.
    fill(RANGES.some(([value]) => value === get("range")) ? get("range") : "month");
  }

  return {
    node: el(
      "div",
      { class: "filters" },
      stations,
      el("div", { class: "choices", role: "group", "aria-label": "Period" }, buttons),
      el(
        "div",
        { class: "dates" },
        el("div", {}, "From ", from.node),
        el("div", {}, "to ", to.node),
      ),
    ),
    values: () => ({ station, from: from.value, to: to.value }),
  };
}
