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
              el("span", { class: "time muted" }, formatTime(play.started_at)),
              !station && stationLogo(play),
              favouriteButton(play.song),
              songName(play.song),
              songLinks(play.song),
            ),
          ),
        )
      : el("p", { class: "muted" }, "No songs yet."),
  );
}

function top(title, songs, stats) {
  const list = rankedList();
  list.add(
    songs.map(({ song, plays }) => [
      songName(song),
      plays,
      matchButton(song),
      favouriteButton(song),
    ]),
  );
  return el(
    "section",
    {},
    el(
      "div",
      { class: "section-title" },
      el("h2", {}, title),
      el("a", { href: `stats${query({ station: station?.id, ...stats })}` }, "Stats"),
    ),
    songs.length ? list.element : el("p", { class: "muted" }, "No songs yet."),
  );
}

/** On phones, only one of the three lists is shown. */
let shown = 0;
function onlyOne(lists) {
  const buttons = ["Month", "Year", "Lifetime"].map((name, index) =>
    el("button", { type: "button", onclick: () => select(index) }, name),
  );
  const select = (index) => {
    shown = index;
    buttons.forEach((button, number) => {
      button.setAttribute("aria-pressed", number === index);
      lists[number].classList.toggle("not-on-phones", number !== index);
    });
  };
  select(shown);
  return el(
    "div",
    {},
    el("h2", { class: "phones-only" }, "Most played"),
    el("div", { class: "choices phones-only", role: "group", "aria-label": "Period" }, buttons),
    el("div", { class: "columns" }, lists),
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
  content.replaceChildren(
    recent(data.recent),
    onlyOne([
      top(`${month} ${year}`, data.top.month, { from: `${today.slice(0, 7)}-01`, to: today }),
      top(year, data.top.year, { from: `${year}-01-01`, to: today }),
      top("Lifetime", data.top.lifetime, { range: "lifetime" }),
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
