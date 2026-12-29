import {
  api,
  el,
  favouriteButton,
  formatMoment,
  main,
  plural,
  show,
  songLinks,
  songName,
  stationName,
} from "./common.js";

const results = el("section", {});
main.append(el("h1", {}, "Favourites"), results);

const row = ({ song, plays, last_played, station_id, station }) =>
  el(
    "tr",
    {},
    el("td", { class: "star" }, favouriteButton(song)),
    el("td", {}, songName(song)),
    el(
      "td",
      {},
      last_played
        ? [formatMoment(last_played), el("br"), stationName({ id: station_id, name: station })]
        : "Not played",
    ),
    el("td", {}, plural(plays, "play")),
    el("td", {}, songLinks(song)),
  );

show(results, async () => {
  const { favourites } = await api("favourites");
  if (!favourites.length) {
    results.append(
      el("p", { class: "muted" }, "No favourites yet. Press the star next to a song to add it."),
    );
    return;
  }
  results.append(
    el(
      "div",
      { class: "scroll" },
      el(
        "table",
        { class: "stack favourites" },
        el(
          "thead",
          {},
          el(
            "tr",
            {},
            el("td"),
            ["Song", "Last played", "Plays", "Links"].map((name) =>
              el("th", { scope: "col" }, name),
            ),
          ),
        ),
        el("tbody", {}, favourites.map(row)),
      ),
    ),
  );
});
