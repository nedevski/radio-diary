// The plays graph: one bar per day, week or month.

import "./vendor/chart.umd.js";
import { el, formatDay, formatNumber, percent, plural } from "./common.js";

const { Chart } = globalThis;
Chart.defaults.font.family = "Onest, system-ui, sans-serif";
const dark = matchMedia("(prefers-color-scheme: dark)");
const color = (name) => getComputedStyle(document.documentElement).getPropertyValue(name).trim();

const shortDay = (day) =>
  new Date(day).toLocaleDateString("en-GB", { day: "numeric", month: "short", timeZone: "UTC" });
const month = (day) =>
  new Date(day).toLocaleDateString("en-GB", { month: "short", year: "numeric", timeZone: "UTC" });
const weekday = (day) =>
  new Date(day).toLocaleDateString("en-GB", { weekday: "long", timeZone: "UTC" });

function fullLabel({ start, end }, size) {
  if (size === "month") return month(start);
  return size === "day" ? `${weekday(start)}, ${formatDay(start)}` : period(start, end);
}

export const period = (from, to) =>
  from === to ? formatDay(from) : `${formatDay(from)} – ${formatDay(to)}`;

/** What to say about a bar. */
function describe(bar, previous) {
  if (bar.no_data) return ["Before the first recorded play"];
  const lines = [plural(bar.plays, "play")];
  if (bar.songs !== undefined && bar.top) {
    lines.push(plural(bar.songs, "different song"));
    lines.push(`Top: ${bar.top.artist} - ${bar.top.title} (${formatNumber(bar.top.plays)})`);
  }
  if (previous && !bar.partial && !previous.partial && !previous.no_data) {
    const change = bar.plays - previous.plays;
    const share = previous.plays && change ? ` (${percent(change, previous.plays)})` : "";
    lines.push(`${change > 0 ? "+" : ""}${formatNumber(change)}${share} from the previous bar`);
  }
  if (bar.partial) lines.push("Incomplete: only part of it is counted");
  if (bar.gaps.length) lines.push(`Songs may be missing: ${bar.gaps.join(", ")}`);
  return lines;
}

/** Split a text into lines, as the graph cuts off tooltips that are wider than itself. */
function wrap(text, length) {
  const lines = [""];
  for (const word of text.split(" ")) {
    if (lines.at(-1) && lines.at(-1).length + word.length >= length) lines.push(word);
    else lines.push(`${lines.pop()} ${word}`.trim());
  }
  return lines;
}

/** A small triangle above bars with missing data, so it does not depend on color alone. */
const gapMarks = {
  id: "gapMarks",
  afterDatasetsDraw(chart, _, { bars }) {
    const { ctx } = chart;
    ctx.save();
    ctx.fillStyle = color("--warning-line");
    ctx.strokeStyle = color("--text");
    chart.getDatasetMeta(0).data.forEach(({ x, y }, index) => {
      if (!bars[index].gaps.length) return;
      const top = Math.max(y - 12, 1);
      ctx.beginPath();
      ctx.moveTo(x, top);
      ctx.lineTo(x + 5, top + 8);
      ctx.lineTo(x - 5, top + 8);
      ctx.closePath();
      ctx.fill();
      ctx.stroke();
    });
    ctx.restore();
  },
};

function draw(canvas, { buckets, bucket: size }, details) {
  const lines = (index) => {
    const bar = details ? buckets[index] : { ...buckets[index], top: null };
    return describe(bar, buckets[index - 1]);
  };
  const muted = color("--muted");
  const line = color("--line");
  return new Chart(canvas, {
    type: "bar",
    plugins: [gapMarks],
    data: {
      labels: buckets.map(({ start }) => (size === "month" ? month(start) : shortDay(start))),
      datasets: [
        {
          data: buckets.map(({ plays }) => plays),
          backgroundColor: buckets.map(({ partial }) => color("--bar") + (partial ? "80" : "")),
          hoverBackgroundColor: color("--bar-hover"),
          borderRadius: { topLeft: 4, topRight: 4 },
          maxBarThickness: 24,
          categoryPercentage: 0.9,
          barPercentage: 0.9,
        },
      ],
    },
    options: {
      maintainAspectRatio: false,
      animation: false,
      layout: { padding: { top: 14 } },
      interaction: { mode: "index", intersect: false },
      scales: {
        x: {
          grid: { display: false },
          border: { color: line },
          ticks: { color: muted, maxRotation: 0, autoSkipPadding: 16 },
        },
        y: {
          beginAtZero: true,
          border: { display: false },
          grid: { color: line },
          ticks: { color: muted, precision: 0, maxTicksLimit: 6 },
        },
      },
      plugins: {
        gapMarks: { bars: buckets },
        legend: { display: false },
        tooltip: {
          displayColors: false,
          padding: 12,
          cornerRadius: 10,
          bodySpacing: 4,
          backgroundColor: color("--text"),
          titleColor: color("--page"),
          bodyColor: color("--page"),
          callbacks: {
            title: ([{ dataIndex }]) => fullLabel(buckets[dataIndex], size),
            label: ({ dataIndex, chart }) =>
              lines(dataIndex).flatMap((text) => wrap(text, chart.width / 9)),
          },
        },
      },
    },
  });
}

/** The graph with its notes and the same numbers as a table. */
export function playsChart(data, { details = true } = {}) {
  const { buckets, bucket: size } = data;
  const canvas = el("canvas", {
    role: "img",
    "aria-label": `Plays per ${size}. The table below has the same numbers.`,
  });
  const notes = [
    buckets.some(({ partial }) => partial) && "Lighter bars are incomplete.",
    buckets.some(({ gaps }) => gaps.length) && "▲ Songs may be missing.",
  ].filter(Boolean);
  const table = el("table");
  const container = el(
    "div",
    {},
    el("div", { class: "chart" }, canvas),
    notes.length > 0 && el("p", { class: "muted note" }, notes.join(" ")),
    el(
      "details",
      { ontoggle: () => table.children.length || fillTable(table, buckets, size, details) },
      el("summary", {}, "Show as table"),
      el("div", { class: "scroll table-view" }, table),
    ),
  );

  let chart;
  const redraw = () => {
    chart?.destroy();
    chart = draw(canvas, data, details);
  };
  // The canvas needs a size and the font, so it is drawn once both are there.
  requestAnimationFrame(async () => {
    await document.fonts.load("12px Onest");
    if (canvas.isConnected) redraw();
  });
  dark.addEventListener("change", redraw);
  const destroy = () => {
    dark.removeEventListener("change", redraw);
    chart?.destroy();
  };
  return { container, destroy };
}

function fillTable(table, buckets, size, details) {
  const cells = (tag, values) =>
    el(
      "tr",
      {},
      values.map((value) => el(tag, {}, value)),
    );
  const names = details ? ["Period", "Plays", "Songs", "Top song", "Notes"] : ["Period", "Plays"];
  table.append(
    el("thead", {}, cells("th", names)),
    el(
      "tbody",
      {},
      buckets.map((bar) => {
        const row = [fullLabel(bar, size), formatNumber(bar.plays)];
        if (details) {
          const notes = [
            bar.partial && "Incomplete",
            bar.gaps.length > 0 && "Songs may be missing",
          ];
          row.push(
            formatNumber(bar.songs),
            bar.top ? `${bar.top.artist} - ${bar.top.title} (${bar.top.plays})` : "",
            notes.filter(Boolean).join(", "),
          );
        }
        return cells("td", row);
      }),
    ),
  );
}
