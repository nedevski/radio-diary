// Shared by all pages: building elements, calling the API and the page header.

const PAGES = [["./", "Stations"]];

/** Create an element. Text is always added as text, never as HTML. */
export function el(tag, props = {}, ...children) {
  const node = document.createElement(tag);
  for (const [name, value] of Object.entries(props)) {
    if (value === undefined || value === null || value === false) continue;
    if (name.startsWith("on")) node.addEventListener(name.slice(2), value);
    else node.setAttribute(name, value === true ? "" : value);
  }
  node.append(...children.flat().filter((child) => child !== null && child !== undefined));
  return node;
}

function header() {
  const current = location.pathname.split("/").pop() || "./";
  return el(
    "header",
    { class: "site-header" },
    el(
      "a",
      { class: "brand", href: "./" },
      el("img", { src: "static/icon.svg", alt: "", width: 24, height: 24 }),
      "Radio songs",
    ),
    el(
      "nav",
      { "aria-label": "Pages" },
      PAGES.map(([href, name]) =>
        el("a", { href, "aria-current": href === current && "page" }, name),
      ),
    ),
    el("form", { method: "post", action: "logout" }, el("button", {}, "Log out")),
  );
}

document.body.prepend(header());
