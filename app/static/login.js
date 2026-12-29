const params = new URLSearchParams(location.search);
document.querySelector("[name=next]").value = params.get("next") ?? "";
const error = document.querySelector(".error");
error.hidden = !params.has("failed");
if (params.get("failed") === "wait") {
  error.textContent = "Too many attempts. Try again in 15 minutes.";
}
