// Building elements, and the components that all pages share. Nothing here knows about the app.

import { t } from "./i18n.js";

export const main = document.querySelector("main");

const isSet = (value) => value !== undefined && value !== null && value !== false;

/** Create an element. Text is always added as text, never as HTML. */
export function el(tag, props = {}, ...children) {
  const node = document.createElement(tag);
  for (const [name, value] of Object.entries(props)) {
    if (!isSet(value)) continue;
    if (name.startsWith("on")) node.addEventListener(name.slice(2), value);
    else node.setAttribute(name, value === true ? "" : value);
  }
  node.append(...children.flat(2).filter(isSet));
  return node;
}

/** The icon with this name in static/icons, in the color of the text around it. */
export const icon = (name) =>
  el("span", {
    class: `icon icon-${name}`,
    style: `mask-image: url("static/icons/${name}.svg")`,
    "aria-hidden": "true",
  });

/** A short text that is less important, such as why a list is empty. */
export const note = (...text) => el("p", { class: "muted" }, ...text);

const errorNote = (error) => el("p", { class: "error", role: "alert" }, error.message);

/** Run a page's code and show its error on the page. */
export async function show(container, load) {
  container.setAttribute("aria-busy", "true");
  try {
    await load();
  } catch (error) {
    console.error(error);
    container.replaceChildren(errorNote(error));
  } finally {
    container.removeAttribute("aria-busy");
  }
}

// --- Parts of a page

/** The title of a page with what is at its right, and the filters or tabs that belong to it. */
export const pageHeader = (title, { end, below = [] } = {}) =>
  el("div", { class: "page-header" }, titleRow(el("h1", {}, title), end), below);

/** A title at the left, and something small at the right. */
export const titleRow = (title, ...end) => el("div", { class: "title-row" }, title, ...end);

/** A part of a page. The title is a text, or a row with a title. */
export const section = (title, ...children) =>
  el("section", {}, typeof title === "string" ? el("h2", {}, title) : title, ...children);

/** A frame around a graph or table. */
export const panel = (...children) => el("div", { class: "panel" }, ...children);

/** A number or a short text in a box, with an explanation. */
export const tile = (label, value, explanation) =>
  el(
    "div",
    { class: "tile" },
    el("span", { class: "muted" }, label),
    el("strong", {}, value),
    explanation && el("span", { class: "muted" }, explanation),
  );

/**
 * A table with the given column names. On phones, a "stacked" one shows each row as a block, with
 * the names of the columns before the values. "add" adds more rows.
 */
export function table(names, rows, { stacked = false } = {}) {
  const body = el("tbody");
  const add = (more) =>
    body.append(
      ...more.map((values) =>
        el(
          "tr",
          {},
          values.map((value, index) =>
            el("td", { "data-label": stacked && index > 0 && names[index] }, value),
          ),
        ),
      ),
    );
  add(rows);
  const head = names.map((name) => el("th", { scope: "col" }, name));
  const node = el(
    "div",
    { class: stacked ? "scroll stacked" : "scroll", tabindex: 0 },
    el("table", {}, el("thead", {}, el("tr", {}, head)), body),
  );
  return { node, add };
}

/** Show the first page of a list and a "Load more" button for the rest. */
export function loadMore(first, fetchPage, addRows) {
  const footer = el("div", { class: "more" });
  const add = (page) => {
    addRows(page);
    footer.replaceChildren(
      page.next
        ? actionButton(t("Load more"), async () => add(await fetchPage(page.next)))
        : el("span", { class: "muted" }, t("That's everything.")),
    );
  };
  add(first);
  return footer;
}

// --- Buttons and fields

/** A button that is disabled while it works and shows an error next to it. */
export function actionButton(label, action, props = {}) {
  const button = el("button", { type: "button", ...props }, label);
  button.addEventListener("click", async () => {
    button.disabled = true;
    if (button.nextElementSibling?.matches(".error")) button.nextElementSibling.remove();
    try {
      await action(button);
    } catch (error) {
      console.error(error);
      button.after(errorNote(error));
    } finally {
      button.disabled = false;
    }
  });
  return button;
}

/** For links that change something on this page. With a key for a new tab or window, they open. */
export const followHere = (action) => (event) => {
  if (event.ctrlKey || event.metaKey || event.shiftKey) return;
  event.preventDefault();
  action();
};

/** A button that only has an icon. */
export const iconButton = (name, label, onclick) =>
  el(
    "button",
    { type: "button", class: "icon-button", title: label, "aria-label": label, onclick },
    icon(name),
  );

/** A form whose buttons do the work, so that sending it does nothing by itself. */
export const form = (props, ...children) =>
  el("form", { ...props, onsubmit: (event) => event.preventDefault() }, ...children);

/**
 * Buttons next to each other, of which one is selected. Each option has a value, and a text or
 * elements to show. Setting "value" does not call "onchange".
 */
export function choices(label, options, onchange) {
  const buttons = options.map(([value, ...content]) =>
    el(
      "button",
      { type: "button", value, onclick: () => onchange(value) },
      content.length ? content : value,
    ),
  );
  return {
    node: el("div", { class: "choices", role: "group", "aria-label": label }, buttons),
    set value(selected) {
      for (const button of buttons)
        button.setAttribute("aria-pressed", button.value === String(selected));
    },
    /** Only these values can be selected. */
    set allowed(values) {
      for (const button of buttons) button.disabled = !values.includes(button.value);
    },
  };
}

/** Close a menu with a click outside it or the Escape key. */
export function closeOutside(menu) {
  document.addEventListener("click", ({ target }) => {
    if (!menu.contains(target)) menu.open = false;
  });
  menu.addEventListener("keydown", ({ key }) => {
    if (key !== "Escape" || !menu.open) return;
    menu.open = false;
    menu.querySelector("summary").focus();
  });
  return menu;
}

/** Where the left side of something this wide has to be, to stay inside the window. */
export const insideWindow = (left, width) =>
  Math.max(8, Math.min(left, document.documentElement.clientWidth - 8 - width));
