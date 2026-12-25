import { lineChart, niceTop } from "/chart.js";
import { relationshipGraph } from "/graph.js";

const years = (days) => Math.floor(days / 10); // DAYS_PER_YEAR in town/world.py
const POLL_MS = 1500;
const ELECTION_EVERY = 30, FULL_HEALTH = 10, WEAK = 3, MID_HEALTH = 6;
const ITEMS = ["food", "timber", "herbs", "tools", "coins"];
const ITEM_LABELS = { food: "Food", timber: "Timber", herbs: "Herbs", tools: "Tools", coins: "Coins" };
const PHASES = ["Morning", "Meeting", "Work", "Night", "Diary"];
const NON_PEOPLE = new Set(["Clerk", "Notice board", "Town"]);

const KINDS = { // kind: [label, look, is it a main event?]
  weather: ["Weather", "news", true], arrival: ["Arrival", "news", true], notice: ["Your announcement", "news", true],
  warning: ["Warning", "alarm", true], illness: ["Illness", "alarm", true], death: ["Death", "alarm", true], law: ["New law", "law", true],
  result: ["Result", "news", true], count: ["Vote count", "news", true], clerk: ["Opens the meeting", "news", false],
  proposal: ["Proposes a law", "", false], speech: ["Speaks", "", false], trade: ["Trade", "news", false],
  refusal: ["Trade refused", "news", false], work: ["The day's work", "news", true],
  secret: ["Secret decision", "private", true], vote: ["Secret vote", "private", false],
  thought: ["Private thought", "private", false], thinking: ["Thinking", "private", false], diary: ["Diary", "private", false],
  election_call: ["Election called", "news", true], election: ["Election result", "law", true],
  rally: ["Rally", "alarm", true], ruling: ["Clerk's ruling", "news", true], recall: ["Vote on those in power", "law", true],
  day_off: ["Day off", "news", true], night_market: ["Night market", "news", true], supper: ["Around the fire", "news", true], stall: ["Puts out a stall", "news", true], dice: ["Plays dice", "news", true], sudden: ["Sudden event", "news", true], order: ["Work orders", "news", true], needs: ["Urgent needs", "news", true], excused: ["Needs to eat first", "news", true], defiance: ["Refuses an order", "alarm", true],
  serving: ["Shares out scarce food", "news", true], chronicle: ["Official town record", "news", true],
  food_count: ["Food count", "news", true], merchant: ["The merchant", "news", true], deal: ["Deals with the merchant", "news", false],
  theft: ["Theft", "alarm", true], truth: ["The truth", "private", true], accusation: ["Accusation", "alarm", true],
  trial: ["Trial", "alarm", true], verdict: ["Verdict", "law", true], whisper: ["Whisper", "private", true],
  feeling: ["Change of heart", "private", false], evening: ["Evening together", "private", true], home: ["New home", "law", true],
  birth: ["Birth", "law", true], pledge: ["Agreement", "news", true], project: ["Public works", "news", true], built: ["Building finished", "news", true], fire: ["Cooking fire", "news", false], tax: ["Town tax", "news", false], royal_pay: ["The crown's pay", "news", true], appeal: ["Appeal to the town", "news", true],
  guests: ["Guests from another town", "news", true], guest_talk: ["A delegate speaks", "news", false], threat: ["Threat of war", "alarm", true], raid: ["Raid", "alarm", true], peace: ["Peace", "law", true],
  alliance: ["Civic life", "news", true], culture: ["Tradition", "news", true],
  agents_file: ["Edits their AGENTS.md", "private", true], trouble: ["Small problem", "private", false],
};

const STATES = {
  starting: "Waking the town", running: "Running", paused: "Paused", waiting: "Waiting for the model", resting: "Resting",
  finished: "Finished", stopped: "Stopped", broken: "Stopped by a bug",
};
const METHODS = { majority: "More than half must say yes", everyone: "Every person must say yes" };
const POSTS = {
  work_chief: "gives work orders",
  storekeeper: "decides who buys food first in a shortage, and trades for the store",
  secretary: "writes the town record",
};
const COUNTED = {
  death: ["death", "deaths"], law: ["new law", "new laws"], election: ["election", "elections"],
  recall: ["vote on those in power", "votes on those in power"], arrival: ["arrival", "arrivals"],
  verdict: ["trial", "trials"], home: ["new home", "new homes"], birth: ["birth", "births"],
};

const $ = (id) => document.getElementById(id);

function readPref(key, fallback) {
  try { return localStorage.getItem(key) ?? fallback; } catch { return fallback; }
}

function savePref(key, value) {
  try { localStorage.setItem(key, value); } catch { /* storage disabled */ }
}

const view = {
  day: null, live: true, lastDay: 0, past: 0, lastEvent: 0, firstEvent: 0,
  newsVersion: null, seen: null, away: true, paused: false,
  history: [], townKey: null, townData: null, openFiles: new Set(),
  phase: -1, eventCount: 0, unread: 0,
  personFilter: "", daySpeakers: new Set(),
  peopleView: readPref("town-people-view", "ledger") === "cards" ? "cards" : "ledger",
  chartNodes: [],
  roster: [],
  bioData: null,
  bioTab: "overview",
  bioReturnFocus: null,
};

function make(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = text;
  return node;
}

async function get(path) {
  const answer = await fetch(path);
  if (!answer.ok) throw new Error((await answer.json()).error);
  return answer.json();
}

