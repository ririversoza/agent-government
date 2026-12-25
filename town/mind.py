"""Subjective experience. Only explicit observations enter a resident's memory."""

import re
from copy import deepcopy
from dataclasses import replace

from town.character import first_words
from town.family import related
from town.world import tidy
from town.weather import day_luck

TRAITS = (
    "generosity honesty ambition empathy courage patience loyalty forgiveness sociability curiosity "
    "discipline materialism dominance adaptability stability risk independence justice confidence"
).split()
VALUES = "fairness loyalty freedom authority compassion honesty survival property equality tradition justice mercy".split()
POLITICS = "power trust equality freedom authority rebellion corruption conviction loyalty".split()
EMOTIONS = (
    "happiness sadness anger fear love grief jealousy greed hatred gratitude guilt shame pride loneliness relief "
    "hope despair envy loyalty outrage curiosity frustration anxiety regret empathy stress"
).split()
BONDS = (
    "affection trust respect attraction loyalty fear resentment jealousy gratitude dependence familiarity".split()
)
REPUTATION = "honesty reliability generosity competence leadership courage fairness credit crime popularity".split()
SKILLS = (
    "farm",
    "forage",
    "cut timber",
    "gather herbs",
    "make tools",
    "heal",
    "shelter",
    "trade",
    "leadership",
    "persuasion",
    "diplomacy",
    "teaching",
    "investigation",
    "law",
    "management",
    "regulation",
)
BASE = {"happiness": 50, "hope": 45, "curiosity": 25}
TEMPERAMENT = {
    "Tamsin": dict(independence=85, discipline=78, patience=65, forgiveness=32, honesty=80, sociability=22),
    "Odo": dict(ambition=88, dominance=77, sociability=83, materialism=64),
    "Wren": dict(empathy=90, justice=87, generosity=80, dominance=26, adaptability=20),
}


def clamp(n):
    return max(0, min(100, round(n)))


def shift(scores, **changes):
    for key, amount in changes.items():
        scores[key] = clamp(scores.get(key, 0) + amount)


def bond(m, name):
    return m["bonds"].setdefault(name, {k: 50 if k in ("trust", "respect") else 0 for k in BONDS})


def standing(m, name):
    return m["reputation"].setdefault(name, {k: 0 if k == "crime" else 50 for k in REPUTATION})


def init(town, person):
    s, name = town.society, person.name
    rng = day_luck(town.seed, person.arrived, name + " personality")
    traits = {k: rng.randint(25, 75) for k in TRAITS}
    traits.update(first_words(person.instructions))
    traits.update(TEMPERAMENT.get(name, {}))
    innate = traits.copy()
    upbringing = s["education"].pop(name, {})
    for k, v in upbringing.get("example", {}).items():
        traits[k] = round((traits[k] * 2 + v) / 3)
    m = dict(
        innate=innate,
        traits=traits,
        values={k: traits.get(k, rng.randint(25, 75)) for k in VALUES},
        politics={k: rng.randint(30, 70) for k in POLITICS},
        faction="",
        bonds={},
        reputation={},
        emotions={k: BASE.get(k, 0) for k in EMOTIONS},
        needs={},
        memories=[],
        beliefs=[],
        strategies={},
        skills=dict.fromkeys(SKILLS, 0),
        practice={},
        goals=[],
        history=[],
        plans=[],
        lessons=[],
        serial=0,
        reserve=4,
        last_company=town.day,
        concerns={},
        identity=list(person.instructions),
    )
    s["minds"][name] = m
    m["skills"].update(upbringing.get("skills", {}))
    for other, trust in upbringing.get("reputation", {}).items():
        if other != name:
            bond(m, other)["trust"] = round(50 + (trust - 50) / 4)
    for custom in upbringing.get("customs", []):
        remember(m, town.day, "tradition", f'My household observed the custom "{tidy(custom)}"', "", 80, "family account")
    for other, (score, why) in person.ties.items():
        shift(bond(m, other), trust=score * 9, resentment=max(0, -score * 9))
        remember(m, town.day, "relationship", why, other, 65, "prior impression")
    if person.partner:
        shift(bond(m, person.partner), affection=60, loyalty=45)
    for text in [person.story, *person.diary, *person.notes]:
        if text:
            remember(m, town.day, "recollection", text, "", 55, "personal notes")
    for text in upbringing.get("stories", []):
        remember(m, town.day, "childhood", text, "", 88, "family account")
    if upbringing:
        shift(m["values"], survival=upbringing.get("scarcity", 0), tradition=8)
    return m


