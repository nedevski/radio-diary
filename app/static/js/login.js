import { t } from "./i18n.js";

const params = new URLSearchParams(location.search);
document.querySelector("[name=next]").value = params.get("next") ?? "";
const error = document.querySelector(".error");
error.hidden = !params.has("failed");
if (params.get("failed") === "locked") {
  error.textContent = t("Logging in is locked after too many wrong attempts. Try again later.");
}

// The page is always dark, so the bar of the browser on phones is too
const page = getComputedStyle(document.documentElement).getPropertyValue("--page").trim();
for (const meta of document.querySelectorAll("[name=theme-color]")) {
  meta.content = page;
}
