// Observer-only views. Never pass another resident's account back into a prompt.
function el(tag, text = "", cls = "") {
  const node = document.createElement(tag);
  node.textContent = text;
  node.className = cls;
  return node;
}

function button(label, click) {
  const node = el("button", label, "day-link");
  node.type = "button";
  node.addEventListener("click", click);
  return node;
}

function panel(parent, title, open = false) {
  const box = el("details", "", "psy-panel");
  box.open = open;
  box.append(el("summary", title));
  parent.append(box);
  return box;
}

function meters(parent, values, original = {}) {
  const grid = el("div", "", "psy-grid");
  for (const [key, value] of Object.entries(values)) {
    if (typeof value !== "number" || key === "contact") continue;
    const delta = value - (original[key] ?? value);
    const line = el("label", key + " ");
    const meter = el("meter");
    meter.max = 100;
    meter.value = value;
    line.append(el("strong", value + (delta ? " (" + (delta > 0 ? "+" : "") + delta + ")" : "")), meter);
    grid.append(line);
  }
  parent.append(grid);
}

function trend(container, timeline, jump) {
  const pick = el("select", "", "select");
  pick.setAttribute("aria-label", "History measure");
  const graph = el("div", "", "psy-graph");
  const caption = el("small");
  const last = timeline.at(-1);
  if (!last) return;
  for (const category of ["emotions", "traits", "skills", "needs"]) {
    for (const key of Object.keys(last[category])) {
      pick.add(new Option(category + " / " + key, category + "|" + key));
    }
  }
  function draw() {
    const [category, key] = pick.value.split("|");
    const values = timeline.map(t => t[category][key] ?? 0);
    const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
    svg.setAttribute("viewBox", "0 0 500 110");
    const path = document.createElementNS(svg.namespaceURI, "polyline");
    path.setAttribute("points", values.map((n,i) => (i * 496 / Math.max(1,values.length-1) + 2) + "," + (104-n)).join(" "));
    path.setAttribute("fill", "none");
    path.setAttribute("stroke", "currentColor");
    path.setAttribute("stroke-width", "2");
    svg.append(path);
    timeline.forEach((sample,i)=>{
      const events=(sample.memories||[]).filter(e=>e.weight>=70||["death","birth","betrayal","theft"].includes(e.kind));
      if (!events.length && i!==values.length-1) return;
      const dot=document.createElementNS(svg.namespaceURI,"circle");
      dot.setAttribute("cx",i*496/Math.max(1,values.length-1)+2);
      dot.setAttribute("cy",104-values[i]);
      dot.setAttribute("r","3");
      dot.setAttribute("fill","var(--warn)");
      const title=document.createElementNS(svg.namespaceURI,"title");
      title.textContent="Day "+sample.day+" · "+values[i]+" "+events.map(e=>e.text).join(" / ");
      dot.append(title);
      dot.onclick=()=>jump(sample.day);
      svg.append(dot);
    });
    graph.replaceChildren(svg);
    caption.textContent = "Day " + timeline[0].day + " · " + values[0] + " → Day " + last.day + " · " + values.at(-1)
      + "   /   Range " + Math.min(...values) + "–" + Math.max(...values);
  }
  pick.onchange = draw;
  container.append(pick, graph, caption);
  draw();
}

function list(parent, rows, placeholder, render) {
  const filter = el("input", "", "select");
  filter.type = "search";
  filter.placeholder = placeholder;
  filter.setAttribute("aria-label", placeholder);
  const output = el("div");
  let limit = 20;
  function show() {
    const matches = rows.filter(r => JSON.stringify(r).toLowerCase().includes(filter.value.toLowerCase()));
    output.replaceChildren(el("small", matches.length + " records"), ...matches.slice(0, limit).map(render));
    if (matches.length > limit) output.append(button("Show more", () => { limit += 20; show(); }));
  }
  filter.oninput = () => { limit = 20; show(); };
  parent.append(filter, output);
  show();
}

function describe(obj) {
  return Object.entries(obj).map(([k,v]) => k + " · " + (Array.isArray(v) ? v.join(", ") : v)).join("   /   ") || "None yet";
}