def prepare(town):
    state = dict(
        minds={},
        education={},
        contracts=[],
        resources=dict(soil=95, forest=95, wildlife=95, water=95),
        projects={},
        customs={},
        land={},
        treasury={},
        cases=[],
        alliances={},
        movements={},
        discoveries={},
    )
    state.update(deepcopy(town.society))
    state["minds"] = {n: m for n, m in state["minds"].items() if not m.get("ended")}
    for m in state["minds"].values():
        m["episodes"] = []
        m["decisions"] = []
        # saves from when these were offered: townspeople must find families out for themselves
        m["goals"] = [g for g in m["goals"] if g.get("measure", g["title"]) != "raise a family"]
        m["requests"] = {n: r for n, r in m.get("requests", {}).items() if r["action"] != "marry"}
    town = replace(town, society=state)
    for p in town.people:
        if p.name not in state["minds"]:
            init(town, p)
    return town


def remember(m, day, kind, text, subject="", weight=50, source="observed", unresolved=False):
    m["serial"] += 1
    intensity = max(m["emotions"].values())
    feelings = sorted(m["emotions"].items(), key=lambda pair: -pair[1])[:3]
    entry = dict(
        id=m["serial"],
        day=day,
        kind=kind,
        text=" ".join(text.split())[:240],
        subject=subject,
        weight=weight,
        intensity=intensity,
        emotions=dict(feelings),
        source=source,
        unresolved=unresolved,
        recalled=0,
        last=day,
    )
    m["memories"].append(entry)
    m.setdefault("episodes", []).append(entry)
    if len(m["memories"]) > 96:
        # Keep a recent window alongside salient and unresolved experiences.
        m["memories"].remove(min(m["memories"][:-16], key=lambda e: rank(e, day)))
    return entry


def rank(e, day):
    return (
        e["weight"]
        + e["intensity"] / 8
        + 35 * e["unresolved"]
        + min(12, e["recalled"])
        - min(60, (day - e["last"]) * (101 - e["weight"]) / 60)
    )


def recall(m, day, situation):
    terms = set(re.findall(r"\w{3,}", situation.lower()))

    def relevance(e):
        words = set(re.findall(r"\w{4,}", e["text"].lower()))
        return (
            rank(e, day)
            + 14 * min(4, len(words & terms))
            + 40 * bool(e["subject"] and e["subject"].lower() in situation.lower())
            + 22 * (day == e["day"])
        )

    entries = sorted(m["memories"], key=relevance, reverse=True)[:4]
    for e in entries:
        if e["last"] != day or not e["recalled"]:
            e["last"], e["recalled"] = day, e["recalled"] + 1
    return " | ".join(f"D{e['day']} ({e['source']}) {e['text']}" for e in entries)


def react(m, day, subject="", **feelings):
    shift(m["emotions"], **feelings)
    for key, delta in feelings.items():
        if delta > 0 and subject:
            m["concerns"][key] = subject


def practice(m, skill, day, points=5):
    old = m["skills"][skill]
    m["skills"][skill] = clamp(old + max(1, round(points * (100 - old) / 100)))
    m["practice"][skill] = day


