// Texts for dates, times and numbers. Moments are in milliseconds, and days are "2026-12-29".

import { status } from "./status.js";

const timeZone = status.timezone;
const time = { hour: "2-digit", minute: "2-digit", hourCycle: "h23" };
const date = { day: "numeric", month: "short", year: "numeric" };

const moments = (options) => {
  const format = new Intl.DateTimeFormat("en-GB", { ...options, timeZone });
  return (moment) => format.format(moment);
};
const days = (options) => {
  const format = new Intl.DateTimeFormat("en-GB", { ...options, timeZone: "UTC" });
  return (day) => format.format(new Date(day));
};

export const formatTime = moments(time);
/** With seconds, for logs */
export const formatSeconds = moments({ ...time, second: "2-digit" });
export const formatDate = moments(date);
export const formatShortDate = moments({ day: "numeric", month: "short" });
export const formatLongDate = moments({ ...date, weekday: "long", month: "long" });
export const formatMoment = (moment) => `${formatDate(moment)}, ${formatTime(moment)}`;
export const formatLogTime = (moment) => `${formatDate(moment)}, ${formatSeconds(moment)}`;

export const formatDay = days(date);
export const formatShortDay = days({ day: "numeric", month: "short" });
export const formatWeekday = days({ weekday: "long" });
export const formatMonth = days({ month: "short", year: "numeric" });
export const formatLongMonth = days({ month: "long", year: "numeric" });
export const formatMonthName = days({ month: "long" });
export const formatPeriod = (from, to) =>
  from === to ? formatDay(from) : `${formatDay(from)} – ${formatDay(to)}`;

export function addDays(day, count) {
  const moved = new Date(day);
  moved.setUTCDate(moved.getUTCDate() + count);
  return moved.toISOString().slice(0, 10);
}

/** The number of days in a period, with the first and the last one. */
export const countDays = (from, to) => Math.round((new Date(to) - new Date(from)) / 86_400_000) + 1;

/** Today in the app's timezone, by the clock of this computer. */
export const todayNow = () => new Intl.DateTimeFormat("en-CA", { timeZone }).format();

/** "2 h 5 min", from a number of minutes */
export function formatDuration(minutes) {
  const total = Math.round(minutes);
  const hours = Math.floor(total / 60);
  const rest = total % 60;
  if (!hours) return `${rest} min`;
  return rest ? `${formatNumber(hours)} h ${rest} min` : `${formatNumber(hours)} h`;
}

export const formatNumber = (number) => number.toLocaleString("en-US");
export const plural = (count, one, many = `${one}s`) =>
  `${formatNumber(count)} ${count === 1 ? one : many}`;
/** The size of a change, without its direction. */
export const percent = (change, base) => {
  const share = Math.abs(change / base) * 100;
  return share > 0 && share < 1 ? "<1%" : `${formatNumber(Math.round(share))}%`;
};

export const songText = ({ artist, title }) => `${artist} - ${title}`;
