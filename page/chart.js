// Small-multiple and summary line charts with optional shared Y-axis scaling and synced day hover.
const DEFAULT_WIDTH = 320, DEFAULT_HEIGHT = 148, LEFT = 38, RIGHT = 14, TOP = 12, BOTTOM = 24;

function svg(tag, attributes, text) {
  const node = document.createElementNS("http://www.w3.org/2000/svg", tag);
  for (const [name, value] of Object.entries(attributes)) node.setAttribute(name, value);
  if (text !== undefined) node.textContent = text;
  return node;
}

export function niceTop(highest) {
  const safe = Math.max(1, highest || 0);
  return [5, 10, 20, 30, 40, 60, 80, 100, 150, 200, 300, 500].find((step) => step >= safe) ?? Math.ceil(safe / 100) * 100;
}

function defaultFormat(value) {
  return Number.isInteger(value) ? String(value) : value.toFixed(1);
}

export function lineChart(name, points, label, start, options = {}) {
  const width = options.width ?? DEFAULT_WIDTH;
  const height = options.height ?? DEFAULT_HEIGHT;
  const format = options.format ?? defaultFormat;
  const [first, last] = [points[0], points.at(-1)];
  const rawMax = Math.max(start ? start.value : 0, ...points.map((p) => p.value));
  const top = options.top ?? niceTop(rawMax);
  const span = Math.max(1, last.day - first.day);
  const x = (day) => LEFT + ((day - first.day) / span) * (width - LEFT - RIGHT);
  const y = (value) => height - BOTTOM - (Math.min(value, top) / top) * (height - TOP - BOTTOM);

  const box = document.createElement("div");
  box.className = options.className ? `chart ${options.className}` : "chart";

  const head = document.createElement("div");
  head.className = "chart-name";
  const title = document.createElement("strong");
  title.textContent = name;
  const reading = document.createElement("span");
  const showLast = () => {
    reading.textContent = start ? `Start ${format(start.value)} · Now ${format(last.value)}` : `Now ${format(last.value)}`;
  };
  showLast();
  head.append(title, reading);

  const picture = svg("svg", {
    viewBox: `0 0 ${width} ${height}`,
    role: "img",
    "aria-label": start
      ? `${name}, ${label}: started at ${format(start.value)} on day ${start.day}, now ${format(last.value)} on day ${last.day}`
      : `${name}, ${label}: now ${format(last.value)} on day ${last.day}`,
  });

  const ticks = top >= 4 ? [0, top / 2, top] : [0, top];
  for (const value of ticks) {
    picture.append(svg("line", { class: "grid", x1: LEFT, x2: width - RIGHT, y1: y(value), y2: y(value) }));
    picture.append(svg("text", { x: LEFT - 8, y: y(value) + 4, "text-anchor": "end" }, format(value)));
  }

  const path = points.map((p, i) => `${i ? "L" : "M"}${x(p.day).toFixed(1)} ${y(p.value).toFixed(1)}`).join("");
  picture.append(svg("path", { class: "wash", d: `${path}L${x(last.day).toFixed(1)} ${y(0).toFixed(1)}L${x(first.day).toFixed(1)} ${y(0).toFixed(1)}Z` }));
  if (start) {
    picture.append(svg("line", { class: "start", x1: LEFT, x2: width - RIGHT, y1: y(start.value), y2: y(start.value) }));
  }
  picture.append(
    svg("path", { class: "line", d: path }),
    svg("text", { x: LEFT, y: height - 6 }, `Day ${first.day}`),
  );
  if (last.day > first.day) {
    picture.append(svg("text", { x: width - RIGHT, y: height - 6, "text-anchor": "end" }, `Day ${last.day}`));
  }

  const cross = svg("line", { class: "cross", y1: TOP, y2: height - BOTTOM, visibility: "hidden" });
  const dot = svg("circle", { class: "dot", r: 4.5, cx: x(last.day), cy: y(last.value) });
  picture.append(cross, dot);

  function showDay(targetDay) {
    if (targetDay === null) {
      cross.setAttribute("visibility", "hidden");
      dot.setAttribute("cx", x(last.day));
      dot.setAttribute("cy", y(last.value));
      showLast();
      return;
    }
    const near = points.reduce((best, p) => (Math.abs(p.day - targetDay) < Math.abs(best.day - targetDay) ? p : best));
    cross.setAttribute("x1", x(near.day));
    cross.setAttribute("x2", x(near.day));
    cross.setAttribute("visibility", "visible");
    dot.setAttribute("cx", x(near.day));
    dot.setAttribute("cy", y(near.value));
    reading.textContent = `Day ${near.day}: ${format(near.value)}`;
  }

  picture.addEventListener("pointermove", (event) => {
    const area = picture.getBoundingClientRect();
    const day = first.day + ((((event.clientX - area.left) / area.width) * width - LEFT) / (width - LEFT - RIGHT)) * span;
    const near = points.reduce((best, p) => (Math.abs(p.day - day) < Math.abs(best.day - day) ? p : best));
    if (options.onHoverDay) options.onHoverDay(near.day);
    else showDay(near.day);
  });

  picture.addEventListener("pointerleave", () => {
    if (options.onHoverDay) options.onHoverDay(null);
    else showDay(null);
  });

  box.highlightDay = showDay;
  box.append(head, picture);
  return box;
}
