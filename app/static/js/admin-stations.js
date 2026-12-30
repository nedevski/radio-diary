// Adding, editing, ordering, pausing and deleting stations, and how their syncs are doing.

import { api } from "./api.js";
import { actionButton, el, form, note, panel, section, show, table } from "./dom.js";
import {
  formatDuration,
  formatMoment,
  formatNumber,
  formatTime,
  plural,
  songText,
} from "./format.js";
import { fromServer, t } from "./i18n.js";
import { stationName } from "./status.js";

const nameCell = (station) => [
  el("strong", {}, stationName(station)),
  !station.active && el("span", { class: "muted" }, ` · ${t("paused")}`),
];

export function stations() {
  const list = el("div");
  const editor = el("div");
  let entries = [];

  async function reload() {
    ({ stations: entries } = await api("status"));
    list.replaceChildren(
      entries.length
        ? panel(
            table([t("Station"), t("Mount"), t("Actions")], entries.map(row), { stacked: true })
              .node,
          )
        : note(t("There are no stations yet.")),
    );
  }

  /** Save a change and show the result. The button shows errors. */
  async function change(path, method, body) {
    await api(`admin/stations${path}`, { method, body });
    await reload();
  }

  function move(index, step) {
    const ids = entries.map(({ id }) => id);
    [ids[index], ids[index + step]] = [ids[index + step], ids[index]];
    return change("/order", "PUT", { ids });
  }

  async function remove({ id, name }) {
    const question = t(
      "Delete {name}? Its history is kept and comes back if you add the same mount again.",
      { name },
    );
    if (!confirm(question)) return;
    await change(`/${id}`, "DELETE");
    showForm();
  }

  function row(station, index) {
    const { id, name, mount, active } = station;
    const arrow = (label, text, step) =>
      entries[index + step]
        ? actionButton(text, () => move(index, step), { "aria-label": label })
        : el("button", { type: "button", disabled: true, "aria-hidden": "true" }, text);
    return [
      nameCell(station),
      el("code", {}, mount),
      el(
        "div",
        { class: "actions" },
        arrow(t("Move {name} up", { name }), "↑", -1),
        arrow(t("Move {name} down", { name }), "↓", 1),
        el("button", { type: "button", onclick: () => showForm(station) }, t("Edit")),
        actionButton(active ? t("Pause") : t("Resume"), () =>
          change(`/${id}`, "PUT", { name, mount, active: !active }),
        ),
        actionButton(t("Delete"), () => remove(station)),
      ),
    ];
  }

  /** The form for a new station, or for changing an existing one. */
  function showForm(station) {
    const name = el("input", { value: station?.name, required: true, maxlength: 60 });
    const mount = el("input", {
      value: station?.mount,
      required: true,
      pattern: String.raw`[A-Za-z0-9_\-]{1,100}`,
      placeholder: "RADIO_1AAC_L",
      spellcheck: "false",
    });
    const result = el("div", { "aria-live": "polite" });

    async function test() {
      result.replaceChildren();
      if (!mount.reportValidity()) return;
      const { songs } = await api("admin/stations/test", { body: { mount: mount.value } });
      result.replaceChildren(
        note(t("It works. The latest songs:")),
        el(
          "ul",
          { class: "names" },
          songs.map((song) => el("li", {}, `${formatTime(song.started_at)} ${songText(song)}`)),
        ),
      );
    }

    async function save() {
      if (!fields.reportValidity()) return;
      const values = { name: name.value, mount: mount.value };
      if (station) {
        const { active } = entries.find(({ id }) => id === station.id) ?? station;
        await change(`/${station.id}`, "PUT", { ...values, active });
      } else await change("", "POST", values);
      showForm();
    }

    const fields = form(
      { class: "filters" },
      el("label", {}, `${t("Name")} `, name),
      el("label", {}, `${t("Mount")} `, mount),
      actionButton(t("Test"), test),
      actionButton(station ? t("Save") : t("Add"), save, { class: "primary", type: "submit" }),
      station && el("button", { type: "button", onclick: () => showForm() }, t("Cancel")),
    );
    editor.replaceChildren(
      el("h3", {}, station ? t("Edit {name}", { name: station.name }) : t("Add a station")),
      fields,
      result,
    );
    if (station) name.focus();
  }

  showForm();
  show(list, reload);
  return section(t("Stations"), list, editor);
}

const minutes = ({ from, to }) => (to - from) / 60_000;

function gapSummary(gaps) {
  if (!gaps.length) return t("None");
  const total = gaps.reduce((sum, gap) => sum + minutes(gap), 0);
  return el(
    "details",
    {},
    el("summary", {}, `${plural(gaps.length, "gap")}, ${formatDuration(total)}`),
    gaps.map((gap) =>
      el("div", { class: "muted" }, `${formatMoment(gap.from)}, ${formatDuration(minutes(gap))}`),
    ),
  );
}

function healthRow(station) {
  const { last_ok, error, failures, gaps, songs, matched } = station;
  const share = songs ? ` (${Math.floor((matched / songs) * 100)}%)` : "";
  return [
    nameCell(station),
    [
      last_ok ? formatMoment(last_ok) : t("Never"),
      error &&
        el("div", { class: "error" }, t("Last try failed: {error}", { error: fromServer(error) })),
    ],
    failures ? formatNumber(failures) : t("None"),
    gapSummary(gaps),
    t("{part} of {all}", { part: formatNumber(matched), all: formatNumber(songs) }) + share,
  ];
}

export function health() {
  const content = el("div");
  show(content, async () => {
    const { days, stations: entries } = await api("admin/health");
    const names = [
      t("Station"),
      t("Last sync"),
      t("Failed syncs, {days} days", { days }),
      t("Missed time, {days} days", { days }),
      t("Identified songs"),
    ];
    content.append(panel(table(names, entries.map(healthRow), { stacked: true }).node));
  });
  return section(t("Sync health"), content);
}
