// The graph of plays per day, week or month, for one song or all of them.

import { api, query } from "./api.js";
import { playsChart } from "./chart.js";
import { choices, el, panel, section, show, titleRow } from "./dom.js";
import { t } from "./i18n.js";

const SIZES = [
  ["day", t("Daily")],
  ["week", t("Weekly")],
  ["month", t("Monthly")],
];

/**
 * "title" makes the title from the data, and "values" has what to ask the API for. Without a
 * size, "load" uses the usual one for the period.
 */
export function playsGraph({ title, values, filters, onsize, details = true }) {
  const heading = el("h2", {}, t("Plays"));
  const content = el("div");
  const sizes = choices(t("Bars"), SIZES, (size) => {
    onsize?.(size);
    load(size);
  });
  let chart;
  let request = 0;
  const load = (bucket) => {
    const current = ++request;
    return show(content, async () => {
      const data = await api(`stats${query({ ...values(), bucket })}`).catch((error) => {
        if (current === request) throw error;
      });
      if (current !== request) return; // other bars were asked for in the meantime
      heading.textContent = title(data);
      sizes.value = data.bucket;
      sizes.allowed = data.allowed_buckets;
      chart?.destroy();
      chart = playsChart(data, { details });
      content.replaceChildren(chart.container);
    });
  };
  return { node: section(titleRow(heading, sizes.node), filters, panel(content)), load };
}
