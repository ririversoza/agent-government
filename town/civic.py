"""Public undertakings, relationships, apprenticeship, social institutions and succession."""

import re
from dataclasses import replace

from town import realm
from town.consequences import appeal
from town.family import related
from town.government import TAKEN
from town.learning import record
from town.mind import (
    bond,
    change,
    claim,
    clamp,
    practice,
    react,
    remember,
    shift,
    standing,
)
from town.pledges import JOBS as WORK
from town.pledges import is_needed, owed
from town.work import trade
from town.world import ITEMS, STORE, add_items, tidy

ACTIONS = (
    "none",
    "promise",
    "hire to build shelter",
    "hire to heal",
    "promise to build shelter",
    "offer to heal for pay",
    "offer to build shelter for pay",
    "pay",
    "forgive debt",
    "request loan",
    "grant loan",
    "extend",
    "apologize",
    "forgive",
    "teach",
    "ask advice",
    "paid training",
    "share",
    "investigate",
    "change job",
    "join",
    "leave",
    "ally",
    "break alliance",
    "found custom",
    "observe custom",
    "buy plot",
    "insure",
    "deposit",
    "withdraw",
    "cooperate",
    "leave business",
    "appeal",
    "admire",
    "mediate",
    "campaign",
    "renounce office",
)
JOBS = {"farmer": "farm", "builder": "cut timber", "doctor": "heal", "hunter": "forage"}


