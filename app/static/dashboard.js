import {
  api,
  el,
  favouriteButton,
  formatTime,
  icon,
  main,
  matchButton,
  page,
  params,
  query,
  rankedList,
  refreshStatus,
  show,
  songLinks,
  songName,
  stationName,
  status,
  todayNow,
} from "./common.js";

const REFRESH = 5 * 60 * 1000;
const CHECK = 60 * 1000;

const { stations } = status;
// Stations used to be at "/?station=1".
const wanted = page ? Number(page.split("/")[1]) : Number(params.get("station"));
/** Nothing for all stations */
const station = stations.find(({ id }) => id === wanted);
const address = ({ id }) => `station/${id}`;
if (page ? !station : wanted) location.replace(station ? address(station) : "./");

/** The logo of a play's station, with its name as a tooltip. */
function stationLogo({ station_id, station: name }) {
  const logo = stations.find(({ id }) => id === station_id)?.logo;
  return el(
    "span",
    { class: "station-logo", role: "img", title: name, "aria-label": name },
    logo ? el("img", { src: logo, alt: "", width: 24, height: 24 }) : icon("radio"),
  );
}

function recent(plays) {
  return el(
    "section",
    {},
    el(
      "div",
      { class: "section-title" },
      el("h2", {}, "Last played"),
      el(
        "a",
        { href: `plays${query({ station: station?.id, day: status.today })}` },
        "All songs today",
      ),
    ),
    plays.length
      ? el(
          "ol",
          { class: "recent" },
          plays.map((play) =>
            el(
              "li",
              {},
              el(
                "span",
                { class: "time muted" },
                !station && stationLogo(play),
                formatTime(play.started_at),
              ),
              songName(play.song),
              el("span", { class: "links" }, songLinks(play.song), favouriteButton(play.song)),
            ),
          ),
        )
      : el("p", { class: "muted" }, "No songs yet."),
  );
}

function top(songs) {
  const list = rankedList();
  list.add(
    songs.map(({ song, plays }) => [
      songName(song),
      plays,
      matchButton(song),
      favouriteButton(song),
    ]),
  );
  return el("div", {}, songs.length ? list.element : el("p", { class: "muted" }, "No songs yet."));
}

/** The chosen period stays the same on the other stations, until the browser tab is closed. */
const PERIOD = "dashboard-period";

/** One top 10 at a time. Each period has a name, its songs, and its dates on the stats page. */
function mostPlayed(periods) {
  const lists = periods.map(({ songs }) => top(songs));
  const link = el("a", {}, "Stats");
  const buttons = periods.map(({ name }, index) =>
    el("button", { type: "button", onclick: () => select(index) }, name),
  );
  const select = (index) => {
    sessionStorage.setItem(PERIOD, index);
    link.href = `stats${query({ station: station?.id, ...periods[index].dates })}`;
    buttons.forEach((button, number) => {
      button.setAttribute("aria-pressed", number === index);
      lists[number].hidden = number !== index;
    });
  };
  const saved = Number(sessionStorage.getItem(PERIOD));
  select(periods[saved] ? saved : 0);
  return el(
    "section",
    { class: "most-played" },
    el("div", { class: "section-title" }, el("h2", {}, "Most played"), link),
    el("div", { class: "choices", role: "group", "aria-label": "Period" }, buttons),
    lists,
  );
}

const content = el("div", { class: "dashboard" });

let loadedAt;

async function load() {
  loadedAt = Date.now();
  const data = await api(`dashboard${query({ station: station?.id })}`);
  const { today } = status;
  const month = new Date(today).toLocaleDateString("en-GB", { month: "long", timeZone: "UTC" });
  const year = today.slice(0, 4);
  const { top: songs } = data;
  content.replaceChildren(
    recent(data.recent),
    mostPlayed([
      { name: month, songs: songs.month, dates: { from: `${today.slice(0, 7)}-01`, to: today } },
      { name: year, songs: songs.year, dates: { from: `${year}-01-01`, to: today } },
      { name: "Lifetime", songs: songs.lifetime, dates: { range: "lifetime" } },
    ]),
  );
}

if (stations.length) {
  main.append(
    ...[
      el(
        "nav",
        { class: "tabs", "aria-label": "Stations" },
        el(
          "a",
          { href: "./", "aria-current": !station && "page" },
          el("span", { class: "station-name" }, icon("radio"), "All Stations"),
        ),
        stations.map((entry) =>
          el(
            "a",
            { href: address(entry), "aria-current": entry === station && "page" },
            stationName(entry),
          ),
        ),
      ),
      el("h1", { class: "visually-hidden" }, station?.name ?? "All Stations"),
      station?.active === false &&
        el("p", { class: "muted" }, "Paused, so new songs are not collected."),
      content,
    ].filter(Boolean),
  );
  document.querySelector(".tabs [aria-current]").scrollIntoView({ block: "nearest" });
  show(content, load);
  // Keeps an open dashboard current, also when a new day starts or the tab was in the
  // background. A failed refresh leaves the old data in place.
  const refresh = async () => {
    if (document.hidden) return;
    if (Date.now() - loadedAt < REFRESH && todayNow() <= status.today) return;
    try {
      await refreshStatus();
      await load();
    } catch (error) {
      console.error(error);
    }
  };
  setInterval(refresh, CHECK);
  document.addEventListener("visibilitychange", refresh);
} else {
  main.append(el("h1", {}, "Stations"), el("p", { class: "muted" }, "There are no stations yet."));
}
