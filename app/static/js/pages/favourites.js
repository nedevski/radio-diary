import { api } from "../api.js";
import { el, main, note, pageHeader, show } from "../dom.js";
import { formatMoment, plural } from "../format.js";
import { songRow, songRows } from "../songs.js";
import { stationName } from "../status.js";

const results = el("section");
main.append(pageHeader("Favourites"), results);

const row = ({ song, plays, last_played, station_id: id, station: name }) =>
  songRow(song, {
    details: last_played
      ? [
          el("span", { class: "muted" }, plural(plays, "play")),
          el("span", { class: "muted" }, formatMoment(last_played)),
          stationName({ id, name }),
        ]
      : el("span", { class: "muted" }, "Not played"),
  });

show(results, async () => {
  const { favourites } = await api("favourites");
  if (!favourites.length) {
    results.append(note("No favourites yet. Press the star next to a song to add it."));
    return;
  }
  const list = songRows();
  list.classList.add("favourites");
  list.append(...favourites.map(row));
  results.append(list);
});
