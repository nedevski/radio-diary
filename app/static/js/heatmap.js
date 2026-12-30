// When a song is played: a square for each hour of the week.

import { el, insideWindow, panel, section } from "./dom.js";
import { plural } from "./format.js";

const WEEKDAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"];

/** "plays" has a list of 24 numbers for each weekday, and at least one play. */
export function heatmap(plays) {
  const highest = Math.max(...plays.flat());
  const hour = (number) => `${String(number % 24).padStart(2, "0")}:00`;
  // Hours without plays are empty squares, so the colors start at 1 play.
  const level = (count) => (highest > 1 ? (count - 1) / (highest - 1) : 1);
  const square = (tag, share, props) =>
    el(tag, {
      class: share === null ? "square" : "square filled",
      style: share !== null && `--level: ${share.toFixed(2)}`,
      ...props,
    });
  const tooltip = el("div", { class: "tooltip", hidden: true });

  const cell = (count, weekday, start) => {
    const td = square("td", count ? level(count) : null, { "aria-label": plural(count, "play") });
    td.addEventListener("pointerenter", () => {
      tooltip.replaceChildren(
        el("strong", {}, `${WEEKDAYS[weekday]}, ${hour(start)}–${hour(start + 1)}`),
        el("span", {}, plural(count, "play")),
      );
      tooltip.hidden = false;
      const box = td.getBoundingClientRect();
      const { offsetWidth: width } = tooltip;
      tooltip.style.left = `${insideWindow(box.left + (box.width - width) / 2, width)}px`;
      tooltip.style.top = `${box.top - tooltip.offsetHeight - 6}px`;
    });
    td.addEventListener("pointerleave", ({ pointerType }) => {
      // A finger always leaves right after a tap, so there it stays until the next touch.
      if (pointerType !== "touch") tooltip.hidden = true;
    });
    return td;
  };

  return section(
    "Plays by weekday and hour",
    panel(
      el(
        "div",
        { class: "scroll", tabindex: 0 },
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
        plays.flat().includes(0) && ["0", square("span", null)],
        highest > 1 && "1",
        (highest > 1 ? [0, 0.25, 0.5, 0.75, 1] : [1]).map((share) => square("span", share)),
        plural(highest, "play"),
      ),
    ),
    tooltip,
  );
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