def update_needs(town, p):
    m = town.society["minds"][p.name]
    e, t = m["emotions"], m["traits"]
    m["needs"] = dict(
        food=clamp(p.items.get("food", 0) * 16),
        energy=m["needs"].get("energy", 95),
        safety=clamp(40 + 40 * p.shelter + p.health * 2 - e["fear"] // 2),
        belonging=100 - e["loneliness"],
        affection=max((b["affection"] for b in m["bonds"].values()), default=0),
        respect=clamp(t["confidence"] + e["pride"] - e["shame"]),
        autonomy=100 - e["frustration"],
        purpose=clamp(e["hope"] + 8 * len(m["goals"])),
        competence=max(m["skills"].values()),
        security=clamp(10 * p.items.get("coins", 0)),
        recreation=100 - e["stress"],
        justice=100 - e["outrage"],
        legacy=clamp(30 * sum(p.name in parents for parents in town.lineage.values()) + m["skills"]["teaching"]),
    )


def dawn(town):
    for p in town.people:
        m = town.society["minds"].get(p.name) or init(town, p)
        e, t = m["emotions"], m["traits"]
        for key, value in e.items():
            speed = (
                1
                if key in ("grief", "love", "hatred", "loyalty")
                else 2 + (t["forgiveness"] if key == "anger" else t["stability"]) // 16
            )
            if key in ("stress", "anger", "anxiety", "frustration"):
                speed += m["skills"]["regulation"] // 25
            goal = BASE.get(key, 0)
            e[key] += max(-speed, min(speed, goal - value))
        for skill, last in m["practice"].items():
            if (town.day - last) % 40 == 0:
                shift(m["skills"], **{skill: -1})
        for other, b in m["bonds"].items():
            if town.day % 12 == 0 and town.day - b.get("contact", 0) > 12:
                shift(b, affection=-1, familiarity=-2, resentment=-t["forgiveness"] // 35)
        if m["faction"]:
            peers = town.society["movements"].get(m["faction"], [])
            if len(peers) > 1:
                shift(m["politics"], loyalty=1)
                for other in peers:
                    if other != p.name:
                        shift(bond(m, other), familiarity=1)
        if town.day - m["last_company"] > 3:
            shift(e, loneliness=3 + t["sociability"] // 12)
        if town.day % 10 == 0 and p.items.get("food", 0) > m["reserve"] and e["fear"] < 15:
            m["reserve"] = max(4, m["reserve"] - 1)
        if p.items.get("food", 0) < m["reserve"]:
            react(m, town.day, "low food", anxiety=9, fear=7, greed=t["materialism"] // 10)
        if town.weather in ("storm", "frost", "flood"):
            react(m, town.day, town.weather, fear=12 - t["courage"] // 10)
        if town.day % 10 == 0:
            for title, custom in town.society["customs"].items():
                if p.name in custom["followers"]:
                    react(m, town.day, title, happiness=6, loneliness=-8)
                    remember(m, town.day, "tradition", f'Observed the custom "{tidy(title)}"', "", 60)
        update_needs(town, p)


def company(town, a, b, what="Spent the evening with"):
    m = town.society["minds"][a]
    tie = bond(m, b)
    tie["contact"] = m["last_company"] = town.day
    shift(
        tie,
        affection=13,
        familiarity=9,
        loyalty=6,
        trust=3,
        resentment=-4,
        attraction=0 if related(town, a, b) else 7,
    )
    react(
        m,
        town.day,
        b,
        love=tie["affection"] // 6,
        happiness=10,
        loneliness=-30,
        stress=-12,
        grief=-3,
        loyalty=6,
        sadness=-8,
    )
    remember(m, town.day, "companionship", f"{what} {b}.", b, 42)


def change(town, name, other, delta, why):
    m = town.society.get("minds", {}).get(name)
    if not m or not delta or other == name or not town.person(other):
        return
    b = bond(m, other)
    b["contact"] = town.day
    shift(b, trust=delta * 9, respect=delta * 4, familiarity=6, resentment=-delta * 10, affection=delta * 4)
    if delta > 0:
        shift(b, gratitude=9, loyalty=4, dependence=4)
        react(m, town.day, other, gratitude=16, happiness=8, hope=5, anger=-6, hatred=-4)
        shift(m["traits"], generosity=1)
    else:
        shift(b, fear=6)
        react(m, town.day, other, anger=-delta * 14, sadness=8, hatred=b["resentment"] // 5, outrage=9)
        shift(m["traits"], forgiveness=-1)
    remember(m, town.day, "relationship", why, other, 70, "personal impression")


def claim(m, day, speaker, text, subject, mode="hearsay"):
    trust = 100 if mode == "witness" else bond(m, speaker)["trust"]
    confidence = 100 if mode == "witness" else min(85, 10 + trust // 2 + m["skills"]["investigation"] // 6)
    text = " ".join(text.split())[:200]
    prior = [c for c in m["beliefs"] if c["subject"] == subject and c["source"] != speaker]
    evidence = [c["id"] for c in prior if c["text"] == text]
    doubts = [c["id"] for c in prior if c["text"] != text]
    entry = remember(m, day, "belief", text, subject, 90 if mode == "witness" else 54, mode + " via " + speaker)
    for previous in prior:
        field = "support" if previous["text"] == text else "alternatives"
        previous[field] = (previous[field] + [entry["id"]])[-4:]
        if previous["mode"] != "witness" and field == "support":
            previous["confidence"] = min(90, previous["confidence"] + 5)
    m["beliefs"] = (
        m["beliefs"]
        + [
            dict(
                id=entry["id"],
                day=day,
                subject=subject,
                text=text[:200],
                source=speaker,
                mode=mode,
                confidence=min(100, confidence + 5 * len(evidence)),
                support=evidence[-4:],
                alternatives=doubts[-4:],
                reviewed=day,
            )
        ]
    )[-32:]


def _in_their_words(kind, text, speaker) -> bool:
    """Public lines that carry what someone said are remembered as their words, not as a fact."""
    if kind in ("alliance", "culture", "trial"):
        return '"' in text
    if kind in ("guests", "threat", "peace"):
        return speaker != "Town"
    return kind in ("refusal", "defiance") or kind == "trade" and " accepted: " in text


def observe(town, day, kind, speaker, text, data):
    if kind not in {
        "death",
        "birth",
        "home",
        "law",
        "election",
        "recall",
        "verdict",
        "accusation",
        "theft",
        "trade",
        "refusal",
        "defiance",
        "pledge",
        "culture",
        "project",
        "built",
        "appeal",
        "fire",
        "alliance",
        "trial",
        "deal",
        "arrival",
        "ruling",
        "guests",
        "threat",
        "raid",
        "peace",
        "dice",
        "sudden",
    }:
        return
    for p in town.people:
        m = town.society.get("minds", {}).get(p.name)
        if not m:
            continue
        subject = speaker
        if kind == "accusation":
            if speaker != p.name:
                claim(m, day, speaker, text.partition(": ")[-1], data[0])
                if p.name != data[0]:
                    shift(standing(m, data[0]), popularity=-m["beliefs"][-1]["confidence"] // 20)
            continue
        if kind == "ruling" and "overturned" in text:
            react(m,day,"appeal",relief=10)
        if kind == "death":
            subject = text.split(" the ")[0]
            close = subject in town.lineage.get(p.name, ()) or p.name in town.lineage.get(subject, ())
            loss = max(
                10, m["bonds"].get(subject, {}).get("affection", 0), 85 if close or subject == p.partner else 0
            )
            react(m, day, subject, grief=loss, sadness=loss, loneliness=loss // 2, stress=loss // 3)
            shift(m["values"], loyalty=2)
        if kind == "verdict":
            subject, punishment = data
            if subject == p.name:
                react(m, day, "trial", **({"shame": 40, "stress": 25} if punishment else {"relief": 35}))
                shift(m["politics"], trust=-10 if punishment else 4, rebellion=8 if punishment else -3)
            elif punishment:
                shift(standing(m, subject), crime=12, popularity=-10, reliability=-5)
        if kind == "birth" and p.name in text:
            react(m, day, "family", love=35, happiness=30, hope=20, anxiety=8)
            shift(m["traits"], loyalty=2, discipline=2)
        if kind == "law":
            subject = data["author"]
            if subject == p.name:
                practice(m, "persuasion", day)
                shift(m["emotions"], pride=24)
                shift(m["traits"], confidence=2)
        if kind in ("threat", "raid"):
            react(m, day, "war", fear=14, anxiety=12)
        if kind == "sudden":
            react(m, day, "sudden events", **({"fear": 12, "anxiety": 10} if data["bad"] else {"happiness": 12, "hope": 10}))
        if kind == "peace":
            react(m, day, "war", relief=18)
        if kind == "theft":
            react(m, day, "missing goods", anxiety=7, outrage=10)
        if kind == "trade" and " gives " in text:
            shift(standing(m, speaker), generosity=7, popularity=3)
            if p.name not in text:
                react(m, day, speaker, envy=m["traits"]["materialism"] // 17)
        if kind == "project" and " adds " in text:
            shift(standing(m, speaker), generosity=5, popularity=2)
        if kind == "refusal" and text.startswith(p.name + " offered"):
            react(m, day, speaker, frustration=13, shame=6)
        if kind == "home" and p.name not in text.split(".")[0]:
            for other, b in m["bonds"].items():
                if b["attraction"] > 10 and other in text.split(".")[0]:
                    shift(b, jealousy=20)
                    react(m, day, other, jealousy=25, sadness=15)
        remember(
            m,
            day,
            kind,
            text,
            subject,
            96
            if kind in ("death", "birth", "home") and (p.name in text or subject in m["bonds"])
            else 72
            if kind in ("law", "verdict", "theft", "threat", "raid", "peace", "sudden")
            else 40,
            f"{speaker} said" if _in_their_words(kind, text, speaker) else "public record",
        )
