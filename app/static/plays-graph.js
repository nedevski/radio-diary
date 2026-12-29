// The graph of plays per day, week or month, for one song or all of them.

import { playsChart } from "./chart.js";
import { api, el, query, show } from "./common.js";

const SIZES = [
  ["day", "Daily"],
  ["week", "Weekly"],
  ["month", "Monthly"],
];

/**
 * "title" makes the title from the data, and "values" has what to ask the API for. Without a
 * size, "load" uses the usual one for the period.
 */
export function playsGraph({ title, values, filters, onsize, details = true }) {
  const heading = el("h2", {}, "Plays");
  const content = el("div");
  const sizes = el(
    "div",
    { class: "choices", role: "group", "aria-label": "Bars" },
    SIZES.map(([value, name]) =>
      el(
        "button",
        {
          type: "button",
          "data-value": value,
          onclick: () => {
            onsize?.(value);
            load(value);
          },
        },
        name,
      ),
    ),
  );
  let chart;
  let request = 0;
  const load = (bucket) => {
    const current = ++request;
    return show(content, async () => {
      const data = await api(`stats${query({ ...values(), bucket })}`);
      if (current !== request) return;
      heading.textContent = title(data);
      for (const button of sizes.children) {
        button.setAttribute("aria-pressed", button.dataset.value === data.bucket);
        button.disabled = !data.allowed_buckets.includes(button.dataset.value);
      }
      chart?.destroy();
      chart = playsChart(data, { details });
      content.replaceChildren(chart.container);
    });
  };
  const node = el(
    "section",
    {},
    el("div", { class: "section-title" }, heading, sizes),
    filters,
    content,
  );
  return { node, load };
}
