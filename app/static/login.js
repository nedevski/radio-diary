const params = new URLSearchParams(location.search);
document.querySelector("[name=next]").value = params.get("next") ?? "";
document.querySelector(".error").hidden = !params.has("failed");
