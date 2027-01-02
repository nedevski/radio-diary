// Texts for dates, times and numbers. Moments are in milliseconds, and days are "2026-12-29".

import { lang, t, word } from "./i18n.js";
import { status } from "./status.js";

const timeZone = status.timezone;
const [locale, numbers] = lang === "bg" ? ["bg-BG", "bg-BG"] : ["en-GB", "en-US"];
const time = { hour: "2-digit", minute: "2-digit", hourCycle: "h23" };
const date = { day: "numeric", month: "short", year: "numeric" };

const moments = (options) => {
  const format = new Intl.DateTimeFormat(locale, { ...options, timeZone });
  return (moment) => format.format(moment);
};
const days = (options) => {
  const format = new Intl.DateTimeFormat(locale, { ...options, timeZone: "UTC" });
  return (day) => format.format(new Date(day));
};

/** For names of days and months at the start of a text, which Bulgarian writes in lowercase. */
const capital = (format) => (value) => {
  const text = format(value);
  return text[0].toUpperCase() + text.slice(1);
};

export const formatTime = moments(time);
/** With seconds, for logs */
export const formatSeconds = moments({ ...time, second: "2-digit" });
export const formatDate = moments(date);
export const formatShortDate = moments({ day: "numeric", month: "short" });
export const formatLongDate = capital(moments({ ...date, weekday: "long", month: "long" }));
export const formatMoment = (moment) => `${formatDate(moment)}, ${formatTime(moment)}`;
/** For the end of a wait. Rounded up, so that it is over at that minute. */
export const formatEnd = (moment) => formatMoment(Math.ceil(moment / 60_000) * 60_000);
export const formatLogTime = (moment) => `${formatDate(moment)}, ${formatSeconds(moment)}`;

export const formatDay = days(date);
export const formatShortDay = days({ day: "numeric", month: "short" });
export const formatWeekday = capital(days({ weekday: "long" }));
export const formatMonth = days({ month: "short", year: "numeric" });
export const formatLongMonth = capital(days({ month: "long", year: "numeric" }));
export const formatMonthName = capital(days({ month: "long" }));

const shortWeekday = capital(days({ weekday: "short" }));
/** The long and short names of the days of the week, from Monday. */
export const WEEKDAYS = Array.from({ length: 7 }, (_, index) => {
  const day = `2024-01-0${index + 1}`; // the first one was a Monday
  return { long: formatWeekday(day), short: shortWeekday(day) };
});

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
  const values = { hours: formatNumber(hours), minutes: rest };
  if (!hours) return t("{minutes} min", values);
  return rest ? t("{hours} h {minutes} min", values) : t("{hours} h", values);
}

export const formatNumber = (number, options) => number.toLocaleString(numbers, options);
export const plural = (count, one, many = `${one}s`) =>
  `${formatNumber(count)} ${word(count, one, many)}`;
/** The size of a change, without its direction. */
export const percent = (change, base) => {
  const share = Math.abs(change / base) * 100;
  return share > 0 && share < 1 ? "<1%" : `${formatNumber(Math.round(share))}%`;
};

export const songText = ({ artist, title }) => `${artist} - ${title}`;
