// The address of the page, and calling the app's API.

import { fromServer, t } from "./i18n.js";

/** The address of this page in the app, such as "plays" or "station/1". Empty on the home page. */
export const page = location.pathname.slice(new URL(document.baseURI).pathname.length);

export const params = new URLSearchParams(location.search);

/** The login, which returns to this page. */
export const loginAddress = () => `login?next=${encodeURIComponent(page + location.search)}`;

/** Build "?a=1&b=2" from the values that are set. */
export function query(values) {
  const set = Object.entries(values).filter(([, value]) => ![undefined, null, ""].includes(value));
  return set.length ? `?${new URLSearchParams(set)}` : "";
}

export function setParams(values) {
  history.replaceState(null, "", location.pathname + query(values));
}

/** A promise that never ends, for when the browser is going to another page. */
export const leaving = () => new Promise(() => {});

/**
 * Call the API. A body makes it a POST, unless another method is given. "signal" can cancel it.
 */
export async function api(path, { body, method = body ? "POST" : "GET", signal } = {}) {
  let response;
  try {
    response = await fetch(`api/${path}`, {
      method,
      signal,
      headers: body && { "Content-Type": "application/json" },
      body: body && JSON.stringify(body),
    });
  } catch {
    throw new Error(t("The app cannot be reached."));
  }
  if (response.status === 401) {
    location.href = loginAddress();
    return leaving();
  }
  const data = await response.json().catch(() => null);
  if (!response.ok) {
    const detail =
      typeof data?.detail === "string" ? fromServer(data.detail) : t("Something went wrong.");
    throw Object.assign(new Error(detail), { status: response.status });
  }
  return data;
}
