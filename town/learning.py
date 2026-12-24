"""Predictions, feedback, personal goals and bounded recall for the next decision."""

from town.mind import (
    clamp,
    practice,
    react,
    recall,
    remember,
    shift,
    standing,
    update_needs,
)
from town.weather import season_of

GOALS = (
    "keep",
    "abandon",
    "eat well",
    "build reserves",
    "own a shelter",
    "save 50 coins",
    "master a skill",
    "lead town",
    "teach successors",
    "support the store",
    "repair trust",
    "personal",
)
HORIZONS = ("immediate", "short", "medium", "lifetime", "legacy")


def record(m, day, action, outcome, **details):
    row = dict(day=day, action=action, outcome=outcome, **details)
    m["history"] = (m["history"] + [row])[-36:]
    m.setdefault("decisions", []).append(row)
    return row


def predict(m, day, action, chance, reason, weather):
    context = action + " in " + weather
    stat = m["strategies"].get(context, {})
    prior = round(100 * (1 + stat.get("wins", 0)) / (2 + stat.get("attempts", 0)))
    m["forecast"] = dict(
        action=action,
        day=day,
        chance=chance if chance >= 0 else prior,
        reason=reason[:140],
        context=context,
        prior=prior,
    )


def learn(m, day, context, success):
    stat = m["strategies"].setdefault(context, dict(attempts=0, wins=0, last=day))
    stat.update(attempts=stat["attempts"] + 1, wins=stat["wins"] + int(success), last=day)
    if len(m["strategies"]) > 64:
        del m["strategies"][min(m["strategies"], key=lambda k: m["strategies"][k]["last"])]


def lesson(m, day, text, source):
    m["lessons"] = [x for x in m["lessons"] if x["text"] != text][-11:] + [dict(day=day, text=text, source=source)]


