// Adding, editing, ordering, pausing and deleting stations, and how their syncs are doing.

import {
  actionButton,
  api,
  el,
  formatMoment,
  formatNumber,
  formatTime,
  plural,
  show,
  stationName,
} from "./common.js";

const save = (path, method, body) => api(`admin/stations${path}`, { method, body });

export function stations() {
  const list = el("div");
  const form = el("div");
  let entries = [];

  async function reload() {
    ({ stations: entries } = await api("status"));
    list.replaceChildren(table());
  }

  /** Save a change and show the result. The button shows errors. */
  const change = async (path, method, body) => {
    await save(path, method, body);
    await reload();
  };

  function move(index, step) {
    const ids = entries.map(({ id }) => id);
    [ids[index], ids[index + step]] = [ids[index + step], ids[index]];
    return change("/order", "PUT", { ids });
  }

  function row(station, index) {
    const { id, name, mount, active, spotify_lookups } = station;
    const arrow = (label, text, step) =>
      entries[index + step]
        ? actionButton(text, () => move(index, step), { "aria-label": `Move ${name} ${label}` })
        : el("button", { type: "button", disabled: true, "aria-hidden": "true" }, text);
    return el(
      "tr",
      {},
      el(
        "td",
        {},
        el("strong", {}, stationName(station)),
        !active && el("span", { class: "muted" }, " · paused"),
        !spotify_lookups && el("span", { class: "muted" }, " · no Spotify lookups"),
      ),
      el("td", {}, el("code", {}, mount)),
      el(
        "td",
        {},
        el(
          "div",
          { class: "actions" },
          arrow("up", "↑", -1),
          arrow("down", "↓", 1),
          el("button", { type: "button", onclick: () => showForm(station) }, "Edit"),
          actionButton(active ? "Pause" : "Resume", () =>
            change(`/${id}`, "PUT", { name, mount, spotify_lookups, active: !active }),
          ),
          actionButton("Delete", async () => {
            const question = `Delete ${name}? Its history is kept and comes back if you add the same mount again.`;
            if (!confirm(question)) return;
            await change(`/${id}`, "DELETE");
            showForm();
          }),
        ),
      ),
    );
  }

  function table() {
    if (!entries.length) return el("p", { class: "muted" }, "There are no stations yet.");
    return el(
      "table",
      { class: "stack" },
      el(
        "thead",
        {},
        el(
          "tr",
          {},
          ["Station", "Mount", "Actions"].map((name) => el("th", { scope: "col" }, name)),
        ),
      ),
      el("tbody", {}, entries.map(row)),
    );
  }

  /** The form for a new station, or for changing an existing one. */
  function showForm(station) {
    const name = el("input", { value: station?.name, required: true, maxlength: 60 });
    const mount = el("input", {
      value: station?.mount,
      required: true,
      pattern: "[A-Za-z0-9_\\-]{1,100}",
      placeholder: "RADIO_1AAC_L",
      spellcheck: "false",
    });
    const lookups = el("input", {
      type: "checkbox",
      role: "switch",
      checked: station?.spotify_lookups ?? true,
    });
    const result = el("div", { "aria-live": "polite" });
    const fields = el("form", { class: "filters", onsubmit: (event) => event.preventDefault() });
    fields.append(
      el("label", {}, "Name ", name),
      el("label", {}, "Mount ", mount),
      el(
        "label",
        {
          class: "switch",
          title: "Turn this off for stations with songs that Spotify rarely has",
        },
        "Look up songs on Spotify",
        lookups,
      ),
      actionButton("Test", async () => {
        result.replaceChildren();
        if (!mount.reportValidity()) return;
        const { songs } = await api("admin/stations/test", { body: { mount: mount.value } });
        result.replaceChildren(
          el("p", { class: "muted" }, "It works. The latest songs:"),
          el(
            "ul",
            { class: "names" },
            songs.map(({ started_at, artist, title }) =>
              el("li", {}, `${formatTime(started_at)} ${artist} - ${title}`),
            ),
          ),
        );
      }),
      actionButton(
        station ? "Save" : "Add",
        async () => {
          if (!fields.reportValidity()) return;
          const values = {
            name: name.value,
            mount: mount.value,
            spotify_lookups: lookups.checked,
          };
          if (station) {
            const { active } = entries.find(({ id }) => id === station.id) ?? station;
            await change(`/${station.id}`, "PUT", { ...values, active });
          } else await change("", "POST", values);
          showForm();
        },
        { class: "primary", type: "submit" },
      ),
      station ? el("button", { type: "button", onclick: () => showForm() }, "Cancel") : "",
    );
    form.replaceChildren(
      el("h3", {}, station ? `Edit ${station.name}` : "Add a station"),
      fields,
      result,
    );
    if (station) name.focus();
  }

  showForm();
  show(list, reload);
  return el("section", {}, el("h2", {}, "Stations"), list, form);
}

const minutes = ({ from, to }) => Math.round((to - from) / 60_000);

function duration(total) {
  const hours = Math.floor(total / 60);
  return hours ? `${formatNumber(hours)} h ${total % 60} min` : `${total} min`;
}

function gapSummary(gaps) {
  if (!gaps.length) return "None";
  const total = gaps.reduce((sum, gap) => sum + minutes(gap), 0);
  return el(
    "details",
    {},
    el("summary", {}, `${plural(gaps.length, "gap")}, ${duration(total)}`),
    gaps.map((gap) =>
      el("div", { class: "muted" }, `${formatMoment(gap.from)}, ${duration(minutes(gap))}`),
    ),
  );
}

function healthRow(station) {
  const { active, last_ok, error, failures, gaps, songs, matched } = station;
  const share = songs ? ` (${Math.floor((matched / songs) * 100)}%)` : "";
  return el(
    "tr",
    {},
    el(
      "td",
      {},
      el("strong", {}, stationName(station)),
      !active && el("span", { class: "muted" }, " · paused"),
    ),
    el(
      "td",
      { "data-label": "Last sync" },
      last_ok ? formatMoment(last_ok) : "Never",
      error && el("div", { class: "error" }, `Last try failed: ${error}`),
    ),
    el("td", { "data-label": "Failed syncs" }, failures ? formatNumber(failures) : "None"),
    el("td", { "data-label": "Missed time" }, gapSummary(gaps)),
    el(
      "td",
      { "data-label": "Identified songs" },
      `${formatNumber(matched)} of ${formatNumber(songs)}${share}`,
    ),
  );
}

export function health() {
  const content = el("div");
  show(content, async () => {
    const data = await api("admin/health");
    const names = [
      "Station",
      "Last sync",
      `Failed syncs, ${data.days} days`,
      `Missed time, ${data.days} days`,
      "Identified songs",
    ];
    content.append(
      el(
        "div",
        { class: "scroll" },
        el(
          "table",
          { class: "stack health" },
          el(
            "thead",
            {},
            el(
              "tr",
              {},
              names.map((name) => el("th", { scope: "col" }, name)),
            ),
          ),
          el("tbody", {}, data.stations.map(healthRow)),
        ),
      ),
    );
  });
  return el("section", {}, el("h2", {}, "Sync health"), content);
}
