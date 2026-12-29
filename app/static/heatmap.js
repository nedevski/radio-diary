// When a song is played: a square for each hour of the week.

import { el, plural } from "./common.js";

const WEEKDAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"];

/** "plays" has a list of 24 numbers for each weekday, and at least one play. */
export function heatmap(plays) {
  const highest = Math.max(...plays.flat());
  const hour = (number) => `${String(number % 24).padStart(2, "0")}:00`;
  // Hours without plays are empty squares, so the colors start at 1 play.
  const step = (count) => (highest > 1 ? Math.round(((count - 1) / (highest - 1)) * 6) : 0);
  const levels = highest > 1 ? [0, 1, 2, 3, 4, 5, 6] : [0];
  const tooltip = el("div", { class: "tooltip", hidden: true });

  const cell = (count, weekday, start) => {
    const td = el("td", {
      class: count ? `level-${step(count)}` : "level-none",
      "aria-label": plural(count, "play"),
    });
    td.addEventListener("pointerenter", () => {
      tooltip.replaceChildren(
        el("strong", {}, `${WEEKDAYS[weekday]}, ${hour(start)}–${hour(start + 1)}`),
        el("span", {}, plural(count, "play")),
      );
      tooltip.hidden = false;
      const box = td.getBoundingClientRect();
      const left = box.left + box.width / 2 - tooltip.offsetWidth / 2;
      const right = document.documentElement.clientWidth - tooltip.offsetWidth - 8;
      tooltip.style.left = `${Math.max(8, Math.min(left, right))}px`;
      tooltip.style.top = `${box.top - tooltip.offsetHeight - 6}px`;
    });
    td.addEventListener("pointerleave", ({ pointerType }) => {
      // A finger always leaves right after a tap, so there it stays until the next touch.
      if (pointerType !== "touch") tooltip.hidden = true;
    });
    return td;
  };

  return el("section", {}, el("h2", {}, "Plays by weekday and hour"), [
    el(
      "div",
      { class: "scroll" },
      el(
        "table",
        { class: "heatmap" },
        el(
          "thead",
          {},
          el(
            "tr",
            {},
            el("td"),
            Array.from({ length: 24 }, (_, number) => el("th", { scope: "col" }, String(number))),
          ),
        ),
        el(
          "tbody",
          {},
          plays.map((hours, weekday) =>
            el(
              "tr",
              {},
              el("th", { scope: "row" }, WEEKDAYS[weekday].slice(0, 3)),
              hours.map((count, start) => cell(count, weekday, start)),
            ),
          ),
        ),
      ),
    ),
    el(
      "div",
      { class: "legend muted", "aria-hidden": "true" },
      plays.flat().includes(0) && ["0", el("span", { class: "level-none" })],
      highest > 1 && "1",
      levels.map((level) => el("span", { class: `level-${level}` })),
      plural(highest, "play"),
    ),
    tooltip,
  ]);
}

for (const event of ["pointerdown", "scroll"]) {
  addEventListener(
    event,
    ({ target }) => {
      const tooltip = document.querySelector(".tooltip");
      if (tooltip && !target.closest?.(".heatmap tbody td")) tooltip.hidden = true;
    },
    { capture: true, passive: true },
  );
}