def outcomes(town, works, reports):
    day = town.day
    for r in reports:
        m = town.society["minds"][r.name]
        work = works[r.name]
        done = r.completed
        safe = done and not (r.hunger_harm or r.weather_harm or r.died)
        forecast = m.pop("forecast", dict(action=work.kind, chance=50, context=work.kind, reason="fallback"))
        learn(m, day, forecast["context"], safe)
        record(
            m,
            day,
            work.kind,
            r.text(),
            forecast=forecast,
            success=safe,
            error=abs(100 * int(safe) - forecast["chance"]),
            health=r.change,
            target=work.target,
            chain=f"work:{day}:{r.name}",
        )
        m["ate_well"] = not r.hunger_harm
        if done and work.kind in ("farm", "forage", "cut timber", "gather herbs", "make tools"):
            output = r.produced
            fact = m.setdefault("knowledge", {}).setdefault(
                f"{work.kind} during {town.weather}", {"count": 0, "total": 0}
            )
            fact.update(count=fact["count"] + 1, total=fact["total"] + output, last=day)
        if done and work.kind in m["skills"]:
            practice(m, work.kind, day)
        if done and work.target and work.target != r.name:
            target = town.society["minds"][work.target]
            record(target, day, "received help", r.did, by=r.name)
            shift(standing(target, r.name), competence=6, generosity=4)
        if safe:
            shift(m["emotions"], relief=6, happiness=4, hope=4, pride=3, stress=-4)
            practice(m, "management", day, 2)
            if m["strategies"][forecast["context"]]["wins"] == 3:
                lesson(m, day, f"Three safe days choosing {forecast['context']}.", "work reports")
        else:
            react(m, day, work.kind, frustration=14, regret=forecast["chance"] // 3, stress=18, despair=9, hope=-8)
            shift(m["traits"], adaptability=1, confidence=-1)
        if r.hunger_harm:
            react(m, day, "hunger", fear=32, sadness=16, greed=11)
            m["reserve"] = min(18, m["reserve"] + 2)
            shift(m["values"], survival=3, equality=2)
            shift(m["politics"], trust=-6, rebellion=4, equality=4)
            shift(m["traits"], materialism=2, risk=-2)
            lesson(
                m,
                day,
                "Keep timber to cook with. I had food and could not cook it." if r.uncooked else
                f"Keep {m['reserve']} food before trading. I went hungry in {season_of(day)}.",
                "missed meal",
            )
        if r.sick_harm:
            react(m, day, "illness", fear=14, sadness=10, stress=10)
            lesson(m, day, "Keep a herb. I was ill, and care ends an illness sooner.", "illness")
        if r.weather_harm:
            lesson(m, day, "Prepare shelter for storms and timber for frost.", "weather injury")
            shift(m["traits"], discipline=2)
        if work.kind == "rest" and done:
            practice(m, "regulation", day)
            shift(m["emotions"], stress=-18, anxiety=-12, anger=-10, sadness=-8)
        shift(m["needs"], energy=30 if work.kind == "rest" else -4)
        if m["needs"]["energy"] < 25:
            shift(m["emotions"], stress=9)
        remember(m, day, "work", town.weather + " · " + r.text(), work.target or "", 36 if safe else 85)
        if town.person(r.name):
            update_needs(town, town.person(r.name))
        for who in town.people:
            observer = town.society["minds"][who.name]
            if done and r.name != who.name and safe and work.kind in observer["skills"]:
                if (
                    m["skills"][work.kind] >= observer["skills"][work.kind] + 15
                    and observer["traits"]["curiosity"] >= 45
                ):
                    practice(observer, work.kind, day, 1)
                    remember(
                        observer, day, "observation", f"I learned by watching {r.name} {work.kind}.", r.name, 46
                    )
            if r.hunger_harm and who.name != r.name:
                react(observer, day, r.name, empathy=observer["traits"]["empathy"] // 6)
            if town.law.leader and town.person(town.law.leader):
                shift(standing(observer, town.law.leader), leadership=-5 if r.hunger_harm else 1)
                if r.hunger_harm and who.name == r.name:
                    react(observer, day, town.law.leader, outrage=10)
                    remember(
                        observer,
                        day,
                        "leadership",
                        f"I went hungry under {town.law.leader}. Cause uncertain.",
                        town.law.leader,
                        78,
                        "personal impression",
                    )


def reflect(town, p, reply):
    m, day = town.society["minds"][p.name], town.day
    principle = reply.get("principle", "none")
    if principle != "none" and reply.get("reconsider") in ("reinforced", "challenged"):
        delta = 2 if reply["reconsider"] == "reinforced" else -2
        shift(m["values"], **{principle: delta})
        if principle in m["politics"]:
            shift(m["politics"], **{principle: delta})
        if principle in m["traits"]:
            shift(m["traits"], **{principle: delta // 2})
        record(m, day, "reconsidered " + principle, reply["reconsider"] + " · " + reply["review"][:120])
    choice = reply.get("goal", "keep")
    if choice == "personal" and not reply.get("ambition", "").strip():
        choice = "keep"
    if choice == "repair trust" and not town.person(reply["about"]):
        choice = "keep"
    if choice == "abandon" and m["goals"]:
        record(m, day, "abandoned", m["goals"].pop(0)["title"])
    elif choice in GOALS[2:] and not any(g.get("measure", g["title"]) == choice for g in m["goals"]):
        horizon = reply["horizon"]
        due = (1, 7, 30, 300, 600)[HORIZONS.index(horizon)]
        title = " ".join(reply["ambition"].split())[:90] if choice == "personal" else choice
        m["goals"].append(
            dict(
                title=title,
                measure=choice,
                priority=reply["priority"],
                horizon=horizon,
                motive=" ".join(reply["motive"].split())[:100],
                day=day,
                due=day + due,
                target=reply["about"],
                progress=0,
            )
        )
        m["goals"].sort(key=lambda g: -g["priority"])
        if len(m["goals"]) > 5:
            record(m, day, "shelved", m["goals"].pop()["title"])
    for goal in list(m["goals"]):
        progress = {
            "eat well": 100 * int(m.get("ate_well", False)),
            "build reserves": 100 * p.items.get("food", 0) / m["reserve"],
            "own a shelter": 100 * p.shelter,
            "save 50 coins": 2 * p.items.get("coins", 0),
            "master a skill": max(m["skills"].values()),
            "lead town": 100 * (town.law.leader == p.name or p.name in town.law.council),
            "teach successors": m["skills"]["teaching"] * 4,
            "support the store": 10 * p.given,
            "repair trust": m["bonds"].get(goal["target"], {}).get("trust", 0) * 1.25,
        }
        measure = goal.get("measure", goal["title"])
        goal["progress"] = (
            reply.get("self_assessment", goal["progress"]) if measure == "personal" else clamp(progress[measure])
        )
        if goal["progress"] == 100 or day >= goal["due"]:
            achieved = goal["progress"] == 100
            status = "self-reported completion" if measure == "personal" else "achieved"
            record(m, day, status if achieved else "expired", goal["title"], goal=goal)
            shift(m["emotions"], pride=20 if achieved else 0, regret=0 if achieved else 12)
            m["goals"].remove(goal)
    m["goals"].sort(key=lambda g: -g["priority"])
    if reply.get("lesson", "").strip().lower() not in ("", "none"):
        lesson(m, day, " ".join(reply["lesson"].split())[:150], "personal hypothesis")
    m["plans"] = (
        m["plans"]
        + [
            dict(
                day=day,
                reflection=reply.get("review", "")[:200],
                plan=" ".join(reply.get("tomorrow", "").split())[:120],
            )
        ]
    )[-6:]
    if p.name == town.law.leader or p.name in town.law.council:
        practice(m, "leadership", day)
        if day % 5 == 0:
            shift(m["traits"], dominance=1, confidence=1)
            shift(m["values"], authority=1, freedom=-1 if m["traits"]["dominance"] > 65 else 1)
            shift(m["politics"], power=2, corruption=1 if m["values"]["honesty"] < 50 else -1)
    if day % 7 == 0:
        for key in ("generosity", "honesty", "loyalty", "justice"):
            shift(m["values"], **{key: (m["traits"][key] > 60) - (m["traits"][key] < 40)})
    update_needs(town, p)


def top(scores, n=5, low=False):
    return ", ".join(f"{k} {v}" for k, v in sorted(scores.items(), key=lambda pair: pair[1], reverse=not low)[:n])


def context(town, name, task):
    s, day = town.society, town.day
    m = s.get("minds", {}).get(name)
    if not m:
        return ""
    terms = task[:400] + " " + season_of(day) + " " + town.weather
    today = [g["title"] + f" {g['progress']}% by day {g['due']}" for g in m["goals"]]
    people = sorted(
        (n for n in town.names() if n != name),
        key=lambda n: (n in terms, m["bonds"].get(n, {}).get("familiarity", 0)),
        reverse=True,
    )
    ties = []
    for n in people[:4]:
        b, rep = m["bonds"].get(n, {}), m["reputation"].get(n, {})
        ties.append(
            f"{n}: trust {b.get('trust', 50)}, affection {b.get('affection', 0)}, resentment {b.get('resentment', 0)}, "
            f"reliability {rep.get('reliability', 50)}, leadership {rep.get('leadership', 50)}"
        )
    stats = sorted(
        m["strategies"].items(), key=lambda pair: (town.weather in pair[0], pair[1]["last"]), reverse=True
    )
    beliefs = [f"{b['source']} ({b['confidence']}%): {b['text'][:90]}" for b in m["beliefs"][-3:]]
    debts = [
        f"{c['by']} owes {c['to']} {c['left']} {c['item']} by D{c['due']} ({c['status']})"
        for c in s["contracts"]
        if c["status"] in ("open", "late") and name in (c["by"], c["to"])
    ]
    facts = [
        f"{key}: mean {v['total'] / v['count']:.1f} over {v['count']} days"
        for key, v in m.get("knowledge", {}).items()
        if town.weather in key
    ]
    return "\n".join(
        [
            "Your private perspective. Feelings can conflict. Judge claims for yourself. Use experience to choose.",
            f"Emotions: {top(m['emotions'], 7)}. Unmet needs: {top({k: v for k, v in m['needs'].items() if k != 'legacy'}, 4, True)}.",
            f"Character: {top(m['traits'])}. Values: {top(m['values'])}. Politics: {top(m['politics'])}.",
            f"Bank savings: {s['treasury'].get(name, 0)}. Insured through day {m.get('insured', 0)}.",
            f"Goals: {today}. Previous plan: {m['plans'][-1]['plan'] if m['plans'] else ''}",
            "Current concerns: "
            + ", ".join(f"{k} about {v}" for k, v in m["concerns"].items() if m["emotions"][k] > 15)[:220],
            "Pacts: " + str({k: v for k, v in s["alliances"].items() if name in k.split("|")})[:160],
            "Incoming requests: "
            + str(
                {
                    n: peer["requests"][name]
                    for n, peer in s["minds"].items()
                    if name in peer.get("requests", {}) and day - peer["requests"][name]["day"] <= 5
                }
            )[:320],
            "Obligations: " + " | ".join(debts[:6]),
            "Relationships: " + " | ".join(ties),
            "Claims: " + " | ".join(beliefs),
            "Recalled: " + recall(m, day, terms)[:720],
            "Last forecast check: "
            + next(
                (
                    f"{h['action']} expected {h['forecast']['chance']}%, "
                    f"{'succeeded' if h['success'] else 'missed'}"
                    for h in reversed(m["history"])
                    if "forecast" in h
                ),
                "none",
            ),
            "Recent results: "
            + " | ".join(
                h["action"] + " " + h["outcome"][:80] for h in m["history"][-4:] if h["action"] != "private ballot"
            ),
            f"Skills: {top(m['skills'])}. Your preferred food reserve: {m['reserve']}.",
            "Lessons (tentative): " + " | ".join(l["text"] for l in m["lessons"][-3:]),
            "Observed production: " + " | ".join(facts[:5]),
            "Successful outcomes: " + ", ".join(f"{k} {v['wins']}/{v['attempts']}" for k, v in stats[:5]),
            f"Environment /100, under 45 gives smaller harvests: {s['resources']}. Public works: {s['projects']}. Land: {s['land']}.",
            f"Political groups, by the names their members chose: {s['movements']}. Your group: {m['faction']}. Customs: {list(s['customs'])[-4:]}",
        ]
    )[:5400]
