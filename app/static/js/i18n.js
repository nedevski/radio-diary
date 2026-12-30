// The language of the page. The English texts in the code are the keys of the dictionary.

/** "bg" or "en", as chosen by the server. */
export const lang = document.documentElement.lang;

const { texts, plurals, server } = lang === "en" ? {} : await dictionary();

async function dictionary() {
  try {
    return await (await fetch(`static/lang/${lang}.json`)).json();
  } catch (error) {
    console.error(error); // the page is still useful in English
    return {};
  }
}

/** A text in the language of the page. "{name}" in it is replaced by the value with that name. */
export const t = (text, values = {}) =>
  (texts?.[text] ?? text).replace(/\{(\w+)\}/g, (_, name) => values[name]);

/** The word for one or for many, such as "song" or "songs". */
export const word = (count, one, many) => (plurals?.[one] ?? [one, many])[count === 1 ? 0 : 1];

const patterns = Object.entries(server ?? {})
  .filter(([text]) => text.includes("{}"))
  .map(([text, translation]) => {
    const parts = text.split("{}").map((part) => part.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"));
    return [new RegExp(`^${parts.join("(.*)")}$`, "s"), translation];
  });

function translated(message) {
  if (server[message]) return server[message];
  for (const [pattern, translation] of patterns) {
    const found = pattern.exec(message);
    if (!found) continue;
    const values = found.slice(1).map((value) => translated(value) ?? value);
    return translation.replaceAll("{}", () => values.shift());
  }
  return undefined;
}

/** A message of the server, which is always in English. "{}" is a part that changes. */
export function fromServer(message) {
  if (!message || !server) return message;
  const found = translated(message);
  if (found) return found;
  // Some start with a capital letter only when they are shown on their own.
  const inside = translated(message[0].toLowerCase() + message.slice(1));
  return inside ? inside[0].toUpperCase() + inside.slice(1) : message;
}

// The filters in the address may have changed since the page was opened.
document.querySelector(".language").addEventListener("click", ({ currentTarget }) => {
  const address = new URL(location.href);
  address.searchParams.set("lang", currentTarget.hreflang);
  currentTarget.href = address.href;
});
