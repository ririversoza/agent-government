// Pure-SVG relationship, faction, and household map with zero dependencies.
const WIDTH = 680, HEIGHT = 430;
const CX = WIDTH / 2, CY = HEIGHT / 2;
const RX = 210, RY = 136;
const NODE_R = 16;

function svg(tag, attrs = {}, text) {
  const node = document.createElementNS("http://www.w3.org/2000/svg", tag);
  for (const [key, val] of Object.entries(attrs)) node.setAttribute(key, String(val));
  if (text !== undefined) node.textContent = text;
  return node;
}

function postsOf(name, law, realm) {
  const held = Object.values(law?.posts ?? {}).filter(([who]) => who === name).map(([, title]) => title);
  if (realm) {
    if (realm.council.includes(name)) held.unshift("Councillor");
    if (realm.queen === name) held.unshift("Queen");
    if (realm.king === name) held.unshift("King");
  } else if (law?.leader === name) held.unshift("Leader");
  if (law?.method === "council" && (law.council ?? []).includes(name)) held.unshift(law.council_name || "Council");
  return held;
}

function orderForHouseholds(people) {
  const byName = new Map(people.map((p) => [p.name, p]));
  const placed = new Set();
  const ordered = [];
  for (const person of people) {
    if (placed.has(person.name)) continue;
    ordered.push(person);
    placed.add(person.name);
    if (person.partner && byName.has(person.partner) && !placed.has(person.partner)) {
      ordered.push(byName.get(person.partner));
      placed.add(person.partner);
    }
  }
  return ordered;
}

function initialsOf(name, allNames) {
  const first = name.slice(0, 1).toUpperCase();
  const collision = allNames.filter((n) => n.slice(0, 1).toUpperCase() === first).length > 1;
  return collision ? name.slice(0, 2) : first;
}

function curvePath(p1, p2, offset, trimStart, trimEnd) {
  const dx = p2.x - p1.x;
  const dy = p2.y - p1.y;
  const dist = Math.hypot(dx, dy) || 1;
  const ux = dx / dist;
  const uy = dy / dist;
  // Perpendicular normal
  const nx = -uy;
  const ny = ux;
  const mx = (p1.x + p2.x) / 2 + nx * offset;
  const my = (p1.y + p2.y) / 2 + ny * offset;

  // Trim endpoints along tangent toward control point
  const sdx = mx - p1.x, sdy = my - p1.y;
  const sdist = Math.hypot(sdx, sdy) || 1;
  const sx = p1.x + (sdx / sdist) * trimStart;
  const sy = p1.y + (sdy / sdist) * trimStart;

  const edx = p2.x - mx, edy = p2.y - my;
  const edist = Math.hypot(edx, edy) || 1;
  const ex = p2.x - (edx / edist) * trimEnd;
  const ey = p2.y - (edy / edist) * trimEnd;

  return { d: `M${sx.toFixed(1)} ${sy.toFixed(1)} Q${mx.toFixed(1)} ${my.toFixed(1)} ${ex.toFixed(1)} ${ey.toFixed(1)}`, mx, my };
}

function feelingLabel(score) {
  return score >= 3 ? "trusts deeply" : score >= 1 ? "likes" : score <= -3 ? "resents" : score <= -1 ? "distrusts" : "is unsure of";
}

