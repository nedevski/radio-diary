import {
  api,
  el,
  formatNumber,
  formatTime,
  main,
  params,
  plural,
  query,
  show,
  songLinks,
  songName,
  status,
} from "./common.js";

const REFRESH = 5 * 60 * 1000;

const { stations, today } = status;
const wanted = Number(params.get("station"));
const station = stations.find(({ id }) => id === wanted) ?? stations[0];

function recent(plays) {
  return el(
    "section",
    { class: "card" },
    el(
      "div",
      { class: "card-title" },
      el("h2", {}, "Last played"),
      el("a", { href: `plays${query({ station: station.id, day: today })}` }, "All songs today"),
    ),
    plays.length
      ? el(
          "ol",
          { class: "recent" },
          plays.map(({ started_at, song }) =>
            el(
              "li",
              {},
              el("span", { class: "time muted" }, formatTime(started_at)),
              songName(song),
              songLinks(song),
            ),
          ),
        )
      : el("p", { class: "muted" }, "No songs yet."),
  );
}

function top(title, songs, stats) {
  const most = songs[0]?.plays;
  return el(
    "section",
    { class: "card" },
    el(
      "div",
      { class: "card-title" },
      el("h2", {}, title),
      el("a", { href: `stats${query({ station: station.id, ...stats })}` }, "Stats"),
    ),
    songs.length
      ? el(
          "ol",
          { class: "top" },
          songs.map(({ song, plays }, index) =>
            el(
              "li",
              {},
              el("span", { class: "rank muted" }, index + 1),
              songName(song),
              el("span", { class: "count", title: plural(plays, "play") }, formatNumber(plays)),
              el("span", { class: "meter", style: `--share: ${plays / most}` }),
            ),
          ),
        )
      : el("p", { class: "muted" }, "No songs yet."),
  );
}

const content = el("div", { class: "dashboard" });

async function load() {
  const data = await api(`dashboard${query({ station: station.id })}`);
  const month = new Date(today).toLocaleDateString("en-GB", { month: "long", timeZone: "UTC" });
  const year = today.slice(0, 4);
  content.replaceChildren(
    recent(data.recent),
    el(
      "div",
      { class: "columns" },
      top(`${month} ${year}`, data.top.month, { from: `${today.slice(0, 7)}-01`, to: today }),
      top(year, data.top.year, { from: `${year}-01-01`, to: today }),
      top("Lifetime", data.top.lifetime, { range: "lifetime" }),
    ),
  );
}

if (station) {
  main.append(
    el(
      "nav",
      { class: "tabs", "aria-label": "Stations" },
      stations.map(({ id, name }) =>
        el("a", { href: `./?station=${id}`, "aria-current": id === station.id && "page" }, name),
      ),
    ),
    el(
      "h1",
      {},
      station.name,
      !station.active && el("small", { class: "muted" }, " · not syncing"),
    ),
    content,
  );
  show(content, load);
  // Keeps an open dashboard current. A failed refresh leaves the old data in place.
  setInterval(() => document.hidden || load().catch(console.error), REFRESH);
} else {
  main.append(el("h1", {}, "Stations"), el("p", { class: "muted" }, "There are no stations yet."));
}
