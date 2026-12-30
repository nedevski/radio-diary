// The graph of all plays on the admin page, with its own filters.

import { params } from "./api.js";
import { formatPeriod } from "./format.js";
import { t } from "./i18n.js";
import { periodFilters } from "./period.js";
import { playsGraph } from "./plays-graph.js";

/** "onchange" is called when "address", which is what the address should remember, has changed. */
export function plays(onchange) {
  let bucket = params.get("bucket") ?? "";
  // Without days in the address, it opens with the latest month.
  let address = params.has("from") ? Object.fromEntries(params) : {};

  const remember = () => {
    address = { ...filters.values(), bucket };
    onchange();
  };
  const filters = periodFilters(() => {
    bucket = "";
    remember();
    graph.load();
  });
  const graph = playsGraph({
    title: (data) => t("Plays, {period}", { period: formatPeriod(data.from, data.to) }),
    values: filters.values,
    filters: filters.node,
    onsize: (size) => {
      bucket = size;
      remember();
    },
  });
  return { node: graph.node, load: () => graph.load(bucket), address: () => address };
}
