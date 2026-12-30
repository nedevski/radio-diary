// The filters for station and days, on Stats and above the graph of all plays.

import { params } from "./api.js";
import { choices, el, iconButton } from "./dom.js";
import { dateField, stationChoice } from "./fields.js";
import { addDays, countDays, todayNow } from "./format.js";
import { t } from "./i18n.js";
import { refreshStatus, status } from "./status.js";

/** The first day with plays, of one station or all of them. */
function firstDay(station) {
  const days = status.stations
    .filter(({ id, first_day }) => first_day && (!station || String(id) === station))
    .map(({ first_day }) => first_day);
  return days.sort()[0] ?? status.today;
}

const RANGES = [
  // Value, name, name on phones, first day
  ["today", t("Today"), "1D", () => status.today],
  ["week", t("Week"), "1W", () => addDays(status.today, -6)],
  ["month", t("Month"), "1M", () => addDays(status.today, -29)],
  ["3months", t("3 months"), "3M", () => addDays(status.today, -90)],
  ["6months", t("6 months"), "6M", () => addDays(status.today, -181)],
  ["year", t("Year"), "1Y", () => addDays(status.today, -364)],
  ["ytd", t("Year to date"), "YTD", () => `${status.today.slice(0, 4)}-01-01`],
  ["lifetime", t("Lifetime"), "All", firstDay],
];

const earlier = (...days) => days.sort()[0];

/** The first day of a month, some months after the month of a day. */
const monthStart = (day, count) => {
  const [year, month] = day.split("-").map(Number);
  return new Date(Date.UTC(year, month - 1 + count, 1)).toISOString().slice(0, 10);
};

/**
 * The period before (-1) or after (1) this one, up to today. Whole months, and months until today,
 * move by months. Other periods move by their number of days. "range" is the chosen shortcut.
 */
function neighbour({ from, to, range }, direction) {
  const { today } = status;
  const isWhole = addDays(to, 1) === monthStart(to, 1);
  const isUntilToday = to === today && (!range || range === "ytd");
  if (from.endsWith("-01") && (isWhole || isUntilToday)) {
    const index = (day) => day.slice(0, 4) * 12 + Number(day.slice(5, 7));
    const months = range === "ytd" ? 12 : index(to) - index(from) + 1;
    const start = monthStart(from, direction * months);
    const end = addDays(monthStart(start, months), -1);
    return { from: start, to: earlier(end, today) };
  }
  const days = countDays(from, to);
  const moved = addDays(to, direction * days);
  const end = earlier(moved, today);
  return { from: addDays(end, 1 - days), to: end };
}

/**
 * The shortcuts only fill in the two days, and "values" always has both. They start with what is
 * in the address, or else the last month.
 */
export function periodFilters(onchange) {
  const get = (name) => params.get(name) ?? "";
  let station = get("station");
  let range = "";

  const from = dateField(t("From"), () => changeDays());
  const to = dateField(t("To"), () => changeDays());
  const previous = iconButton("chevron-left", t("Previous period"), () => move(-1));
  const next = iconButton("chevron-right", t("Next period"), () => move(1));
  const shortcuts = choices(
    t("Period"),
    RANGES.map(([value, name, short]) => [
      value,
      el("span", { class: "long" }, name),
      el("span", { class: "short", title: name }, short),
    ]),
    choose,
  );

  function mark(selected) {
    range = selected;
    shortcuts.value = range;
    previous.disabled = range === "lifetime" || from.value <= "2001";
    next.disabled = to.value >= status.today;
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

  function move(direction) {
    const moved = neighbour({ from: from.value, to: to.value, range }, direction);
    from.value = moved.from;
    to.value = moved.to;
    changeDays();
  }

  async function choose(value) {
    // A new day may have started since the page was opened.
    if (todayNow() > status.today) await refreshStatus().catch(console.error);
    fill(value);
    onchange();
  }

  function changeStation(value) {
    station = value;
    if (range === "lifetime")
      fill(range); // each station has its own first day
    else markDays();
    onchange();
  }
  const stations = stationChoice(station, changeStation);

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
      stations.node,
      shortcuts.node,
      el(
        "div",
        { class: "dates" },
        previous,
        el("div", {}, `${t("From")} `, from.node),
        el("div", {}, `${t("to")} `, to.node),
        next,
      ),
    ),
    /** Show another station, as if it was chosen in the list. */
    showStation(value) {
      stations.value = value;
      changeStation(value);
    },
    values: () => ({ station, from: from.value, to: to.value }),
  };
}
