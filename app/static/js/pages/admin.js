// For the owner: how the matching is going, the stations, and why something does not work.

import { aliases } from "../admin-aliases.js";
import { plays } from "../admin-graphs.js";
import { SECTIONS } from "../admin-report.js";
import { health, stations } from "../admin-stations.js";
import { api, params, setParams } from "../api.js";
import { actionButton, el, main, pageHeader } from "../dom.js";
import { formatSeconds } from "../format.js";
import { t } from "../i18n.js";

const REFRESH = 10_000;
const graph = plays(() => remember());

/**
 * The tabs. "sections" update themselves, and are after what "open" returns when the tab is first
 * opened. That part does not update itself, so nothing changes while the owner is editing.
 */
const TABS = {
  stats: { name: t("Stats"), sections: ["songs", "spotify"] },
  graphs: {
    name: t("Graphs"),
    sections: ["requests"],
    open: () => {
      graph.load();
      return [graph.node];
    },
  },
  stations: { name: t("Stations"), open: () => [stations(), health(), aliases()] },
  system: { name: t("System"), sections: ["system", "blocks", "syncs", "log"] },
};
for (const [name, tab] of Object.entries(TABS)) {
  tab.pane = el("div", { class: "stack" });
  tab.link = el(
    "a",
    { href: `admin?tab=${name}`, onclick: (event) => followLink(event, name) },
    tab.name,
  );
}
const tabs = Object.values(TABS);

const updated = el("span", { class: "muted" }, t("Loading…"));
const updates = el(
  "div",
  { class: "updated" },
  updated,
  actionButton(t("Refresh"), () => Promise.all([refresh(), current === "graphs" && graph.load()])),
);

let current = Object.hasOwn(TABS, params.get("tab") ?? "") ? params.get("tab") : "stats";

function remember() {
  setParams({ ...(current === "graphs" && graph.address()), tab: current });
}

/** All tabs stay on the page, and only one is shown. */
function showTab() {
  const selected = TABS[current];
  for (const tab of tabs) {
    if (tab === selected) tab.link.setAttribute("aria-current", "page");
    else tab.link.removeAttribute("aria-current");
    tab.pane.hidden = tab !== selected;
  }
  updates.hidden = !selected.sections;
  if (selected.open) selected.pane.prepend(...selected.open());
  selected.open = undefined;
}

function followLink(event, tab) {
  if (event.ctrlKey || event.metaKey || event.shiftKey) return; // opens a new tab or window
  event.preventDefault();
  current = tab;
  remember();
  showTab();
}

const shown = new Map(); // the sections by name, once there is data
let updatedAt;
let loading;

function showReport(data) {
  for (const { pane, sections = [] } of tabs) {
    for (const name of sections) {
      if (shown.has(name)) {
        shown.get(name).update(data[name]);
        continue;
      }
      const section = SECTIONS[name](data[name]);
      shown.set(name, section);
      pane.append(section.node);
    }
  }
}

async function load() {
  try {
    const report = await api("admin/report");
    showReport({ ...report, blocks: report.spotify.blocks });
    updatedAt = Date.now();
    updated.className = "muted";
    updated.textContent = t("Updated {time}", { time: formatSeconds(updatedAt) });
  } catch (error) {
    // The old data stays, and the next update tries again.
    console.error(error);
    const since = updatedAt
      ? ` ${t("Not updated since {time}.", { time: formatSeconds(updatedAt) })}`
      : "";
    updated.className = "error";
    updated.textContent = error.message + since;
  }
}

/** One update at a time, also if the app is slow. */
function refresh() {
  loading ??= load().finally(() => {
    loading = undefined;
  });
  return loading;
}

main.append(
  pageHeader(t("Admin"), {
    end: updates,
    below: el(
      "nav",
      { class: "tabs", "aria-label": t("Admin") },
      tabs.map(({ link }) => link),
    ),
  }),
  ...tabs.map(({ pane }) => pane),
);
showTab();
refresh();
const refreshIfVisible = () => document.hidden || refresh();
setInterval(refreshIfVisible, REFRESH);
document.addEventListener("visibilitychange", refreshIfVisible);
