// The graphs: plays per day, week or month, and requests to other services.

import "./vendor/chart.umd.js";
import { el, formatDate, formatDay, formatNumber, formatTime, percent, plural } from "./common.js";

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

/** What all graphs have in common, in the current colors. */
function look() {
  const muted = color("--muted");
  const line = color("--line");
  return {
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
    tooltip: {
      padding: 12,
      cornerRadius: 10,
      bodySpacing: 4,
      backgroundColor: color("--text"),
      titleColor: color("--page"),
      bodyColor: color("--page"),
    },
  };
}

/** Draw a graph, now and when the colors change. Returns how to remove it. */
function keepDrawn(canvas, drawChart) {
  let chart;
  const redraw = () => {
    chart?.destroy();
    chart = drawChart();
  };
  // The canvas needs a size and the font, so it is drawn once both are there.
  requestAnimationFrame(async () => {
    await document.fonts.load("12px Onest");
    if (canvas.isConnected) redraw();
  });
  dark.addEventListener("change", redraw);
  return () => {
    dark.removeEventListener("change", redraw);
    chart?.destroy();
  };
}

function draw(canvas, { buckets, bucket: size }, details) {
  const lines = (index) => {
    const bar = details ? buckets[index] : { ...buckets[index], top: null };
    return describe(bar, buckets[index - 1]);
  };
  const { scales, tooltip } = look();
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
      scales,
      plugins: {
        gapMarks: { bars: buckets },
        legend: { display: false },
        tooltip: {
          ...tooltip,
          displayColors: false,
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

  return { container, destroy: keepDrawn(canvas, () => draw(canvas, data, details)) };
}

/**
 * Requests per service, stacked. "colors" has a CSS variable per service, and "tick" gives the
 * text below a bar, if any, and is told whether the graph is narrow. "update" shows other bars in the same graph.
 */
export function requestsChart({ bars, services, colors, tick, label }) {
  const canvas = el("canvas", { role: "img", "aria-label": label });
  const requestsOf = (service) => bars.map(({ requests }) => requests[service] || null);
  const drawChart = () => {
    const { scales, tooltip } = look();
    Object.assign(scales.x, { stacked: true });
    Object.assign(scales.x.ticks, {
      autoSkip: false,
      callback: (_, index) => tick(bars[index].start, canvas.clientWidth < 400),
    });
    scales.y.stacked = true;
    return new Chart(canvas, {
      type: "bar",
      data: {
        labels: bars.map(({ start }) => start),
        datasets: services.map((service, index) => ({
          label: service,
          data: requestsOf(service),
          backgroundColor: color(colors[index]),
          // A thin line between the parts of a bar
          borderColor: color("--page"),
          borderWidth: { top: 1 },
          maxBarThickness: 24,
          categoryPercentage: 0.9,
          barPercentage: 0.9,
        })),
      },
      options: {
        maintainAspectRatio: false,
        animation: false,
        interaction: { mode: "index", intersect: false },
        scales,
        plugins: {
          legend: { display: false },
          tooltip: {
            ...tooltip,
            boxPadding: 6,
            callbacks: {
              title: ([{ dataIndex }]) => {
                const { start } = bars[dataIndex];
                const end = bars[dataIndex + 1]?.start;
                return `${formatDate(start)}, ${formatTime(start)} – ${end ? formatTime(end) : "now"}`;
              },
              label: ({ dataset, raw }) => `${dataset.label}: ${formatNumber(raw ?? 0)}`,
            },
          },
        },
      },
    });
  };
  const container = el("div", { class: "chart small" }, canvas);
  const update = (next) => {
    bars = next;
    const chart = Chart.getChart(canvas);
    if (!chart) return; // not drawn yet
    chart.data.labels = bars.map(({ start }) => start);
    services.forEach((service, index) => {
      chart.data.datasets[index].data = requestsOf(service);
    });
    chart.update();
  };
  return { container, update, destroy: keepDrawn(canvas, drawChart) };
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
