import { api, el, formatMoment, formatNumber, main, show, songLinks, songName } from "./common.js";

const results = el("section", { class: "card" });
main.append(el("h1", {}, "Favourites"), results);

const row = ({ song, plays, last_played, station }) =>
  el(
    "tr",
    {},
    el("td", {}, songName(song)),
    el("td", {}, songLinks(song)),
    el("td", {}, last_played ? `${formatMoment(last_played)}, ${station}` : "Not played"),
    el("td", {}, formatNumber(plays)),
  );

show(results, async () => {
  const { favourites } = await api("favourites");
  if (!favourites.length) {
    results.append(
      el("p", { class: "muted" }, "No favourites yet. Press ☆ next to a song to add it."),
    );
    return;
  }
  results.append(
    el(
      "div",
      { class: "scroll" },
      el(
        "table",
        {},
        el(
          "thead",
          {},
          el(
            "tr",
            {},
            ["Song", "Listen", "Last played", "Plays"].map((name) =>
              el("th", { scope: "col" }, name),
            ),
          ),
        ),
        el("tbody", {}, favourites.map(row)),
      ),
    ),
  );
});
