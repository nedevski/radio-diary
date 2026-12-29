// Adding, editing, ordering, pausing and deleting stations.

import { actionButton, api, el, formatTime, show } from "./common.js";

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
    const { id, name, mount, active } = station;
    const arrow = (label, text, step) =>
      entries[index + step]
        ? actionButton(text, () => move(index, step), { "aria-label": `Move ${name} ${label}` })
        : el("button", { type: "button", disabled: true, "aria-hidden": "true" }, text);
    return el(
      "tr",
      {},
      el("td", {}, el("strong", {}, name), !active && el("span", { class: "muted" }, " · paused")),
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
            change(`/${id}`, "PUT", { name, mount, active: !active }),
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
    const result = el("div", { "aria-live": "polite" });
    const fields = el("form", { class: "filters", onsubmit: (event) => event.preventDefault() });
    fields.append(
      el("label", {}, "Name ", name),
      el("label", {}, "Mount ", mount),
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
          const values = { name: name.value, mount: mount.value };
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
  return el("section", { class: "card" }, el("h2", {}, "Stations"), list, form);
}