export function renderMind(body, data, tab, openBio, jump) {
  const x = data.psychology;
  if (!x) {
    body.append(el("p", "No recorded inner life yet. These records begin with the first completed day on the updated simulation."));
    return;
  }
  const { mind:m, community:s, peers, timeline } = x;
  const row = (day, text) => {
    const p = el("p", "", "psy-row");
    p.append(button("Day " + day, () => jump(day)), document.createTextNode("  " + text));
    return p;
  };
  const lead = el("div", "", "psy-lead");
  body.append(lead);
  const events = timeline.flatMap(t => t.history).reverse();
  const memories = timeline.flatMap(t => t.memories).reverse();
  const live = new Map(m.memories.map(e => [e.id,e]));
  if (tab === "mind") {
    const [emotion, intensity] = Object.entries(m.emotions).sort((a,b) => b[1]-a[1])[0];
    lead.append(el("small", "PRIVATE   /   DAY " + timeline.at(-1)?.day),
      el("h3", emotion + "  ·  " + intensity + "/100"),
      el("div", m.concerns[emotion] || ""), el("div", m.plans.at(-1)?.plan || "No plan recorded"));
    const box = panel(body, "Emotions and history", true);
    trend(box, timeline, jump);
    meters(box, m.emotions);
    const recall = panel(body, "Memory and life timeline", true);
    list(recall, memories, "Find a person, day or experience", e => {
      const current = live.get(e.id);
      const item = row(e.day, e.text);
      item.append(el("small", e.kind + " · " + e.source + " · importance " + e.weight + " · " + describe(e.emotions ?? {}) +
          (current ? " · recalled on " + current.recalled + " days" : " · archived")));
      return item;
    });
    for (const [title, key] of [["Needs met","needs"],["Personality · change from birth or arrival","traits"],
      ["Values","values"],["Political attitudes","politics"],["Skills","skills"]]) {
      meters(panel(body, title), m[key], key === "traits" ? m.innate : {});
    }
    const beliefs = panel(body, "Beliefs and evidence");
    for (const b of m.beliefs.slice().reverse()) {
      beliefs.append(row(b.day, b.text + " · " + b.mode + " via " + b.source + " · confidence " + b.confidence +
        "% · " + b.support.length + " matching accounts · " + b.alternatives.length + " other accounts"));
    }
    const truth = panel(beliefs, "Observer only · theft records");
    list(truth, x.facts, "Search the factual record", f => row(f.day, f.text));
    return;
  }
  if (tab === "choices") {
    lead.append(el("small", "CURRENT PRIORITIES"), el("h3", m.goals[0]?.title || "No active goal"),
      el("div", m.goals[0]?.motive || "Preferred food reserve · " + m.reserve));
    const goals = panel(body, "Goals and plans", true);
    m.goals.forEach(g => goals.append(row(g.day, g.title + " · " + g.progress + "% · priority " + g.priority +
      " · due day " + g.due + " · " + g.motive)));
    list(goals,timeline.map(t=>t.plan).filter(Boolean).reverse(),"Search nightly reflections",r =>
      row(r.day, r.reflection + " → " + r.plan));
    const choices = panel(body, "Decisions and consequences", true);
    list(choices, events, "Search actions or outcomes", r => {
      const item = el("details", "", "psy-row");
      item.append(el("summary", "Day " + r.day + " · " + r.action), row(r.day, (r.inferred ? "Causation uncertain · " : "") + r.outcome));
      if (r.forecast) item.append(el("p", r.forecast.reason + " · predicted " + r.forecast.chance +
          "% · " + (r.success ? "succeeded" : "missed") + (r.health == null ? "" : " · health change " + r.health + " · recommendation " + (r.forecast.suggested || "none"))));
      if (r.give) item.append(el("p", "Offered " + describe(r.give) + " · requested " + describe(r.receive)));
      if (r.forecast) item.append(el("small", "Prediction error · " + r.error + " percentage points"));
      const linked = events.filter(e => e !== r && ((r.contract && r.contract === e.contract) || (r.chain && r.chain === e.chain)));
      if (r.chain && x.observer_links?.[r.chain]) {
        const evidence = panel(item, "Observer only · incident and follow-up");
        for (const event of x.observer_links[r.chain]) {
          const step=row(event.day, (event.inferred ? "Possible connection only · " : "") + event.outcome);
          step.classList.add(event.inferred?"inferred":"confirmed");
          evidence.append(step);
        }
      }
      if (linked.length) {
        const links = panel(item, "Related events · " + linked.length);
        links.addEventListener("toggle", () => {
          if (links.open && links.childElementCount === 1) {
            list(links, linked, "Filter linked events", e => row(e.day, (e.inferred ? "Causation uncertain · " : "") + e.outcome));
          }
        });
      }
      if (r.target && r.target !== "Common store") item.append(button("View " + r.target, () => openBio(r.target)));
      return item;
    });
    const lessons = panel(body, "Lessons and strategy results");
    for (const l of m.lessons.slice().reverse()) lessons.append(row(l.day, l.text + " · " + l.source));
    for (const [name, stat] of Object.entries(m.strategies)) lessons.append(el("p", name + " · " + stat.wins + " of " + stat.attempts + " succeeded"));
    for (const [name, fact] of Object.entries(m.knowledge ?? {})) lessons.append(el("p",
      name + " · average yield " + (fact.total / fact.count).toFixed(1) + " across " + fact.count + " days"));
    const debts = panel(body, "Contracts");
    for (const c of s.contracts.filter(c => [c.by,c.to].includes(data.name))) debts.append(row(c.day,
      c.by + " → " + c.to + " · " + (c.pay ? (c.item === "shelter" ? "build a shelter" : "heal") : c.left + "/" + c.amount + " " + c.item) + " · due " + c.due + " · " + c.status));
    return;
  }
  lead.append(el("small", "AFFILIATION"), el("h3", m.faction || "Independent"), el("div", describe(s.resources)));
  const network = panel(body, "Relationships and reputation", true);
  const names = new Set([...Object.keys(m.bonds), ...Object.keys(peers), ...Object.keys(m.reputation)]);
  names.delete(data.name);
  for (const n of names) {
    const b = m.bonds[n];
    const title = [n, b?.mentor && "mentor", b?.former && "former partner", n === data.person.partner && "partner",
      b?.affection >= 60 && "close", b?.resentment >= 50 && "resentful"].filter(Boolean).join(" · ");
    const pair = panel(network, title);
    pair.append(button("Open biography", () => openBio(n)));
    for (const [label, scores] of [[data.name + " → " + n, b], [n + " → " + data.name, peers[n]?.opinion],
      ["How " + n + " rates " + data.name, peers[n]?.reputation], ["How " + data.name + " rates " + n, m.reputation[n]]]) {
      if (scores) { pair.append(el("h4", label)); meters(pair, scores); }
    }
  }
  const mood = panel(body, "Town wellbeing");
  const all = Object.values(peers);
  if (all.length) meters(mood, Object.fromEntries(Object.keys(m.emotions).map(k =>
    [k, Math.round(all.reduce((n,p) => n + p.mood[k],0) / all.length)])));
  const roots = panel(body, "Family and legacy");
  const ancestry = (who, parent, path = new Set()) => {
    const branch = el("li");
    if (peers[who] || timeline.some(t => t.memories.some(e => e.kind === "death" && e.subject === who))) {
      branch.append(button(who, () => openBio(who)));
    } else branch.append(el("span", who));
    parent.append(branch);
    if (path.has(who) || !Object.hasOwn(x.lineage,who)) return;
    const family = el("ul");
    branch.append(family);
    for (const n of x.lineage[who]) ancestry(n, family, new Set([...path,who]));
  };
  const tree = el("ul","","psy-tree");
  ancestry(data.name,tree);
  roots.append(el("h4","Parents and ancestors"),tree, el("h4","Children and descendants"));
  const family = new Set([data.name]);
  for (const [child, parents] of Object.entries(x.lineage)) {
    if (parents.some(n => family.has(n))) {
      family.add(child);
      roots.append(el("p",parents.join(" + ") + " → " + child));
    }
  }
  if(family.size===1) roots.append(el("p","No descendants recorded."));
  roots.append(el("h4","Traditions and discoveries"));
  for (const [name,c] of Object.entries(s.customs)) roots.append(row(c.since, name + " · founded by " + c.founder + " · " + c.followers.join(", ")));
  for (const [name,d] of Object.entries(s.discoveries)) roots.append(row(d.day, d.by + " discovered " + name));
  const groups = panel(body, "Politics, land and public works", true);
  for (const [label,key] of [["Factions","movements"], ["Pacts","alliances"], ["Plots acquired on day","land"],
    ["Projects · durability","projects"], ["Bank balances","treasury"]]) groups.append(el("h4", label), el("p", describe(s[key])));
}