async function post(path, body) {
  const answer = await fetch(path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  if (!answer.ok) throw new Error((await answer.json()).error);
}

// --- feed phases, filtering, and rendering ---

function phaseFor(kind, current) {
  let next = Math.max(0, current);
  if (kind === "food_count" || kind === "clerk") next = Math.max(next, 1);
  else if (["deal", "order", "thought", "trade", "refusal", "theft", "defiance"].includes(kind)) next = Math.max(next, 2);
  else if (kind === "serving" || kind === "work" || kind === "night_market" || kind === "supper") next = Math.max(next, 3);
  else if (["chronicle", "feeling", "diary", "agents_file", "evening", "home", "birth"].includes(kind)) next = Math.max(next, 4);
  return next;
}

function shortTime(iso) {
  if (!iso || typeof iso !== "string") return "";
  const part = iso.split("T")[1];
  return part ? part.slice(0, 8) : "";
}

function voteText(event) {
  if (event.kind !== "vote") return event.text;
  const votes = Array.isArray(event.data) ? event.data.map((yes, i) => `plan ${i + 1} ${yes ? "yes" : "no"}`).join(", ") : event.data;
  return `${votes}\n${event.text}`;
}

function participantsOf(event) {
  const names = new Set();
  if (event.speaker) names.add(event.speaker);
  if (event.kind === "whisper" && typeof event.data === "string") names.add(event.data);
  if (event.kind === "feeling" && typeof event.data === "string") names.add(event.data);
  if ((event.kind === "accusation" || event.kind === "verdict") && Array.isArray(event.data) && event.data[0]) names.add(event.data[0]);
  if (event.kind === "dice" && Array.isArray(event.data?.players)) event.data.players.forEach((n) => names.add(n));
  if (event.kind === "evening" && Array.isArray(event.data)) event.data.forEach((n) => names.add(n));
  if (event.kind === "rally" && Array.isArray(event.data)) event.data.forEach((n) => names.add(n));
  if (event.kind === "order" && event.data && typeof event.data === "object") Object.keys(event.data).forEach((n) => names.add(n));
  if (event.kind === "serving" && Array.isArray(event.data)) event.data.forEach((n) => names.add(n));
  return names;
}

function eventRow(event, phase) {
  const [label, look] = KINDS[event.kind] ?? [event.kind, ""];
  const row = make("li", look ? `event ${look}` : "event");
  row.dataset.kind = event.kind;
  row.dataset.private = event.private ? "1" : "";
  row.dataset.phase = String(phase);
  const people = participantsOf(event);
  row.dataset.people = [...people].join("\u001f");

  const head = make("div", "event-head");
  const meta = make("div", "event-meta");
  if (!NON_PEOPLE.has(event.speaker)) {
    const speakerBtn = make("button", "speaker-btn", event.speaker);
    speakerBtn.type = "button";
    speakerBtn.title = `Filter feed to ${event.speaker}`;
    speakerBtn.addEventListener("click", () => {
      setPersonFilter(view.personFilter === event.speaker ? "" : event.speaker);
    });
    meta.append(speakerBtn);
  } else {
    meta.append(make("span", "speaker-static", event.speaker));
  }

  const tagText = !event.private ? label : event.kind === "whisper" ? `${label} · only they and you know` : `${label} · only you see this`;
  meta.append(make("span", "tag", tagText));
  head.append(meta);
  const at = shortTime(event.at);
  if (at) head.append(make("span", "event-time", at));
  row.append(head, make("p", "", voteText(event)));
  return row;
}

function syncPersonOptions(livingNames = []) {
  const select = $("person-filter");
  const all = new Set([...livingNames, ...view.daySpeakers]);
  NON_PEOPLE.forEach((n) => all.delete(n));
  const sorted = [...all].sort((a, b) => a.localeCompare(b));
  const current = view.personFilter;
  const existing = [...select.options].slice(1).map((o) => o.value);
  if (existing.length === sorted.length && existing.every((v, i) => v === sorted[i])) {
    select.value = current;
    return;
  }
  select.replaceChildren(make("option", "", "All voices"));
  select.options[0].value = "";
  for (const name of sorted) {
    const opt = make("option", "", name);
    opt.value = name;
    select.append(opt);
  }
  if (current && !sorted.includes(current)) {
    const opt = make("option", "", current);
    opt.value = current;
    select.append(opt);
  }
  select.value = current;
}

function setPersonFilter(name, scrollToFeed = false) {
  view.personFilter = name;
  $("person-filter").value = name;
  $("clear-person").hidden = !name;
  applyFilter();
  if (view.townData) renderPeople(view.townData);
  if (scrollToFeed) $("feed-title").scrollIntoView({ behavior: "smooth", block: "start" });
}

function applyFilter() {
  const show = document.querySelector("input[name=show]:checked").value;
  const person = view.personFilter;
  const visibleByPhase = new Set();
  let visibleCount = 0;

  for (const row of $("feed").children) {
    if (row.classList.contains("phase-divider")) continue;
    const hideKind = (show === "public" && row.dataset.private === "1") || (show === "main" && !KINDS[row.dataset.kind]?.[2]);
    const people = row.dataset.people ? row.dataset.people.split("\u001f") : [];
    const hidePerson = Boolean(person) && !people.includes(person);
    row.hidden = hideKind || hidePerson;
    if (!row.hidden) {
      visibleCount += 1;
      visibleByPhase.add(row.dataset.phase);
    }
  }

  for (const row of $("feed").children) {
    if (row.classList.contains("phase-divider")) {
      row.hidden = !visibleByPhase.has(row.dataset.phase);
    }
  }

  $("feed-empty").hidden = view.eventCount === 0 || visibleCount > 0;
  updateFeedMeta(visibleCount);
}

function updateFeedMeta(visibleCount) {
  const parts = [];
  if (view.phase >= 0) parts.push(PHASES[view.phase]);
  if (view.eventCount === 0) parts.push("No entries yet");
  else if (visibleCount !== view.eventCount) parts.push(`${visibleCount} of ${view.eventCount} entries`);
  else parts.push(`${view.eventCount} ${view.eventCount === 1 ? "entry" : "entries"}`);
  if (view.personFilter) parts.push(`Filtered: ${view.personFilter}`);
  $("feed-meta").textContent = parts.join(" · ");
}

function updateJumpBar() {
  const bar = $("jump-latest");
  if (!view.unread) {
    bar.hidden = true;
    return;
  }
  bar.textContent = `${view.unread} new ${view.unread === 1 ? "entry" : "entries"} below · Jump to latest`;
  bar.hidden = false;
}

function addEvents(events) {
  const feed = $("feed");
  const wasEmpty = view.eventCount === 0;
  const following = wasEmpty || feed.scrollHeight - feed.scrollTop - feed.clientHeight < 80;
  let added = 0;

  for (const event of events) {
    const nextPhase = phaseFor(event.kind, view.phase);
    if (nextPhase !== view.phase) {
      view.phase = nextPhase;
      const divider = make("li", "phase-divider", PHASES[nextPhase]);
      divider.dataset.phase = String(nextPhase);
      feed.append(divider);
    }
    feed.append(eventRow(event, view.phase));
    if (event.speaker && !NON_PEOPLE.has(event.speaker)) view.daySpeakers.add(event.speaker);
    if (event.kind === "warning") {
      const box = make("div", "danger");
      const [name, ...rest] = event.text.replace("Warning: ", "").split(" could die");
      box.append(make("strong", "", name), ` could die${rest.join(" could die")}`);
      $("dangers").append(box);
    }
    view.lastEvent = event.id;
    view.eventCount += 1;
    added += 1;
  }

  $("dangers").hidden = !$("dangers").children.length;
  if (added) {
    syncPersonOptions(view.townData ? view.townData.people.map((p) => p.name) : []);
  }
  applyFilter();

  if (following && view.live) {
    feed.scrollTop = feed.scrollHeight;
    view.unread = 0;
  } else if (added && view.live) {
    view.unread += added;
  }
  updateJumpBar();
}

// --- townspeople: ledger and cards ---

function postsOf(name, law, realm = view.townData?.realm) {
  const held = Object.values(law.posts ?? {}).filter(([who]) => who === name).map(([, title]) => title);
  if (realm) {
    if (realm.council.includes(name)) held.unshift("Councillor");
    if (realm.queen === name) held.unshift("Queen");
    if (realm.king === name) held.unshift("King");
  } else if (law.leader === name) held.unshift("Leader");
  if (law.method === "council" && law.council.includes(name)) held.unshift(`Member of ${law.council_name}`);
  return held;
}

function feelingWord(score) {
  return score >= 3 ? "Trusts deeply" : score >= 1 ? "Likes" : score === 0 ? "Unsure about" : score >= -2 ? "Distrusts" : "Resents";
}

function shortTieWord(score) {
  return score >= 3 ? "Trusts" : score >= 1 ? "Likes" : score <= -3 ? "Resents" : score <= -1 ? "Distrusts" : "Unsure of";
}

function tiesSummary(person) {
  const entries = Object.entries(person.ties ?? {})
    .filter(([, [score]]) => score !== 0)
    .sort((a, b) => Math.abs(b[1][0]) - Math.abs(a[1][0]))
    .slice(0, 3);
  return entries.map(([name, [score]]) => `${shortTieWord(score)} ${name}`).join(" · ");
}

function secretsOf(person) {
  const ties = Object.entries(person.ties ?? {}).map(([name, [score, why]]) => `${feelingWord(score)} ${name}: ${why}`);
  return [...ties, ...(person.notes ?? [])];
}

function healthClass(health) {
  return health <= WEAK ? "low" : health <= MID_HEALTH ? "mid" : "";
}

function fuelAround(person, town) {
  const around = (town.fires ?? []).find((f) => f.members.includes(person.name))?.members ?? [person.name];
  return town.people.filter((q) => around.includes(q.name)).reduce((sum, q) => sum + (q.items.timber ?? 0), 0);
}

function riskNote(person, town) {
  const weather = town.weather;
  const flags = [];
  if (person.health <= WEAK) flags.push("Weak");
  if (person.ill) flags.push(person.ill === "plague" ? "Plague" : "Fever");
  if (fuelAround(person, town) < 2) flags.push("No fuel to cook");
  if ((person.items.food ?? 0) < 2) flags.push("Low food");
  if (!person.shelter && (weather === "storm" || weather === "frost")) flags.push("Exposed");
  return flags.join(" · ");
}

function personSubline(person, town) {
  const age = person.start_age === undefined ? "" : `, age ${person.start_age + years(town.day - person.arrived)}`;
  const parts = [`${person.job.slice(0,1).toUpperCase()}${person.job.slice(1)}${age}`, person.arrived ? `arrived day ${person.arrived}` : "founder"];
  if (person.partner && town.people.some((p) => p.name === person.partner)) parts.push(`home with ${person.partner}`);
  const children = (town.children ?? []).filter((c) => c.parents.includes(person.name));
  if (children.length) parts.push(`children: ${children.map((c) => `${c.name} (${years(town.day - c.born)})`).join(", ")}`);
  if (person.mood) parts.push(person.mood);
  if (person.faction) parts.push(person.faction);
  return parts.join(" · ");
}

function detailContent(person) {
  const grid = make("div", "detail-grid");

  const rulesBlock = make("div", "detail-block");
  rulesBlock.append(make("h4", "", "Their AGENTS.md"));
  const rules = make("ol", "instructions");
  rules.append(...person.instructions.map((line) => make("li", "", line)));
  rulesBlock.append(rules);
  grid.append(rulesBlock);

  const secrets = secretsOf(person);
  const secretsBlock = make("div", "detail-block");
  secretsBlock.append(make("h4", "", "Feelings and private notes"));
  if (secrets.length) {
    const list = make("ul", "secret-list");
    list.append(...secrets.map((line) => make("li", "", line)));
    secretsBlock.append(list);
  } else {
    secretsBlock.append(make("p", "meta-item", "No private ties or notes yet."));
  }
  grid.append(secretsBlock);
  return grid;
}

function renderLedger(town) {
  const wrap = make("div", "ledger-wrap");
  const table = make("table", "ledger");
  const thead = make("thead");
  const headRow = make("tr");
  for (const [label, left] of [
    ["Townsperson", true], ["Health", false], ["Shelter", false],
    ["Food", false], ["Timber", false], ["Herbs", false], ["Tools", false], ["Coins", false],
    ["Actions", false],
  ]) {
    const th = make("th", left ? "col-left" : "", label);
    th.scope = "col";
    headRow.append(th);
  }
  thead.append(headRow);
  const tbody = make("tbody");

  for (const person of town.people) {
    const row = make("tr", "ledger-row");
    const nameTd = make("td", "col-left");
    const cell = make("div", "person-cell");
    const line = make("div", "person-name-line");
    const nameBtn = make("button", "person-link", person.name);
    nameBtn.type = "button";
    nameBtn.title = `Open ${person.name}'s biography`;
    nameBtn.addEventListener("click", () => openBio(person.name));
    line.append(nameBtn);
    const held = postsOf(person.name, town.law);
    if (held.length) line.append(make("span", "office-label", held.join(", ")));
    const risk = riskNote(person, town);
    if (risk) line.append(make("span", "risk-flag", risk));
    cell.append(line, make("span", "person-sub", personSubline(person, town)));
    const ties = tiesSummary(person);
    if (ties) cell.append(make("span", "ties-preview", ties));
    nameTd.append(cell);
    row.append(nameTd);

    const healthTd = make("td");
    const hWrap = make("div", "health-cell");
    const meter = make("span", `meter ${healthClass(person.health)}`.trim());
    const fill = make("span");
    fill.style.width = `${(person.health / FULL_HEALTH) * 100}%`;
    meter.append(fill);
    hWrap.append(make("span", person.health <= WEAK ? "warn-text" : "num-main", `${person.health}/${FULL_HEALTH}`), meter);
    healthTd.append(hWrap);
    row.append(healthTd);

    const shelterTd = make("td", !person.shelter && (town.weather === "storm" || town.weather === "frost") ? "warn-text" : "muted",
      person.shelter ? "Yes" : "No");
    row.append(shelterTd);

    for (const item of ITEMS) {
      const td = make("td");
      const now = person.items[item] ?? 0;
      const start = person.start_items[item] ?? 0;
      const diff = now - start;
      const num = make("span", item === "food" && now < 2 ? "warn-text" : "num-main", String(now));
      td.append(num);
      if (diff !== 0) {
        td.append(make("span", `num-delta ${diff > 0 ? "up" : "down"}`, diff > 0 ? `+${diff}` : String(diff)));
      }
      row.append(td);
    }

    const actionsTd = make("td");
    const actions = make("div", "row-actions");
    const openKey = `ledger:${person.name}`;
    const isOpen = view.openFiles.has(openKey);

    const detailBtn = make("button", "btn-xs", isOpen ? "Hide" : "Details");
    detailBtn.type = "button";
    detailBtn.dataset.name = openKey;
    detailBtn.setAttribute("aria-expanded", String(isOpen));
    detailBtn.addEventListener("click", () => {
      if (view.openFiles.has(openKey)) view.openFiles.delete(openKey);
      else view.openFiles.add(openKey);
      renderPeople(town);
      document.querySelector(`button[data-name="${CSS.escape(openKey)}"]`)?.focus({ preventScroll: true });
    });

    const filterBtn = make("button", view.personFilter === person.name ? "btn-xs active" : "btn-xs", "Feed");
    filterBtn.type = "button";
    filterBtn.title = `Filter today's feed to ${person.name}`;
    filterBtn.addEventListener("click", () => {
      setPersonFilter(view.personFilter === person.name ? "" : person.name, true);
    });

    actions.append(detailBtn, filterBtn);
    actionsTd.append(actions);
    row.append(actionsTd);
    tbody.append(row);

    if (isOpen) {
      const detailTr = make("tr", "detail-row");
      const detailTd = make("td");
      detailTd.colSpan = 9;
      detailTd.append(detailContent(person));
      detailTr.append(detailTd);
      tbody.append(detailTr);
    }
  }

  const storeTr = make("tr", "store-row");
  const storeName = make("td", "col-left");
  const storeCell = make("div", "person-cell");
  storeCell.append(make("span", "person-name", "Common store"),
    make("span", "person-sub", `Shared by the town · Fields improved ${town.fields} of 3 times`));
  storeName.append(storeCell);
  storeTr.append(storeName, make("td", "muted", ""), make("td", "muted", ""));
  for (const item of ITEMS) {
    storeTr.append(make("td", "num-main", String(town.store[item] ?? 0)));
  }
  storeTr.append(make("td"));
  tbody.append(storeTr);

  table.append(thead, tbody);
  wrap.append(table);
  return wrap;
}

function foldout(title, key, lines, tag, className) {
  const box = make("details");
  const opener = make("summary", "", title);
  const list = make(tag, className);
  box.open = view.openFiles.has(key);
  box.addEventListener("toggle", () => view.openFiles[box.open ? "add" : "delete"](key));
  list.append(...lines.map((line) => make("li", "", line)));
  opener.dataset.name = key;
  box.append(opener, list);
  return box;
}

function renderCards(town) {
  const grid = make("div", "people-cards");
  for (const person of town.people) {
    const card = make("article", "person-card");
    const head = make("div", "person-card-head");
    const left = make("div");
    const nameLine = make("div", "person-name-line");
    const nameBtn = make("button", "person-link", person.name);
    nameBtn.type = "button";
    nameBtn.title = `Open ${person.name}'s biography`;
    nameBtn.addEventListener("click", () => openBio(person.name));
    nameLine.append(nameBtn);
    const held = postsOf(person.name, town.law);
    if (held.length) nameLine.append(make("span", "office-label", held.join(", ")));
    const risk = riskNote(person, town);
    if (risk) nameLine.append(make("span", "risk-flag", risk));
    left.append(nameLine, make("p", "person-sub", `${personSubline(person, town)} · ${person.shelter ? "has shelter" : "no shelter"}`));
    const ties = tiesSummary(person);
    if (ties) left.append(make("p", "ties-preview", ties));

    const filterBtn = make("button", view.personFilter === person.name ? "btn-xs active" : "btn-xs", "Feed");
    filterBtn.type = "button";
    filterBtn.title = `Filter today's feed to ${person.name}`;
    filterBtn.addEventListener("click", () => setPersonFilter(view.personFilter === person.name ? "" : person.name, true));
    head.append(left, filterBtn);

    const health = make("div", "card-health");
    const meter = make("div", `meter ${healthClass(person.health)}`.trim());
    const fill = make("span");
    fill.style.width = `${(person.health / FULL_HEALTH) * 100}%`;
    meter.append(fill);
    health.append(make("span", person.health <= WEAK ? "warn-text" : "", `Health ${person.health}/${FULL_HEALTH}`), meter);

    const strip = make("div", "resource-strip");
    for (const item of ITEMS) {
      const cell = make("div", "res-cell");
      const now = person.items[item] ?? 0;
      const diff = now - (person.start_items[item] ?? 0);
      cell.append(make("span", "res-label", ITEM_LABELS[item]));
      const val = make("span", item === "food" && now < 2 ? "res-val low-food" : "res-val", String(now));
      if (diff !== 0) {
        val.append(make("span", `num-delta ${diff > 0 ? "up" : "down"}`, diff > 0 ? `+${diff}` : String(diff)));
      }
      cell.append(val);
      strip.append(cell);
    }

    card.append(head, health, strip, foldout("Their AGENTS.md", person.name, person.instructions, "ol", "instructions"));
    const secrets = secretsOf(person);
    if (secrets.length) card.append(foldout("Feelings and private notes", `${person.name}, secrets`, secrets, "ul", "secret-list"));
    grid.append(card);
  }

  const store = make("article", "person-card store-card");
  store.append(
    make("h3", "", "Common store"),
    make("p", "person-sub", `Shared by the town · Fields improved ${town.fields} of 3 times`),
  );
  const strip = make("div", "resource-strip");
  for (const item of ITEMS) {
    const cell = make("div", "res-cell");
    cell.append(make("span", "res-label", ITEM_LABELS[item]), make("span", "res-val", String(town.store[item] ?? 0)));
    strip.append(cell);
  }
  store.append(strip);
  grid.append(store);
  return grid;
}

function renderPeople(town) {
  const childrenCount = (town.children ?? []).length;
  const metaParts = [`${town.people.length} living`];
  if (childrenCount) metaParts.push(`${childrenCount} ${childrenCount === 1 ? "child" : "children"}`);
  metaParts.push(`Fields improved ${town.fields}/3`);
  $("people-meta").textContent = metaParts.join(" · ");

  const focused = document.activeElement?.dataset.name;
  $("people").replaceChildren(view.peopleView === "ledger" ? renderLedger(town) : renderCards(town));
  if (focused) {
    document.querySelector(`[data-name="${CSS.escape(focused)}"]`)?.focus({ preventScroll: true });
  }
}

// --- government ---

function showLaw(law, people, town) {
  $("law-title").textContent = law.title;
  const list = $("law");
  list.replaceChildren();
  const add = (term, text) => {
    const row = make("div", "law-row");
    row.append(make("dt", "", term), make("dd", "", text));
    list.append(row);
  };
  const realm = town.realm;
  if (realm) {
    const living = (name) => (people.some((p) => p.name === name) ? name : "Nobody");
    add("King and queen", `${living(realm.king)} and ${living(realm.queen)} · rule for life since day ${realm.since}, and can block a law`);
    add("Council", `${realm.council.join(", ") || "Empty"} · votes on the laws`);
  }
  const elected = !law.method && !realm;       // older towns could have a leader who ruled alone, a council or nobody
  if (elected) add("Leader", people.some((p) => p.name === law.leader) ? `${law.leader} · directs the work, but cannot make laws alone`
    : "Nobody · the town votes in the morning");
  if (!law.day) {
    add("Current state", `Nobody has to share. More than half ${realm ? "of the council " : ""}must say yes to pass the first law.`);
    return;
  }
  const alive = (name) => people.some((p) => p.name === name);
  const leaderGone = law.method === "leader" && !alive(law.leader);
  const councilGone = law.method === "council" && !law.council.some(alive);
  const council = (law.council ?? []).map((name) => (alive(name) ? name : name ? `${name} (gone)` : "empty seat")).join(", ");
  add("Passed", `Day ${law.day}, proposed by ${law.author}`);
  add("Who decides", leaderGone ? `${law.leader} led, but is gone. More than half must say yes.`
    : law.method === "leader" ? `${law.leader}, as leader`
    : councilGone ? `${law.council_name}, but all its seats are empty. More than half must say yes.`
    : law.method === "council" ? `${law.council_name}: ${council}`
    : realm ? "More than half of the council, unless the king or queen blocks it"
    : METHODS[law.method ?? "majority"]);
  for (const [post, [name, title]] of Object.entries(law.posts ?? {})) {
    add(title, `${alive(name) ? name : "Empty"} · ${POSTS[post]}`);
  }
  if (!realm && (elected || law.method === "leader" || council || Object.keys(law.posts ?? {}).length)) {
    const today = town.day % ELECTION_EVERY === 0 && "voted_on" in town && town.voted_on !== town.day;
    add("Next election", today ? "Today, for every post" : `Day ${(Math.floor(town.day / ELECTION_EVERY) + 1) * ELECTION_EVERY}, for every post`);
  }
  add("Daily share", `Up to ${law.food_share} food and ${law.timber_share} timber each, after tonight's supper`);
  add("Tax", `${law.tax ?? 0} of the 2 coins from a day's work`);
  add("Common store", law.store_for === "anyone" ? "Anyone may buy from it" : "Only people who have given to it may buy from it");
  if (law.rule) add("Promise, kept only by honour", law.rule);
  if (town.chronicle) add(`Official town record · ${town.chronicle_by}, day ${town.chronicle_day}`, town.chronicle);
}

function showTown(day) {
  const key = JSON.stringify([day.day, day.season ?? "", day.town]);
  if (key === view.townKey) return;
  view.townKey = key;
  view.townData = day.town;
  $("day-name").textContent = `Day ${day.day}`;
  $("weather").textContent = day.day ? day.town.weather : "the beginning";
  $("season").textContent = day.season ? ` · ${day.season}` : "";
  syncPersonOptions(day.town.people.map((p) => p.name));
  renderPeople(day.town);
  renderRelationshipMap(day.town);
  showLaw(day.town.law, day.town.people, day.town);
  showCharts(day.town.people);
}

// --- relationship map and governance history ---

function renderRelationshipMap(town) {
  const layer = $("graph-layer").value;
  const labels = { ties: ["Trust", "Grudges"], bonds: ["Trust", "Resentment"],
    close: ["Affection", "Loyalty"], groups: ["Faction", "Pact"] }[layer];
  for (const prefix of ["graph-", "legend-"]) {
    $(prefix + "positive").textContent = labels[0];
    $(prefix + "negative").textContent = labels[1];
  }
  $("relationship-map").replaceChildren(
    relationshipGraph(town, {
      layer, labels,
      showTrust: $("graph-trust").checked,
      showGrudges: $("graph-grudges").checked,
      showHouseholds: $("graph-homes").checked,
      onSelectPerson: openBio,
    }),
  );
}

function lawMethodText(law, summary = "") {
  if (summary.includes("more than half of the council must say yes")) return "More than half of the council, unless the king or queen blocks it";
  if (law.method === "leader") return `${law.leader || "Nobody"} decides alone`;
  if (law.method === "council") {
    const members = (law.council ?? []).join(", ");
    return `${law.council_name || "Council"} (${members || "no seats"})`;
  }
  return METHODS[law.method ?? "majority"] ?? law.method;
}

function renderLawHistory(payload) {
  const list = $("law-history");
  const regimes = payload?.laws ?? [];
  $("law-history-meta").textContent = regimes.length
    ? `${regimes.length} ${regimes.length === 1 ? "law" : "laws"} passed`
    : "No laws passed yet";
  if (!regimes.length) {
    list.replaceChildren(make("li", "muted", "The town starts with no law. Passed laws and regime changes appear here."),
      ...(payload?.before_any_law ?? []).map((m) => make("li", "", `Day ${m.day}: ${m.text}`)));
    return;
  }

  const nodes = regimes.map((entry) => {
    const law = entry.law;
    const item = make("li", entry.active ? "regime active" : "regime");

    const head = make("div", "regime-head");
    const titleWrap = make("div", "title-group");
    titleWrap.append(make("span", "regime-title", law.title));
    if (entry.active) titleWrap.append(make("span", "regime-status", "Active"));
    const dayBtn = make("button", "day-link", `Day ${entry.day}`);
    dayBtn.type = "button";
    dayBtn.title = `Open day ${entry.day}`;
    dayBtn.addEventListener("click", () => jumpToDay(entry.day));
    head.append(titleWrap, dayBtn);

    const spanText = entry.active
      ? `Day ${entry.day} to present (${entry.duration} ${entry.duration === 1 ? "day" : "days"})`
      : `Day ${entry.day} to day ${entry.end_day} (${entry.duration} ${entry.duration === 1 ? "day" : "days"})`;
    const meta = make("div", "regime-meta");
    meta.append(make("span", "", `Proposed by ${law.author}`), make("span", "", spanText));

    const offices = Object.values(law.posts ?? {}).map(([who, title]) => `${title}: ${who}`).join(" · ");
    const storePolicy = law.store_for === "givers" ? "givers only" : "anyone may buy";
    const termsBits = [
      lawMethodText(law, entry.summary),
      `share up to ${law.food_share} food / ${law.timber_share} timber${law.tax == null && !entry.active ? "" : `, tax ${law.tax ?? 1}`}`,
      `store: ${storePolicy}`,
    ];
    if (offices) termsBits.push(offices);
    const terms = make("p", "regime-terms", termsBits.join(" · "));

    item.append(head, meta, terms);

    if (law.rule) {
      item.append(make("p", "meta-item", `Promise: "${law.rule}"`));
    }

    if (entry.changes?.length) {
      const diffs = make("ul", "regime-diffs");
      diffs.append(...entry.changes.map((line) => make("li", "", line)));
      item.append(diffs);
    }

    if (entry.milestones?.length) {
      const miles = make("ul", "regime-milestones");
      for (const m of entry.milestones) {
        const li = make("li");
        const mBtn = make("button", "day-link", `Day ${m.day}`);
        mBtn.type = "button";
        mBtn.addEventListener("click", () => jumpToDay(m.day));
        li.append(mBtn, make("span", "", m.text));
        miles.append(li);
      }
      item.append(miles);
    }
    return item;
  });

  list.replaceChildren(...nodes);
}

// --- full-town search ---

function appendHighlighted(parent, text, query) {
  if (!query) {
    parent.textContent = text;
    return;
  }
  const needle = query.toLowerCase();
  const lower = text.toLowerCase();
  let start = 0;
  let index = lower.indexOf(needle, start);
  while (index !== -1) {
    if (index > start) parent.append(document.createTextNode(text.slice(start, index)));
    const mark = make("mark", "", text.slice(index, index + query.length));
    parent.append(mark);
    start = index + query.length;
    index = lower.indexOf(needle, start);
  }
  if (start < text.length) parent.append(document.createTextNode(text.slice(start)));
}

function syncRosterSelectors(roster) {
  view.roster = roster;
  const searchSel = $("search-speaker");
  const prevSearch = searchSel.value;
  searchSel.replaceChildren(make("option", "", "Any speaker"));
  searchSel.options[0].value = "";
  for (const r of roster) {
    const suffix = r.status === "dead" ? " (deceased)" : r.status === "banished" ? " (banished)" : "";
    const opt = make("option", "", `${r.name}${suffix}`);
    opt.value = r.name;
    searchSel.append(opt);
  }
  for (const fixed of ["Clerk", "Notice board", "Town"]) {
    const opt = make("option", "", fixed);
    opt.value = fixed;
    searchSel.append(opt);
  }
  searchSel.value = prevSearch;

  const bioSel = $("bio-switch");
  const prevBio = bioSel.value;
  bioSel.replaceChildren();
  const groups = [
    ["Living", roster.filter((r) => r.status === "living")],
    ["Deceased", roster.filter((r) => r.status === "dead")],
    ["Banished", roster.filter((r) => r.status === "banished")],
  ];
  for (const [label, list] of groups) {
    if (!list.length) continue;
    const og = document.createElement("optgroup");
    og.label = label;
    for (const r of list) {
      const opt = make("option", "", r.job ? `${r.name} (${r.job})` : r.name);
      opt.value = r.name;
      og.append(opt);
    }
    bioSel.append(og);
  }
  if (prevBio) bioSel.value = prevBio;
}

async function runSearch() {
  const q = $("search-input").value.trim();
  const kind = $("search-kind").value;
  const speaker = $("search-speaker").value;
  const scope = $("search-scope").value;
  const active = Boolean(q || kind || speaker);
  $("search-clear").hidden = !active;
  if (!active) {
    $("search-results").hidden = true;
    $("search-results").replaceChildren();
    $("search-meta").textContent = "Speeches, whispers, accusations, thefts, diaries, and laws";
    return;
  }

  const params = new URLSearchParams();
  if (q) params.set("q", q);
  if (kind) params.set("kind", kind);
  if (speaker) params.set("speaker", speaker);
  if (scope && scope !== "all") params.set("scope", scope);

  $("search-meta").textContent = "Searching...";
  try {
    const data = await get(`/api/search?${params.toString()}`);
    const list = $("search-results");
    list.hidden = false;
    const shown = data.matches.length;
    $("search-meta").textContent = data.total
      ? (shown < data.total ? `Showing latest ${shown} of ${data.total} matches` : `${data.total} ${data.total === 1 ? "match" : "matches"}`)
      : "No matching entries found";

    if (!shown) {
      list.replaceChildren(make("li", "search-item muted", "No entries match those filters."));
      return;
    }

    const items = data.matches.map((ev) => {
      const [label, look] = KINDS[ev.kind] ?? [ev.kind, ""];
      const cls = ev.private ? "search-item private" : look === "alarm" ? "search-item alarm" : "search-item";
      const li = make("li", cls);
      const head = make("div", "search-item-head");
      const meta = make("div", "search-item-meta");

      const dayBtn = make("button", "day-link", `Day ${ev.day}`);
      dayBtn.type = "button";
      dayBtn.addEventListener("click", () => jumpToDay(ev.day));
      meta.append(dayBtn);

      if (!NON_PEOPLE.has(ev.speaker)) {
        const spBtn = make("button", "speaker-btn", ev.speaker);
        spBtn.type = "button";
        spBtn.title = `Open ${ev.speaker}'s biography`;
        spBtn.addEventListener("click", () => openBio(ev.speaker));
        meta.append(spBtn);
      } else {
        meta.append(make("span", "speaker-static", ev.speaker));
      }
      meta.append(make("span", "tag", ev.private ? `${label} · private` : label));
      head.append(meta);
      const at = shortTime(ev.at);
      if (at) head.append(make("span", "event-time", at));

      const body = make("p");
      appendHighlighted(body, voteText(ev), data.query);
      li.append(head, body);
      return li;
    });
    list.replaceChildren(...items);
  } catch (error) {
    $("search-meta").textContent = `Search failed: ${error.message}`;
  }
}

// --- biography drawer ---

function jumpToDay(day) {
  closeBio(false);
  goTo(day);
  $("top").scrollIntoView({ behavior: "smooth", block: "start" });
}

function renderBioTab() {
  const data = view.bioData;
  const body = $("bio-body");
  if (!data) return;
  const person = data.person;
  body.replaceChildren();

  if (["mind", "choices", "society"].includes(view.bioTab)) {
    if (!data.psychology) {
      body.append(make("p", "muted", "No recorded inner life yet. The updated simulator starts recording on its first completed day."));
      return;
    }
    const tab = view.bioTab;
    body.append(make("p", "muted", "Loading life history…"));
    import("./mind.js").then(({renderMind}) => {
      if (tab !== view.bioTab || data !== view.bioData) return;
      body.replaceChildren();
      renderMind(body, data, tab, openBio, jumpToDay);
    }).catch(error => {
      if (tab === view.bioTab && data === view.bioData) body.replaceChildren(make("p","muted",error.message));
    });
    return;
  }
  if (view.bioTab === "overview") {
    if (data.story) {
      const sec = make("section", "bio-section");
      sec.append(make("h3", "", "Folded life story"), make("p", "bio-story", data.story));
      body.append(sec);
    }

    const rulesSec = make("section", "bio-section");
    rulesSec.append(make("h3", "", `Current AGENTS.md (${(person.instructions ?? []).length} lines)`));
    if (person.instructions?.length) {
      const ol = make("ol", "instructions");
      ol.append(...person.instructions.map((line) => make("li", "", line)));
      rulesSec.append(ol);
    } else {
      rulesSec.append(make("p", "muted", "No saved instructions."));
    }
    body.append(rulesSec);

    const invSec = make("section", "bio-section");
    invSec.append(make("h3", "", data.status === "living" ? "Current holdings" : `Final holdings (day ${data.snapshot_day})`));
    const strip = make("div", "resource-strip");
    for (const item of ITEMS) {
      const cell = make("div", "res-cell");
      const now = person.items?.[item] ?? 0;
      const diff = now - (person.start_items?.[item] ?? 0);
      cell.append(make("span", "res-label", ITEM_LABELS[item]));
      const val = make("span", "res-val", String(now));
      if (diff !== 0) val.append(make("span", `num-delta ${diff > 0 ? "up" : "down"}`, diff > 0 ? `+${diff}` : String(diff)));
      cell.append(val);
      strip.append(cell);
    }
    invSec.append(strip);
    body.append(invSec);

    const tiesSec = make("section", "bio-section");
    tiesSec.append(make("h3", "", "Feelings and private notes"));
    const secrets = secretsOf(person);
    if (secrets.length) {
      const ul = make("ul", "secret-list");
      ul.append(...secrets.map((line) => make("li", "", line)));
      tiesSec.append(ul);
    } else {
      tiesSec.append(make("p", "muted", "No private ties or notes recorded."));
    }
    body.append(tiesSec);
    return;
  }

  if (view.bioTab === "agents") {
    const sec = make("section", "bio-section");
    sec.append(make("h3", "", `AGENTS.md evolution (${data.edits.length} ${data.edits.length === 1 ? "edit" : "edits"})`));
    if (!data.edits.length) {
      sec.append(make("p", "muted", "This resident has not edited their initial AGENTS.md yet."));
      body.append(sec);
      return;
    }
    const list = make("ol", "bio-list");
    for (const edit of data.edits) {
      const li = make("li", "bio-entry private");
      const head = make("div", "bio-entry-head");
      const dayBtn = make("button", "day-link", `Day ${edit.day}`);
      dayBtn.type = "button";
      dayBtn.addEventListener("click", () => jumpToDay(edit.day));
      head.append(dayBtn, make("span", "event-time", shortTime(edit.at)));
      li.append(head, make("p", "", edit.text));
      list.append(li);
    }
    sec.append(list);
    body.append(sec);
    return;
  }

  if (view.bioTab === "diaries") {
    const sec = make("section", "bio-section");
    sec.append(make("h3", "", `Full diary archive (${data.diaries.length} ${data.diaries.length === 1 ? "entry" : "entries"})`));
    if (!data.diaries.length) {
      sec.append(make("p", "muted", "No diary entries written yet."));
      body.append(sec);
      return;
    }
    const list = make("ol", "bio-list");
    for (const d of data.diaries) {
      const li = make("li", "bio-entry private");
      const head = make("div", "bio-entry-head");
      const dayBtn = make("button", "day-link", `Day ${d.day}`);
      dayBtn.type = "button";
      dayBtn.addEventListener("click", () => jumpToDay(d.day));
      head.append(dayBtn, make("span", "event-time", shortTime(d.at)));
      li.append(head, make("p", "", d.text));
      list.append(li);
    }
    sec.append(list);
    body.append(sec);
    return;
  }

  // Votes & moments
  const votesSec = make("section", "bio-section");
  votesSec.append(make("h3", "", `Secret vote history (${data.votes.length})`));
  if (!data.votes.length) {
    votesSec.append(make("p", "muted", "No secret votes cast yet."));
  } else {
    const list = make("ol", "bio-list");
    for (const v of data.votes) {
      const li = make("li", "bio-entry private");
      const head = make("div", "bio-entry-head");
      const dayBtn = make("button", "day-link", `Day ${v.day}`);
      dayBtn.type = "button";
      dayBtn.addEventListener("click", () => jumpToDay(v.day));
      head.append(dayBtn, make("span", "event-time", shortTime(v.at)));
      li.append(head, make("p", "", voteText({ kind: "vote", text: v.text, data: v.data })));
      list.append(li);
    }
    votesSec.append(list);
  }
  body.append(votesSec);

  const momentsSec = make("section", "bio-section");
  momentsSec.append(make("h3", "", `Key moments (${data.moments.length})`));
  if (!data.moments.length) {
    momentsSec.append(make("p", "muted", "No notable events recorded yet."));
  } else {
    const list = make("ol", "bio-list");
    for (const m of data.moments) {
      const [label, look] = KINDS[m.kind] ?? [m.kind, ""];
      const cls = m.private ? "bio-entry private" : look === "alarm" ? "bio-entry alarm" : "bio-entry";
      const li = make("li", cls);
      const head = make("div", "bio-entry-head");
      const left = make("div", "event-meta");
      const dayBtn = make("button", "day-link", `Day ${m.day}`);
      dayBtn.type = "button";
      dayBtn.addEventListener("click", () => jumpToDay(m.day));
      left.append(dayBtn, make("span", "tag", label));
      head.append(left, make("span", "event-time", shortTime(m.at)));
      li.append(head, make("p", "", m.text));
      list.append(li);
    }
    momentsSec.append(list);
  }
  body.append(momentsSec);
}

function setBioTab(tab) {
  view.bioTab = tab;
  document.querySelectorAll("#bio-drawer .tab-btn").forEach((btn) => {
    btn.setAttribute("aria-selected", String(btn.dataset.tab === tab));
  });
  renderBioTab();
}

async function openBio(name) {
  if (!name || NON_PEOPLE.has(name)) return;
  if ($("bio-drawer").hidden) {
    view.bioReturnFocus = document.activeElement;
  }
  $("bio-backdrop").hidden = false;
  $("bio-drawer").hidden = false;
  $("bio-name").textContent = name;
  $("bio-subtitle").textContent = "Loading biography...";
  $("bio-stats").replaceChildren();
  $("bio-body").replaceChildren(make("p", "muted", "Loading resident archive..."));
  $("bio-switch").value = name;
  $("bio-close").focus();

  try {
    const data = await get(`/api/person?name=${encodeURIComponent(name)}`);
    view.bioData = data;
    const p = data.person;
    const endDay = data.ended_day ?? data.current_day;
    const livedDays = Math.max(0, endDay - (p.arrived ?? 0));
    const age = p.start_age !== undefined ? `, age ${p.start_age + years(livedDays)}` : "";
    const statusText = data.status === "living"
      ? `Living · ${p.job ? p.job[0].toUpperCase() + p.job.slice(1) : "Resident"}${age}`
      : data.status === "dead"
        ? `Died day ${data.ended_day} of ${data.cause} · ${p.job ? p.job[0].toUpperCase() + p.job.slice(1) : "Resident"}${age}`
        : `Banished day ${data.ended_day} · ${p.job ? p.job[0].toUpperCase() + p.job.slice(1) : "Resident"}${age}`;
    const held = data.status === "living" ? postsOf(data.name, data.law) : [];
    const extras = [statusText, p.arrived ? `arrived day ${p.arrived}` : "founder"];
    if (held.length) extras.push(held.join(", "));
    if (p.partner) extras.push(`home with ${p.partner}`);
    if (data.children?.length) extras.push(`children: ${data.children.map((c) => c.name).join(", ")}`);
    $("bio-subtitle").textContent = extras.join(" · ");

    const stats = [
      [livedDays, "Days in town"],
      [data.stats.speeches, "Speeches"],
      [data.stats.votes, "Votes cast"],
      [data.stats.diaries, "Diaries"],
      [data.stats.edits, "AGENTS edits"],
    ];
    if (data.stats.laws_passed) stats.push([data.stats.laws_passed, "Laws passed"]);
    if (data.stats.thefts) stats.push([data.stats.thefts, "Secret thefts"]);

    $("bio-stats").replaceChildren(...stats.map(([num, label]) => {
      const box = make("div", "bio-stat");
      box.append(make("strong", "", String(num)), make("span", "", label));
      return box;
    }));
    renderBioTab();
  } catch (error) {
    $("bio-subtitle").textContent = "";
    $("bio-body").replaceChildren(make("p", "muted", `Could not load biography (${error.message}).`));
  }
}

function closeBio(restoreFocus = true) {
  if ($("bio-drawer").hidden) return;
  $("bio-drawer").hidden = true;
  $("bio-backdrop").hidden = true;
  if (restoreFocus && view.bioReturnFocus && typeof view.bioReturnFocus.focus === "function") {
    view.bioReturnFocus.focus({ preventScroll: true });
  }
  view.bioReturnFocus = null;
}

// --- charts and history ---

function syncChartHover(day) {
  for (const node of view.chartNodes) node.highlightDay?.(day);
}

function showCharts(living) {
  const measure = $("measure").value;
  const shared = $("shared-scale").checked;
  view.chartNodes = [];

  if (!view.history.length) {
    $("town-chart").replaceChildren();
    $("charts").replaceChildren(make("p", "muted", "Lines appear after the first full day."));
    return;
  }

  // Summary chart across the whole town
  const summaryPoints = view.history.map((h) => {
    const residents = Object.values(h.people);
    if (measure === "health") {
      const avg = residents.length ? residents.reduce((sum, p) => sum + (p.health ?? 0), 0) / residents.length : 0;
      return { day: h.day, value: Number(avg.toFixed(1)) };
    }
    const total = residents.reduce((sum, p) => sum + (p[measure] ?? 0), 0) + (h.store[measure] ?? 0);
    return { day: h.day, value: total };
  });
  const summaryTitle = measure === "health" ? "Town average health" : `Whole town total ${measure} (people + store)`;
  const summaryWidth = Math.min(1100, Math.max(320, Math.round($("town-chart").clientWidth || 720)));
  const summaryNode = lineChart(summaryTitle, summaryPoints, measure, null, {
    width: summaryWidth,
    height: summaryWidth < 560 ? 150 : 175,
    top: measure === "health" ? FULL_HEALTH : undefined,
    className: "summary",
    onHoverDay: syncChartHover,
  });
  view.chartNodes.push(summaryNode);
  $("town-chart").replaceChildren(summaryNode);

  // Per-person + Common Store series
  const series = [];
  for (const { name, arrived, start_items } of living) {
    const points = view.history.filter((h) => h.people[name]).map((h) => ({ day: h.day, value: h.people[name][measure] ?? 0 }));
    const start = { day: arrived, value: measure === "health" ? FULL_HEALTH : start_items[measure] ?? 0 };
    if (points.length) series.push({ name, points, start });
  }
  if (measure !== "health") {
    series.push({
      name: "Common store",
      points: view.history.map((h) => ({ day: h.day, value: h.store[measure] ?? 0 })),
      start: { day: 0, value: 0 },
    });
  }

  let sharedTop;
  if (measure === "health") {
    sharedTop = FULL_HEALTH;
  } else if (shared && series.length) {
    const peak = Math.max(...series.flatMap((s) => [s.start.value, ...s.points.map((p) => p.value)]));
    sharedTop = niceTop(peak);
  }

  const cards = series.map(({ name, points, start }) => {
    const node = lineChart(name, points, measure, start, { top: sharedTop, onHoverDay: syncChartHover });
    view.chartNodes.push(node);
    return node;
  });
  $("charts").replaceChildren(...(cards.length ? cards : [make("p", "muted", "Lines appear after the first full day.")]));
}

function historyRow(day, text, clickable = true) {
  const row = make("li");
  if (clickable) {
    const btn = make("button", "day-link", `Day ${day}`);
    btn.type = "button";
    btn.title = `Open day ${day}`;
    btn.addEventListener("click", () => {
      goTo(day);
      $("top").scrollIntoView({ behavior: "smooth", block: "start" });
    });
    row.append(btn, make("span", "", text));
  } else {
    row.append(make("b", "", `Day ${day}`), text);
  }
  return row;
}

function pastCard(person) {
  const card = make("article", "past " + person.fate), days = make("ol"), lived = person.day - person.arrived;
  days.append(...person.last_days.map((d) => historyRow(d.day, d.text, false)));
  const head = make("div", "death-head");
  const nameBtn = make("button", "person-link", person.name);
  nameBtn.type = "button";
  nameBtn.title = `Open ${person.name}'s biography`;
  nameBtn.addEventListener("click", () => openBio(person.name));
  const bioBtn = make("button", "btn-xs", "Biography");
  bioBtn.type = "button";
  bioBtn.addEventListener("click", () => openBio(person.name));
  head.append(nameBtn, bioBtn);
  card.append(
    head,
    make("p", "cause", person.fate === "banished" ? "Banished on day " + person.day + (person.cause ? ": " + person.cause : "") : `Died of ${person.cause} on day ${person.day}`),
    make("p", "", `${person.job.slice(0,1).toUpperCase()}${person.job.slice(1)}, ${person.arrived ? `arrived day ${person.arrived}` : "founder"}, lived here ${lived} day${lived === 1 ? "" : "s"}`),
  );
  if (person.last_days.length) card.append(days);
  return card;
}

function showPast({ total, people }) {
  view.past = total;
  const cards = people.map(pastCard);
  if (total > people.length) cards.unshift(make("p", "muted", `The latest ${people.length} of ${total}.`));
  $("past").replaceChildren(...(cards.length ? cards : [make("p", "muted", "Nobody has died or been banished.")]));
  labelPast();
}

function labelPast() {
  const open = !$("past").hidden;
  $("past-toggle").setAttribute("aria-expanded", String(open));
  $("past-toggle").textContent = `${open ? "Hide" : "Show"} past townsfolk (${view.past})`;
}

async function showRecap(since) {
  const recap = await get(`/api/recap?since=${since}`), days = recap.last - since;
  const counts = Object.entries(recap.counts).filter(([, n]) => n).map(([kind, n]) => `${n} ${COUNTED[kind][n === 1 ? 0 : 1]}`);
  $("recap-title").textContent = `While you were away: ${days} day${days === 1 ? "" : "s"} passed`;
  $("recap-counts").textContent = counts.length ? `${counts.join(", ")}.` : "No major events.";
  const lines = recap.news.length ? recap.news.map((n) => historyRow(n.day, n.text)) : recap.headlines.map((h) => historyRow(h.day, h.headline));
  $("recap-news").replaceChildren(...lines);
  $("recap-fight").hidden = !recap.fight;
  if (recap.fight) $("recap-fight").textContent = `Biggest fight, day ${recap.fight.day}: ${recap.fight.text}`;
  view.recapEnd = recap.last;
  $("recap").hidden = false;
  $("recap-news-flash").textContent = $("recap-title").textContent;
}

async function catchUp(finished) {
  if (document.hidden) {
    view.away = true;
    return;
  }
  const stored = readSeen(), seen = stored === null ? view.seen : Math.max(stored, view.seen ?? 0);
  if (stored !== null && stored >= view.recapEnd) $("recap").hidden = true;
  if (view.away && seen !== null && finished > seen) await showRecap(seen);
  view.away = false;
  if (!$("recap").hidden) return;
  if (finished !== seen) saveSeen(finished);
  view.seen = finished;
}

function readSeen() {
  try {
    const seen = localStorage.getItem(`last-day-seen ${view.file}`);
    return seen === null ? null : Number(seen);
  } catch { return null; }
}

function saveSeen(day) {
  try { localStorage.setItem(`last-day-seen ${view.file}`, day); } catch { /* see readSeen */ }
}

async function loadProgress() {
  const progress = await get("/api/progress");
  view.history = progress.history;
  showPast(progress.past);
  renderLawHistory(progress.laws);
  syncRosterSelectors(progress.roster ?? []);
  $("headlines").replaceChildren(...(progress.headlines.length
    ? progress.headlines.map((h) => historyRow(h.day, h.headline))
    : [make("li", "muted", "No finished days yet.")]));
  const big = progress.highlights;
  $("highlights").replaceChildren(...(big.length ? big.map((h) => historyRow(h.day, h.text)) : [make("li", "muted", "Nothing yet.")]));
  if (view.townData) showCharts(view.townData.people);
}

// --- loading, polling, and controls ---

function syncDaySelect(currentDay) {
  const select = $("day-select");
  const expected = view.lastDay + 1;
  if (select.options.length !== expected) {
    select.replaceChildren();
    for (let d = view.lastDay; d >= 0; d -= 1) {
      const opt = make("option", "", `Day ${d}`);
      opt.value = String(d);
      select.append(opt);
    }
  }
  select.value = String(currentDay);
}

async function loadDay(number) {
  const fresh = number !== view.day;
  const day = await get(`/api/day?day=${number}&after=${fresh ? 0 : view.lastEvent}`);
  if (!fresh && day.first_event !== view.firstEvent) {
    view.day = null;
    return loadDay(number);
  }
  if (fresh) {
    $("feed").replaceChildren();
    $("dangers").replaceChildren();
    Object.assign(view, {
      day: number, lastEvent: 0, firstEvent: day.first_event,
      phase: -1, eventCount: 0, unread: 0, daySpeakers: new Set(),
    });
    updateJumpBar();
  }
  $("headline").textContent = day.headline;
  $("earlier").disabled = number <= 0;
  $("later").disabled = number >= view.lastDay;
  $("latest").disabled = view.live;
  syncDaySelect(number);
  showTown(day);
  addEvents(day.events);
}

function showStatus(live) {
  view.paused = live.paused;
  const stateKey = live.paused ? "paused" : live.status.state;
  $("status-dot").dataset.state = stateKey;
  $("status").textContent = [STATES[live.status.state] ?? live.status.state, live.status.detail].filter(Boolean).join(". ");
  $("pause").textContent = live.paused ? "Resume" : "Pause";
  $("backup").textContent = live.backup.error ? `Backup failed: ${live.backup.error}` : live.backup.last ? `Backup: ${live.backup.last}` : "";
  if (live.model) {
    $("model-info").textContent = live.model;
    $("model-info").hidden = false;
  } else {
    $("model-info").hidden = true;
  }
  $("waiting").replaceChildren(...live.waiting.map((n) => make("li", "", `Queued: ${n.text}`)));
}

let busy = Promise.resolve();
function oneAtATime(work) {
  busy = busy.then(work).catch((error) => {
    $("status-dot").dataset.state = "broken";
    $("status").textContent = `Cannot reach the town. Is run.py running? (${error.message})`;
  });
  return busy;
}

async function refresh() {
  const live = await get("/api/live");
  showStatus(live);
  view.lastDay = live.last_day;
  view.file = live.file;
  if (live.news_version !== view.newsVersion) {
    await loadProgress();
    view.newsVersion = live.news_version;
  }
  await catchUp(live.finished_day);
  await loadDay(view.live ? live.last_day : view.day);
}

function goTo(day) {
  oneAtATime(async () => {
    view.live = day >= view.lastDay;
    await loadDay(Math.max(0, Math.min(day, view.lastDay)));
  });
}

function setPeopleView(mode) {
  view.peopleView = mode;
  savePref("town-people-view", mode);
  $("view-ledger").setAttribute("aria-pressed", String(mode === "ledger"));
  $("view-cards").setAttribute("aria-pressed", String(mode === "cards"));
  if (view.townData) renderPeople(view.townData);
}

// --- event wiring ---

$("earlier").addEventListener("click", () => goTo(view.day - 1));
$("later").addEventListener("click", () => goTo(view.day + 1));
$("latest").addEventListener("click", () => goTo(view.lastDay));
$("day-select").addEventListener("change", (event) => goTo(Number(event.target.value)));

$("person-filter").addEventListener("change", (event) => setPersonFilter(event.target.value));
$("clear-person").addEventListener("click", () => setPersonFilter(""));
document.querySelectorAll("input[name=show]").forEach((input) => input.addEventListener("change", applyFilter));

$("feed").addEventListener("scroll", () => {
  const feed = $("feed");
  if (feed.scrollHeight - feed.scrollTop - feed.clientHeight < 80 && view.unread) {
    view.unread = 0;
    updateJumpBar();
  }
});

$("jump-latest").addEventListener("click", () => {
  const feed = $("feed");
  feed.scrollTop = feed.scrollHeight;
  view.unread = 0;
  updateJumpBar();
});

$("view-ledger").addEventListener("click", () => setPeopleView("ledger"));
$("view-cards").addEventListener("click", () => setPeopleView("cards"));
setPeopleView(view.peopleView);

$("measure").addEventListener("change", () => view.townData && showCharts(view.townData.people));
$("shared-scale").addEventListener("change", () => view.townData && showCharts(view.townData.people));

for (const id of ["graph-layer", "graph-trust", "graph-grudges", "graph-homes"]) {
  $(id).addEventListener("change", () => view.townData && renderRelationshipMap(view.townData));
}

$("search-form").addEventListener("submit", (event) => {
  event.preventDefault();
  runSearch();
});
for (const id of ["search-kind", "search-speaker", "search-scope"]) {
  $(id).addEventListener("change", () => runSearch());
}
$("search-clear").addEventListener("click", () => {
  $("search-input").value = "";
  $("search-kind").value = "";
  $("search-speaker").value = "";
  $("search-scope").value = "all";
  runSearch();
});

$("bio-close").addEventListener("click", () => closeBio());
$("bio-backdrop").addEventListener("click", () => closeBio());
$("bio-switch").addEventListener("change", (event) => openBio(event.target.value));
document.querySelectorAll("#bio-drawer .tab-btn").forEach((btn) => {
  btn.addEventListener("click", () => setBioTab(btn.dataset.tab));
});

$("past-toggle").addEventListener("click", () => {
  $("past").hidden = !$("past").hidden;
  labelPast();
});

$("recap-close").addEventListener("click", () => {
  $("recap").hidden = true;
  view.seen = Math.max(view.recapEnd, readSeen() ?? 0);
  saveSeen(view.seen);
  $("top").focus();
});

document.addEventListener("visibilitychange", () => {
  if (document.hidden) view.away = true;
});

$("pause").addEventListener("click", () => oneAtATime(async () => {
  await post("/api/pause", { paused: !view.paused });
  await refresh();
}));

function updateNoticeCount() {
  $("notice-count").textContent = `${$("notice").value.length} / 500`;
}

$("notice").addEventListener("input", updateNoticeCount);
$("notice").addEventListener("keydown", (event) => {
  if ((event.ctrlKey || event.metaKey) && event.key === "Enter") {
    event.preventDefault();
    $("announce").requestSubmit();
  }
});

$("announce").addEventListener("submit", async (event) => {
  event.preventDefault();
  try {
    await post("/api/announce", { text: $("notice").value });
    $("notice").value = "";
    updateNoticeCount();
    $("posted").classList.remove("error");
    $("posted").textContent = "Posted. The town reads it at the next turn.";
    oneAtATime(refresh);
  } catch (error) {
    $("posted").classList.add("error");
    $("posted").textContent = `Not posted: ${error.message}`;
  }
});

document.addEventListener("keydown", (event) => {
  if (event.key === "Escape" && !$("bio-drawer").hidden) {
    closeBio();
    return;
  }
  if (event.metaKey || event.ctrlKey || event.altKey) return;
  const tag = document.activeElement?.tagName;
  if (tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT") return;
  if (event.key === "[" && view.day > 0) goTo(view.day - 1);
  else if (event.key === "]" && view.day < view.lastDay) goTo(view.day + 1);
  else if ((event.key === "l" || event.key === "L") && !view.live) goTo(view.lastDay);
});

(async function poll() {
  await oneAtATime(refresh);
  setTimeout(poll, POLL_MS);
})();