export function relationshipGraph(town, options = {}) {
  const { showTrust = true, showGrudges = true, showHouseholds = true, onSelectPerson } = options;
  const container = document.createElement("div");
  container.className = "graph-box";

  const people = orderForHouseholds(town.people ?? []);
  if (!people.length) {
    const empty = document.createElement("p");
    empty.className = "muted";
    empty.textContent = "No living residents yet.";
    container.append(empty);
    return container;
  }

  const alive = new Set(people.map((p) => p.name));
  const allNames = people.map((p) => p.name);
  const pos = new Map();
  const count = people.length;

  people.forEach((person, i) => {
    const angle = -Math.PI / 2 + (i / count) * Math.PI * 2;
    const rx = count <= 4 ? RX * 0.78 : RX;
    const ry = count <= 4 ? RY * 0.78 : RY;
    pos.set(person.name, options.positions?.get(person.name) ?? {
      x: CX + Math.cos(angle) * rx,
      y: CY + Math.sin(angle) * ry,
      angle,
    });
  });

  // Gather living ties and households
  const {layer = "ties", labels = ["Trust", "Grudges"]} = options;
  const ties = [];
  const tieLookup = new Set();
  for (const person of people) {
    if (layer !== "ties") {
      for (const target of people) {
        const other = target.name;
        if (person.name === other) continue;
        const [trust, affection, resentment, loyalty] = person.connections?.[other] ?? [50,0,0,0];
        const faction = person.faction && person.faction === target.faction;
        const pact = town.alliances?.[[person.name,other].sort().join("|")];
        const values = layer === "bonds" ? [trust > 50 ? trust : 0, resentment] :
          layer === "close" ? [affection,loyalty] : [faction ? 100 : 0, pact ? 100 : 0];
        values.forEach((value,i) => {
          if (!value) return;
          const why = labels[i] + " · " + (layer === "groups" ? (i ? pact : person.faction) : value + "/100");
          ties.push({from:person.name,to:other,score:Math.ceil(value/20)*(i ? -1 : 1),why,derived:true});
          tieLookup.add(person.name + "\u001f" + other);
        });
      }
      continue;
    }
    for (const [other, [score, why]] of Object.entries(person.ties ?? {})) {
      if (!alive.has(other) || other === person.name || !score) continue;
      ties.push({ from: person.name, to: other, score, why });
      tieLookup.add(`${person.name}\u001f${other}`);
    }
  }

  const homes = [];
  for (const person of people) {
    if (person.partner && alive.has(person.partner) && person.name < person.partner) {
      homes.push([person.name, person.partner]);
    }
  }

  const children = (town.children ?? []).filter((c) => (c.parents ?? []).some((p) => alive.has(p)));

  const picture = svg("svg", {
    class: "rel-svg",
    viewBox: `0 0 ${WIDTH} ${HEIGHT}`,
    role: "img",
    "aria-label": `Relationship map of ${people.length} residents, ${homes.length} shared homes, and ${ties.length} feelings`,
  });

  const defs = svg("defs");
  for (const [id, color] of [["arrow-trust", "#145C4B"], ["arrow-grudge", "#A61B34"]]) {
    const marker = svg("marker", {
      id,
      viewBox: "0 0 10 10",
      refX: 8,
      refY: 5,
      markerWidth: 6,
      markerHeight: 6,
      orient: "auto-start-reverse",
    });
    marker.append(svg("path", { d: "M1 1.5 L9 5 L1 8.5 Z", fill: color }));
    defs.append(marker);
  }
  picture.append(defs);

  const edgeLayer = svg("g", { class: "graph-edges" });
  const homeLayer = svg("g", { class: "graph-homes" });
  const childLayer = svg("g", { class: "graph-children" });
  const nodeLayer = svg("g", { class: "graph-nodes" });
  picture.append(homeLayer, edgeLayer, childLayer, nodeLayer);

  const edgeEls = [];
  const nodeEls = new Map();

  // Household bonds
  if (showHouseholds) {
    for (const [a, b] of homes) {
      const p1 = pos.get(a), p2 = pos.get(b);
      const midX = (p1.x + p2.x) / 2, midY = (p1.y + p2.y) / 2;
      const outDx = midX - CX, outDy = midY - CY;
      const outLen = Math.hypot(outDx, outDy) || 1;
      const cx = midX + (outDx / outLen) * 34;
      const cy = midY + (outDy / outLen) * 34;
      const g = svg("g", { class: "home-bond", "data-a": a, "data-b": b });
      const d = `M${p1.x.toFixed(1)} ${p1.y.toFixed(1)} Q${cx.toFixed(1)} ${cy.toFixed(1)} ${p2.x.toFixed(1)} ${p2.y.toFixed(1)}`;
      const tagX = midX + (outDx / outLen) * 6;
      const tagY = midY + (outDy / outLen) * 6;
      g.append(
        svg("path", { class: "home-halo", d }),
        svg("path", { class: "home-line", d }),
        svg("text", { class: "home-tag", x: tagX.toFixed(1), y: tagY.toFixed(1), "text-anchor": "middle" }, "home"),
      );
      homeLayer.append(g);
      edgeEls.push({ el: g, from: a, to: b });
    }
  }

  // Tie edges
  for (const tie of ties) {
    if (Math.abs(tie.score)<(options.threshold||0) || (options.focus && ![tie.from,tie.to].includes(options.focus))) continue;
    if (tie.score > 0 && !showTrust) continue;
    if (tie.score < 0 && !showGrudges) continue;
    const p1 = pos.get(tie.from), p2 = pos.get(tie.to);
    const mutual = tieLookup.has(`${tie.to}\u001f${tie.from}`);
    const offset = (mutual ? 26 : 12) + (tie.derived && tie.score < 0 ? 22 : 0);
    const { d } = curvePath(p1, p2, offset, NODE_R + 3, NODE_R + 6);
    const positive = tie.score > 0;
    const strokeWidth = (1.3 + Math.min(5, Math.abs(tie.score)) * 0.35).toFixed(2);
    const path = svg("path", {
      class: positive ? "tie-edge trust" : "tie-edge grudge",
      d,
      "stroke-width": strokeWidth,
      "marker-end": positive ? "url(#arrow-trust)" : "url(#arrow-grudge)",
    });
    const title = svg("title", {}, tie.derived ? `${tie.from} → ${tie.to} · ${tie.why}` : `${tie.from} ${feelingLabel(tie.score)} ${tie.to} (${tie.score > 0 ? `+${tie.score}` : tie.score}): ${tie.why}`);
    path.append(title);
    edgeLayer.append(path);
    edgeEls.push({ el: path, from: tie.from, to: tie.to });
  }

  // Children satellites
  if (showHouseholds && children.length) {
    children.forEach((child, idx) => {
      const livingParents = (child.parents ?? []).filter((p) => alive.has(p));
      if (!livingParents.length) return;
      const avgX = livingParents.reduce((s, p) => s + pos.get(p).x, 0) / livingParents.length;
      const avgY = livingParents.reduce((s, p) => s + pos.get(p).y, 0) / livingParents.length;
      const dx = avgX - CX, dy = avgY - CY;
      const len = Math.hypot(dx, dy) || 1;
      const spread = (idx % 3 - 1) * 18;
      const cx = Math.max(46, Math.min(WIDTH - 46, avgX + (dx / len) * 60 + (-dy / len) * spread));
      const cy = Math.max(30, Math.min(HEIGHT - 34, avgY + (dy / len) * 60 + (dx / len) * spread));
      const g = svg("g", { class: "child-node" });
      for (const parent of livingParents) {
        const pp = pos.get(parent);
        g.append(svg("line", { class: "child-link", x1: pp.x.toFixed(1), y1: pp.y.toFixed(1), x2: cx.toFixed(1), y2: cy.toFixed(1) }));
      }
      g.append(
        svg("rect", { x: (cx - 5).toFixed(1), y: (cy - 5).toFixed(1), width: 10, height: 10, rx: 2, class: "child-dot" }),
        svg("text", { x: cx.toFixed(1), y: (cy + 18).toFixed(1), "text-anchor": "middle", class: "child-label" }, child.name),
      );
      childLayer.append(g);
    });
  }

  // Resident nodes
  for (const person of people) {
    const p = pos.get(person.name);
    const held = postsOf(person.name, town.law, town.realm);
    const g = svg("g", {
      class: held.length ? "person-node official" : "person-node",
      tabindex: "0",
      role: "button",
      "aria-label": `${person.name}, ${person.job}${held.length ? `, ${held.join(", ")}` : ""}. Click for biography.`,
    });

    if (held.length) {
      g.append(svg("circle", { class: "node-halo", cx: p.x.toFixed(1), cy: p.y.toFixed(1), r: NODE_R + 4.5 }));
    }
    g.append(
      svg("circle", { class: "node-circle", cx: p.x.toFixed(1), cy: p.y.toFixed(1), r: NODE_R }),
      svg("text", { class: "node-initials", x: p.x.toFixed(1), y: (p.y + 4.5).toFixed(1), "text-anchor": "middle" }, initialsOf(person.name, allNames)),
    );

    const cos = Math.cos(p.angle);
    const sin = Math.sin(p.angle);
    const labelDist = NODE_R + (held.length ? 16 : 12);
    const lx = p.x + cos * labelDist;
    const ly = p.y + sin * labelDist;
    const anchor = Math.abs(cos) < 0.25 ? "middle" : cos > 0 ? "start" : "end";
    const yAdjust = Math.abs(cos) < 0.25
      ? (sin < 0 ? (held.length ? -18 : -4) : 13)
      : (held.length ? -2 : 4);

    g.append(svg("text", { class: "node-name", x: lx.toFixed(1), y: (ly + yAdjust).toFixed(1), "text-anchor": anchor }, person.name));
    if (held.length) {
      g.append(svg("text", { class: "node-role", x: lx.toFixed(1), y: (ly + yAdjust + 14).toFixed(1), "text-anchor": anchor }, held[0]));
    }

    g.addEventListener("pointerenter", () => highlight(person.name));
    g.addEventListener("pointerleave", () => highlight(null));
    g.addEventListener("focus", () => highlight(person.name));
    g.addEventListener("blur", () => highlight(null));
    g.dataset.person = person.name;
    g.addEventListener("click", () => onSelectPerson?.(person.name));
    g.addEventListener("keydown", (event) => {
      if (event.key === "Enter" || event.key === " ") {
        event.preventDefault();
        onSelectPerson?.(person.name);
      }
    });

    nodeLayer.append(g);
    nodeEls.set(person.name, g);
  }

  // Readout strip below SVG
  const readout = document.createElement("div");
  readout.className = "graph-readout";

  function defaultReadout() {
    const trustCount = ties.filter((t) => t.score > 0).length;
    const grudgeCount = ties.filter((t) => t.score < 0).length;
    const bits = [];
    if (homes.length) bits.push(`${homes.length} shared ${homes.length === 1 ? "home" : "homes"}`);
    if (children.length) bits.push(`${children.length} ${children.length === 1 ? "child" : "children"}`);
    bits.push(`${labels[0]} · ${trustCount}`);
    bits.push(`${labels[1]} · ${grudgeCount}`);
    readout.replaceChildren();
    const summary = document.createElement("p");
    summary.className = "meta-item";
    summary.textContent = `${bits.join(" · ")}. Hover any resident to inspect ties, or click to open their biography.`;
    readout.append(summary);
  }

  function highlight(name) {
    if (!name) {
      for (const edge of edgeEls) edge.el.classList.remove("dim", "active");
      for (const el of nodeEls.values()) el.classList.remove("dim", "active");
      defaultReadout();
      return;
    }

    const connected = new Set([name]);
    for (const edge of edgeEls) {
      const match = edge.from === name || edge.to === name;
      edge.el.classList.toggle("dim", !match);
      edge.el.classList.toggle("active", match);
      if (match) {
        connected.add(edge.from);
        connected.add(edge.to);
      }
    }
    for (const [other, el] of nodeEls.entries()) {
      el.classList.toggle("dim", !connected.has(other));
      el.classList.toggle("active", other === name);
    }

    readout.replaceChildren();
    const person = people.find((p) => p.name === name);
    const held = postsOf(name, town.law, town.realm);
    const title = document.createElement("p");
    title.className = "readout-title";
    title.textContent = `${name} (${person.job}${held.length ? `, ${held.join(", ")}` : ""}${person.partner && alive.has(person.partner) ? ` · shares a home with ${person.partner}` : ""})`;
    readout.append(title);

    const related = ties.filter((t) => t.from === name || t.to === name);
    if (!related.length) {
      const none = document.createElement("p");
      none.className = "meta-item";
      none.textContent = "No recorded feelings toward or from living residents yet.";
      readout.append(none);
      return;
    }
    const list = document.createElement("ul");
    list.className = "readout-ties";
    for (const t of related) {
      const li = document.createElement("li");
      li.className = t.score > 0 ? "tie-pos" : "tie-neg";
      const score = t.score > 0 ? `+${t.score}` : String(t.score);
      li.textContent = t.derived ? `${t.from} → ${t.to} · ${t.why}` : `${t.from} -> ${t.to} (${score}): ${t.why}`;
      list.append(li);
    }
    readout.append(list);
  }

  defaultReadout();
  container.append(picture, readout);
  return container;
}