def announce(day, c, event):
    msg = f"{c['by']} → {c['to']}, {owed(c)} by day {c['due']}. {event}."
    day._public("pledge", c["by"], msg, dict(c))
    for p in day.town.people:
        m = day.town.society["minds"][p.name]
        if p.name in (c["by"], c["to"]):
            record(m, day.day, "agreement " + c["id"], msg, contract=c["id"])
            if c["status"] not in ("open", "late"):
                for e in m["memories"]:
                    if e.get("contract") == c["id"]:
                        e["unresolved"] = False
            elif event == "Promised":
                remember(m, day.day, "commitment", msg, c["by"], 90, "agreement", True)["contract"] = c["id"]
        if event in ("Paid", "Done", "Overdue"):
            delta = -10 if event == "Overdue" else 9
            shift(standing(m, c["by"]), reliability=delta, credit=delta, honesty=delta // 2)
            if p.name == c["to"]:
                change(day.town, p.name, c["by"], 1 if delta > 0 else -1, msg)


def may_be_called(town, name: str) -> bool:
    """A group or custom may not carry the name of a person, the clerk, the board, the town or its store."""
    def plain(text):
        return " ".join(re.findall(r"[^\W_]+", text.lower())).removeprefix("the ")
    return plain(name) not in {plain(taken) for taken in (*TAKEN, STORE, *town.names())}


def promise(day, by, to, item, amount, days, origin="personal"):
    s = day.town.society
    if (
        not day.town.person(by)
        or (to != STORE and not day.town.person(to))
        or by == to
        or item not in ITEMS
        or not 1 <= amount <= 20
        or not 1 <= days <= 30
    ):
        return False
    if any(
        c["by"] == by and c["to"] == to and c["item"] == item and c["status"] in ("open", "late")
        for c in s["contracts"]
    ):
        return False
    c = dict(
        id=f"{day.day}.{len(s['contracts']) + 1}",
        by=by,
        to=to,
        item=item,
        left=amount,
        amount=amount,
        day=day.day,
        due=day.day + days,
        status="open",
        origin=origin,
    )
    s["contracts"].append(c)
    announce(day, c, "Promised")
    return True


def enact(day):
    law = day.town.law
    match = re.fullmatch(
        r"give (\d{1,2}) (food|timber|herbs|tools|coins) to (.+) in (\d{1,2}) days", law.rule.strip(" .")
    )
    if match:
        amount, item, to, days = match.groups()
        promise(day, law.author, to, item, int(amount), int(days), "law " + law.title)


def settle(day):
    s = day.town.society
    for c in s["contracts"]:
        if c["status"] not in ("late", "open"):
            continue
        if not day.town.person(c["by"]) or (c["to"] != STORE and not day.town.person(c["to"])):
            c["status"] = "closed"
            announce(day, c, "Party no longer here")
        elif c["item"] in WORK and not is_needed(day.town, c["to"], c["item"]):
            c["status"] = "closed"
            announce(day, c, "No longer needed")
        elif day.day > c["due"] and c["status"] == "open":
            c["status"] = "late"
            announce(day, c, "Overdue")
            m = s["minds"][c["by"]]
            react(m, day.day, c["to"], guilt=m["values"]["honesty"] // 4, shame=10)
            shift(m["traits"], honesty=-1)
    s["contracts"] = [c for c in s["contracts"] if c["status"] in ("open", "late") or c["due"] >= day.day - 30]


def act(day, name, reply):
    action = reply.get("initiative", "none")
    if action == "none":
        return
    other, item = reply["with_person"], reply["resource"]
    amount, days = reply["quantity"], reply["within"]
    s = day.town.society
    m = s["minds"][name]
    p, q = day.town.person(name), day.town.person(other)
    topic = tidy(reply["topic_detail"])[:55]
    skill = reply["skill"]

    def public(msg, kind="alliance"):
        day._public(kind, name, f"{name} {msg}.")
        record(m, day.day, action, msg)

    if action == "campaign":
        if topic:
            public(f'campaigns with the words "{topic}"')
            practice(m, "persuasion", day.day)
            shift(m["politics"], power=3)
            shift(m["traits"], ambition=1)
        return
    if action == "renounce office":
        from town.justice import without_posts

        after = realm.renounce(day.town, name) if realm.of(day.town) else day.town
        if name not in realm.rulers(day.town):
            after = replace(after, law=without_posts(after.law, name))
        if after != day.town:
            day.town = after
            shift(m["politics"], power=-6)
            public("voluntarily stepped down from office")
        return
    if action == "appeal":
        return appeal(day, name, topic)
    if action == "promise":
        return promise(day, name, other, item, amount, days)
    if action in ("pay", "forgive debt", "extend"):
        by, to = (name, other) if action == "pay" else (other, name)
        between = [c for c in s["contracts"] if (c["by"], c["to"]) == (by, to) and c["status"] in ("open", "late")]
        # work cannot be handed over like goods, but it can be forgiven or given more time
        for c in [c for c in between if c["item"] == item] or [c for c in between if c["item"] in WORK and action != "pay"]:
            if action == "pay":
                n = min(amount, c["left"], p.items.get(item, 0))
                if not n:
                    return
                day.town = trade(day.town, name, other, {item: n}, {})
                c["left"] -= n
                if not c["left"]:
                    c["status"] = "paid"
                    shift(m["traits"], honesty=2)
                announce(day, c, "Partial payment" if c["left"] else "Paid")
            elif action == "extend":
                c.update(due=c["due"] + days, status="open")
                announce(day, c, "Extension")
            else:
                c["status"] = "forgiven"
                announce(day, c, "Forgiven")
            return
    if action == "change job":
        for job, key in JOBS.items():
            if key == skill and m["skills"][key] >= 40 and job != p.job:
                day.town = day.town.with_person(replace(p, job=job))
                public("now works as a " + job)
    if action in ("join", "leave"):
        old = m["faction"]
        if action == "join" and not may_be_called(day.town, topic) or action == "leave" and not old:
            return
        if old:
            s["movements"][old].remove(name)
        m["faction"] = topic if action == "join" else ""
        if m["faction"]:
            s["movements"].setdefault(topic, []).append(name)
        public(f'joined the group "{topic}"' if m["faction"] else f'left the group "{tidy(old)}"')
    if action in ("found custom", "observe custom") and may_be_called(day.town, topic):
        if action == "found custom":
            s["customs"].setdefault(topic, dict(founder=name, since=day.day, followers=[]))
        c = s["customs"].get(topic)
        if c and name not in c["followers"]:
            c["followers"].append(name)
            shift(m["values"], tradition=3)
            public(f'observes the custom "{topic}"', "culture")
    if action == "buy plot" and name not in s["land"] and len(s["land"]) < 5 and p.items.get("coins", 0) >= 8:
        day.town = trade(day.town, name, STORE, {"coins": 8}, {})
        s["land"][name] = day.day
        public("bought a farm plot for 8 coins", "project")
    if action == "withdraw" or action in ("insure", "deposit") and "bank" in s["projects"]:     # savings outlast the building
        bank = s["treasury"]
        key = "#insurance" if action == "insure" else name
        n = 2 if action == "insure" else amount
        if action == "withdraw":
            if bank.get(key, 0) < n:
                return
            n = -n
        if p.items.get("coins", 0) < n or (action == "insure" and m.get("insured", 0) >= day.day):
            return
        bank[key] = bank.get(key, 0) + n
        money(day, name, -n)
        if action == "insure":
            m["insured"] = day.day + 15
        public(f"used bank service {action} for {abs(n)} coins", "project")
    if action == "investigate":
        practice(m, "investigation", day.day)
        for b in m["beliefs"]:
            if b["subject"] == other and b["mode"] != "witness":
                b.update(
                    reviewed=day.day,
                    confidence=clamp(
                        20 + bond(m, b["source"])["trust"] // 2 + 8 * len(b["support"]) - 5 * len(b["alternatives"])
                    ),
                )
        record(m, day.day, "reviewed testimony", other)
    if not q or q == p:
        return
    peer = s["minds"][other]
    if action.startswith("hire to "):
        from town import hire

        return hire.hire(day, name, other, "heal" if action.endswith("heal") else "shelter", days, {item: amount})
    if action in ("offer to heal for pay", "offer to build shelter for pay"):
        from town import hire

        return hire.sell(day, name, other, "heal" if "heal" in action else "shelter", days, {item: amount})
    if action == "promise to build shelter":
        from town import hire

        return hire.promise(day, name, other, "shelter", days)
    if action == "admire" and not related(day.town, name, other):
        shift(bond(m, other), attraction=14, affection=5)
        react(m, day.day, other, love=7)
        remember(m, day.day, "admiration", f"I privately admire {other}.", other, 65)
        record(m, day.day, "private admiration", other)
    if action == "mediate":
        parties = [n for n in day.town.names() if n == topic and n not in (name, other)]
        if parties:
            for one, two in ((other, topic), (topic, other)):
                side = s["minds"][one]
                if bond(side, name)["trust"] >= 45:
                    shift(bond(side, two), resentment=-(3 + m["skills"]["diplomacy"] // 10))
            practice(m, "diplomacy", day.day)
            public(f"mediated between {other} and {topic}")
    if action in ("request loan", "ask advice", "paid training", "ally", "cooperate"):
        m.setdefault("requests", {})[other] = dict(
            day=day.day, action=action, item=item, amount=amount, days=days, skill=skill
        )
        public(f"asks {other} for {action} ({amount} {item}, {days} days, {skill})")
    request = peer.get("requests", {}).get(name, {})
    if day.day - request.get("day", -100) > 5:
        request = {}
    if action == "grant loan" and request.get("action") == "request loan" and request["item"] == item:
        if request["amount"] == amount and request["days"] == days and p.items.get(item, 0) >= amount:
            if promise(day, other, name, item, amount, days, "loan"):
                day.town = trade(day.town, name, other, {item: amount}, {})
                peer["requests"].pop(name)
                public(f"lent {amount} {item} to {other}", "trade")
    if action in ("ally", "cooperate") and request.get("action") == action:
        key = "|".join(sorted((name, other)))
        s["alliances"][key] = action
        for one, two in ((m, other), (peer, name)):
            shift(bond(one, two), loyalty=15, respect=6)
            one["requests"].pop(two, None)
        public(f"formed a {'political alliance' if action == 'ally' else 'cooperative'} with {other}")
    if action in ("break alliance", "leave business"):
        key = "|".join(sorted((name, other)))
        if s["alliances"].pop(key, None):
            change(day.town, other, name, -1, "ended our pact")
            public("ended a pact with " + other)
    if action == "teach" and m["skills"][skill] > peer["skills"][skill]:
        if request.get("action") == "paid training" and request["skill"] == skill:
            if q.items.get("coins", 0) < request["amount"]:
                return
            day.town = trade(day.town, other, name, {"coins": request["amount"]}, {})
            peer["requests"].pop(name)
        practice(peer, skill, day.day, 4 + m["skills"]["teaching"] // 10 + 4 * ("school" in s["projects"]))
        practice(m, "teaching", day.day)
        bond(peer, name)["mentor"] = True
        change(day.town, other, name, 1, "taught me " + skill)
        public(f"taught {skill} to {other}")
    if action in ("apologize", "forgive"):
        practice(m, "diplomacy", day.day)
        if action == "forgive":
            shift(bond(m, other), resentment=-30)
            react(m, day.day, other, anger=-20, hatred=-15)
        else:
            shift(peer["emotions"], anger=-peer["traits"]["forgiveness"] // 6)
            shift(m["emotions"], guilt=-10)
        public(f"chose to {action} in a dispute with {other}")
    if action == "share" and topic:
        claim(peer, day.day, name, topic, name)
        record(m, day.day, "private advice", topic, target=other)
        day._private("whisper", name, f"To {other}: {topic}", other)


def money(day, name, n):
    p = day.town.person(name)
    day.town = day.town.with_person(replace(p, items={**p.items, "coins": p.items.get("coins", 0) + n}))


def generations(day):
    town, s = day.town, day.town.society
    for child in town.children:
        edu = s["education"].setdefault(child.name, dict(skills={}, example={}, stories=[], scarcity=0))
        for parent in child.parents:
            p = town.person(parent)
            if not p:
                continue
            m = s["minds"][parent]
            if p.items.get("food", 0) < 3:
                edu["scarcity"] = min(15, edu["scarcity"] + 1)
            if day.day % 10:
                continue
            edu["customs"] = list(
                dict.fromkeys(
                    edu.get("customs", []) + [k for k, c in s["customs"].items() if parent in c["followers"]]
                )
            )[-5:]
            for other, b in m["bonds"].items():
                edu.setdefault("reputation", {})[other] = b["trust"]
            for k, v in m["traits"].items():
                edu["example"][k] = (edu["example"].get(k, v) + v) // 2
            skill = max(m["skills"], key=m["skills"].get)
            old = edu["skills"].get(skill, 0)
            edu["skills"][skill] = max(old, min(m["skills"][skill], 35, old + 1 + ("school" in s["projects"])))
            stories = [x["text"] for x in m["memories"] if x["source"] == "public record"]
            if stories:
                edu["stories"] = (edu["stories"] + [parent + " recalled " + stories[-1]])[-5:]
    for p in town.people:
        m = s["minds"][p.name]
        if m.get("insured", 0) >= day.day and p.health < 6:
            n = min(4, s["treasury"].get("#insurance", 0))
            if n:
                money(day, p.name, n)
                s["treasury"]["#insurance"] -= n
                m["insured"] = 0
                day._public("project", p.name, f"{p.name} received {n} insurance coins.")
    for name in sorted(set(s["minds"]) - set(town.names())):
        m = s["minds"][name]
        if m.get("ended"):
            continue
        m["ended"] = day.day
        owned = s["land"].pop(name, None)
        savings = s["treasury"].pop(name, 0)
        deceased = next((person for person, _, _ in day.died if person.name == name), None)
        if deceased and (savings or owned is not None):
            heirs = [deceased.partner, *(n for n, parents in town.lineage.items() if name in parents)]
            heir = next((n for n in heirs if town.person(n)), STORE)
            if heir == STORE:
                day.town = replace(day.town, store=add_items(day.town.store, {"coins": savings}))
            else:
                money(day, heir, savings)
                if owned is not None:
                    s["land"].setdefault(heir, day.day)
            record(m, day.day, "estate", f"{savings} bank coins to {heir}. Plot ownership reviewed.")
        elif savings:       # banished: it goes with them, like the coins they carry
            record(m, day.day, "savings", f"Left with {savings} coins from the bank.")
        for group in s["customs"].values():
            if name in group["followers"]:
                group["followers"].remove(name)
        for group in s["movements"].values():
            if name in group:
                group.remove(name)
        for key in list(s["alliances"]):
            if name in key.split("|"):
                del s["alliances"][key]
    s["movements"] = {k: v for k, v in s["movements"].items() if v}
