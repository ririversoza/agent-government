"""Other towns: their delegates, what they think of this town, and war. Pure rules: no model here.

A visit is judged by what was done for the guests, and a little by what was said to them. A town that thinks badly enough of this
one first sends a threat. It raids only some days later, and stops as soon as it is paid or its delegates are treated well.
"""
from dataclasses import replace

from town.agents_file import folder_name
from town.weather import day_luck
from town.world import ITEMS, STORE, Town, add_items, bury, is_day_off, listing

KEY, COMING = "abroad", "visits_coming"         # the second is the clerk's secret until its day comes
MOST_GUESTS, LONGEST_STAY, MOST_WAITING = 3, 3, 3
GUEST_FOOD = 2                  # each guest eats this much a day
GIFT, LARGEST_GIFT = 6, 12      # a town that likes this one brings more
BEST, WORST = 10, -10
WAR_AT = -5                     # a town that thinks this badly of us sends a threat
AFTER_PEACE = -2
MOST_OPINION = 2                # the most that a delegate's own view of the talks can add or take away
GRACE_DAYS = 3                  # days to make peace between the threat and the first raid
RAID_EVERY, MOST_RAIDS = 3, 3
LEAST_TRIBUTE = 8
PAYS_IN = ("food", "timber", "coins")
HARM_HELD, HARM_BEATEN = 1, 3   # health each defender loses if they hold, and if they are too few
LOOT = 3                        # food, and timber, that each raider nobody stopped takes from the common store
DEFEND = "defend the town"
HISTORY_KEPT = 8
WELL_TREATED = 3                # points for deeds, in one visit, that end a war whatever went before
NO_NAME = ("", "nobody", "none", "any", "anyone", "unknown", "nothing", "no name")
OTHER_TOWNS = ("Highmere", "Saltford", "Oxbarrow", "Thornwick", "Eastmarch", "Dunholt", "Millbeck", "Greyhaven")
GUEST_NAMES = ("Ambrose", "Beatrix", "Casimir", "Delphine", "Evander", "Floria", "Gideon", "Honora", "Ignace", "Junia", "Konrad", "Lavinia",
               "Matthias", "Nerissa", "Osric", "Philippa", "Quentin", "Rosamund", "Sebastian", "Theodora", "Ulric", "Verena", "Walburga", "Zacharias")
MANNERS = ("polite but easily offended", "warm and curious", "dry, exact and hard to impress", "proud, and fond of ceremony",
           "blunt, with little patience for flattery", "cheerful, and a little nosy", "quiet, and quick to notice what is not said")
PURPOSE = "to learn who leads this town, who would lead it after them, and whether it can be trusted"


def _state(town: Town) -> dict:
    return {"towns": {}, "visit": None, "met": [], **(town.society or {}).get(KEY, {})}


def _save(town: Town, **change) -> Town:
    return replace(town, society={**town.society, KEY: {**_state(town), **change}})


def towns(town: Town) -> dict:
    """{name: {"standing", "history", "war"}} for every town whose delegates have been here."""
    return _state(town)["towns"]


def _with_town(town: Town, name: str, **change) -> Town:
    known = {"standing": 0, "history": [], "war": None, **towns(town).get(name, {})}
    return _save(town, towns={**towns(town), name: {**known, **change}})


def standing(town: Town, name: str) -> int:
    return towns(town).get(name, {}).get("standing", 0)


def word_for(points: int) -> str:
    return "a friend" if points >= 5 else "friendly" if points > 0 else "neither friend nor enemy" if points == 0 else "cold" if points > WAR_AT else "an enemy"


# --- visits -----------------------------------------------------------------------------------------------

def visit(town: Town) -> dict | None:
    return _state(town)["visit"]


def guests(town: Town) -> list:
    return [guest["name"] for guest in (visit(town) or {}).get("guests", [])]


def names_met(town: Town) -> list:
    """Every guest there has ever been, so that nobody who moves in or is born can be mixed up with one."""
    return _state(town)["met"]


def _clean(text: str, longest: int) -> str:
    return " ".join("".join(c for c in str(text) if c.isalpha() or c in " '-").split())[:longest].strip()


def _key(name: str) -> str:
    return folder_name(name).lower()


def _without(name: str, *starts) -> str:
    """The name without any of these words in front of it."""
    for start in starts:
        if name.lower().startswith(start + " "):
            return _without(name[len(start) + 1:], *starts)
    return name


def _origin(town: Town, wished: str, luck) -> str:
    """The town that a notice names, or one that is made up."""
    name = _without(_clean(wished, 40), "the", "a", *(f"{place} of" for place in ("town", "city", "village", "land", "kingdom")))[:24].strip()
    waiting = [plan["from"] for plan in (town.society or {}).get(COMING, ())]
    known = {other.lower(): other for other in (*OTHER_TOWNS, *waiting, *towns(town))}
    taken = {n.lower() for n in (*town.names(), STORE, "town", "clerk")}
    if name.lower() in (*NO_NAME, "nowhere", "another town", "other town", "town") or name.lower() in taken:
        return luck.choice([other for other in OTHER_TOWNS if other not in towns(town)] or OTHER_TOWNS)
    return known.get(name.lower(), name[0].upper() + name[1:])


def plan_visit(town: Town, day: int, origin: str, count: int, stay: int, gift: str, purpose: str, name: str = "") -> tuple:
    """The clerk's hidden choice. Returns (town, the plan, or None if too many are already on their way)."""
    waiting = list((town.society or {}).get(COMING, ()))
    if len(waiting) >= MOST_WAITING:
        return town, None
    luck = day_luck(town.seed, day, f"delegates {len(waiting)}")
    wants = " ".join(str(purpose).replace('"', "'").split())[:160].rstrip(". ")
    place, called = _origin(town, origin, luck), _without(_clean(name, 24), "the")[:20].strip()
    called = "" if called.lower() in NO_NAME or _key(called) == _key(place) else called
    plan = {"day": day, "from": place, "count": max(1, min(count, MOST_GUESTS)), "stay": max(1, min(stay, LONGEST_STAY)),
            "gift": gift if gift in (*ITEMS, "none") else luck.choice(PAYS_IN), "name": called,
            "purpose": PURPOSE if wants.lower() in ("", "none", "nothing", "unknown", "any") else wants}
    return replace(town, society={**town.society, COMING: [*waiting, plan]}), plan


def arrive(town: Town, day: int) -> tuple:
    """The next delegates who are due, one town at a time. Returns (town, did they come?)."""
    waiting = list((town.society or {}).get(COMING, ()))
    plan = next((plan for plan in sorted(waiting, key=lambda plan: plan["day"]) if plan["day"] <= day), None)
    if visit(town) or not plan:
        return town, False
    waiting.remove(plan)
    luck = day_luck(town.seed, day, "guests")
    used = {_key(n) for n in (*town.names(), *names_met(town), *(c.name for c in town.children), *(d[0] for d in town.dead), *(g[0] for g in town.gone),
                                *town.lineage, *towns(town), plan["from"], STORE, "Clerk", "Town", "Notice board", "nobody", "everyone")}
    free, turn = [], 1
    while len(free) < plan["count"]:        # after two dozen guests the names start again, with a number
        free += [name for name in (f"{name} {turn}" if turn > 1 else name for name in GUEST_NAMES) if _key(name) not in used]
        turn += 1
    names = luck.sample(free, plan["count"])
    if plan["name"] and _key(plan["name"]) not in used:
        names = [plan["name"], *(n for n in names if _key(n) != _key(plan["name"]))][:plan["count"]]
    come = [{"name": name, "manner": manner, "items": {"food": 4, "coins": 4}} for name, manner in zip(names, luck.sample(MANNERS, len(names)))]
    amount = min(LARGEST_GIFT, GIFT + max(0, standing(town, plan["from"])))
    gift = {} if plan["gift"] == "none" else {plan["gift"]: amount}
    town = _with_town(replace(town, society={**town.society, COMING: waiting}, store=add_items(town.store, gift)), plan["from"])
    return _save(town, met=[*names_met(town), *names], visit={
        "from": plan["from"], "since": day, "until": day + plan["stay"] - 1, "purpose": plan["purpose"], "guests": come, "gift": gift,
        "days": 0, "fed": 0, "warmed": 0, "returned": 0, "stolen": 0}), True


def host(town: Town, leader: str | None, keeper: str | None) -> str:
    """Who speaks for the town: its leader or crown, else the storekeeper, else whoever has lived here longest."""
    return leader or keeper or min(town.people, key=lambda p: (p.arrived, p.name)).name


def meal(town: Town) -> int:
    return GUEST_FOOD * len(guests(town))


def take(town: Town, giver: str, items: dict) -> Town:
    """Things that leave the common store, or one person, for another town. The caller checks that they are there."""
    less = {item: -n for item, n in items.items()}
    if giver == STORE:
        return replace(town, store=add_items(town.store, less))
    person = town.person(giver)
    return town.with_person(replace(person, items=add_items(person.items, less)))


def treated(town: Town, **count) -> Town:
    """Add to what has been done for the guests."""
    now = visit(town)
    return _save(town, visit={**now, **{what: now[what] + n for what, n in count.items()}})


def belongings(town: Town, name: str) -> dict:
    return next((guest["items"] for guest in (visit(town) or {}).get("guests", []) if guest["name"] == name), {})


def rob(town: Town, name: str, item: str, amount: int) -> Town:
    now = visit(town)
    robbed = [{**g, "items": add_items(g["items"], {item: -amount})} if g["name"] == name else g for g in now["guests"]]
    return _save(town, visit={**now, "guests": robbed, "stolen": now["stolen"] + 1})


def reception(stay: dict) -> list:
    """What was done for the guests, as [(points, what)]. How long they stayed makes no difference."""
    def every(count, always, sometimes, never, what):
        return (always, f"{what} every day") if count >= stay["days"] else (sometimes, f"{what} on some days") if count else (never, f"never {what}")
    facts = [every(stay["fed"], 2, 0, -3, "given supper"), every(stay["warmed"], 1, 0, -2, "given a place at a fire")]
    if stay["returned"]:
        facts.append((2 if stay["returned"] >= 3 else 1, "given something to take home"))
    if stay["stolen"]:
        facts.append((-4 if stay["stolen"] == 1 else -6, "robbed"))
    return facts


def leave(town: Town, opinions: list, day: int) -> tuple:
    """The guests go home and their town makes up its mind. Returns (town, points before, points after, facts)."""
    stay, facts = visit(town), reception(visit(town))
    name, before = stay["from"], standing(town, stay["from"])
    said = round(sum(opinions) / len(opinions)) if opinions else 0
    said = max(-MOST_OPINION, min(MOST_OPINION, said))
    by_facts = before + sum(points for points, _ in facts)
    after = by_facts + said
    if by_facts > WAR_AT:
        after = max(after, WAR_AT + 1)      # words alone never start a war
    if sum(points for points, _ in facts) >= WELL_TREATED:
        after = max(after, WAR_AT + 1)      # guests who are treated well always end a war
    after = max(WORST, min(BEST, after))
    known = towns(town)[name]
    war = known["war"] if after <= WAR_AT else None
    if after <= WAR_AT and not war:
        war = {"since": day, "told": False, "next": day + 1 + GRACE_DAYS, "raids": 0, "tribute": max(LEAST_TRIBUTE, len(town.people))}
    page = {"day": day, "before": before, "after": after, "why": [*(f"{what} ({points:+d})" for points, what in facts), f"the talks ({said:+d})"]}
    town = _with_town(town, name, standing=after, war=war, history=[*known["history"], page][-HISTORY_KEPT:])
    return _save(town, visit=None), before, after, page["why"]


# --- war --------------------------------------------------------------------------------------------------

def wars(town: Town) -> dict:
    """The towns that have threatened this one, without any whose delegates are here to talk."""
    here = (visit(town) or {}).get("from")
    return {name: known["war"] for name, known in towns(town).items() if known["war"] and name != here}


def with_war(town: Town, name: str, **change) -> Town:
    return _with_town(town, name, war={**towns(town)[name]["war"], **change})


def payments(town: Town, name: str) -> list:
    """What the common store could buy peace with."""
    due = towns(town)[name]["war"]["tribute"]
    return [item for item in PAYS_IN if town.store.get(item, 0) >= due]


def make_peace(town: Town, name: str, day: int, why: str) -> Town:
    known = towns(town)[name]
    page = {"day": day, "before": known["standing"], "after": AFTER_PEACE, "why": [why]}
    return _with_town(town, name, war=None, standing=AFTER_PEACE, history=[*known["history"], page][-HISTORY_KEPT:])


def raid_by(town: Town, day: int) -> str | None:
    """The town whose raiders come tonight. Never on a day off, when nobody could be asked to stand guard."""
    if is_day_off(day):
        return None
    return next((name for name, war in wars(town).items() if war["told"] and war["next"] <= day), None)


def one_raid_at_a_time(town: Town, day: int) -> Town:
    """Only the town that is announced this morning can come tonight, even if it is paid off during the day. The others wait."""
    first = raid_by(town, day)
    for name, war in wars(town).items():
        if first and name != first and war["told"] and war["next"] <= day:
            town = with_war(town, name, next=day + 1)
    return town


def raiders(town: Town) -> int:
    return max(2, -(-len(town.people) // 4))


def raid(town: Town, name: str, defenders: list, spared: list) -> tuple:
    """One night's raid. Anyone in `spared` was not warned that it could kill them, so it cannot. Returns (town, held?, loot, {name: harm}, dead)."""
    came = raiders(town)
    held, harm = len(defenders) >= came, HARM_HELD if len(defenders) >= came else HARM_BEATEN
    loot = {} if held else {item: min(LOOT * (came - len(defenders)), town.store.get(item, 0)) for item in ("food", "timber")}
    loot = {item: n for item, n in loot.items() if n}
    town, hurt, dead = take(town, STORE, loot), {}, []
    for who in defenders:
        person = town.person(who)
        left = max(1 if who in spared else 0, person.health - harm)
        hurt[who] = person.health - left
        town = town.with_person(replace(person, health=left))
        if not left:
            dead.append(town.person(who))
    war = towns(town)[name]["war"]
    town = with_war(town, name, raids=war["raids"] + 1, next=town.day + RAID_EVERY)
    if war["raids"] + 1 >= MOST_RAIDS:
        town = make_peace(town, name, town.day, f"went home after {MOST_RAIDS} raids")
    for person in dead:
        town = bury(town, person, f"the raid from {name}")
    return town, held, loot, hurt, dead


# --- what everyone knows ----------------------------------------------------------------------------------

def told(war: dict, name: str) -> str:
    return (f"{name} has threatened this town. It will raid from day {war['next']} on unless it is paid {war['tribute']} food, timber or coins from the common store, "
            "or its delegates come back and are treated well.")


def described(town: Town) -> str:
    """Nothing at all in a town that has never had a visit."""
    now, said = visit(town), []
    if now:
        until = "today" if now["until"] <= town.day else f"day {now['until']}"
        said.append(f"Guests from {now['from']} are here until {until}: {', '.join(guests(town))}. They do not live here, and cannot vote or work.")
    if now and (towns(town)[now["from"]]["war"] or {}).get("told"):
        said.append(f"{now['from']} has threatened this town with war. If its guests are treated well, there will be peace.")
    said += [told(war, name) for name, war in wars(town).items() if war["told"]]
    rest = [f"{name} is {word_for(known['standing'])}" for name, known in towns(town).items() if not known["war"] and known["history"]]
    if rest:
        said.append(f"How other towns see this one: {', '.join(rest[-4:])}.")
    return " ".join(said)


def guard_duty(town: Town, name: str) -> str:
    need = raiders(town)
    return (f"stand guard tonight against the raid from {name}. With {need} or more on guard the raiders are driven off and each guard loses {HARM_HELD} health. "
            f"With fewer, each guard loses {HARM_BEATEN} health and the raiders take food and timber from the common store")


def overview(town: Town) -> dict:
    """For the page. Holds nothing that is still a secret."""
    now = visit(town)
    return {"towns": [{"name": name, "standing": known["standing"], "word": word_for(known["standing"]), "history": known["history"],
                       "war": known["war"] and known["war"]["told"] and {k: known["war"][k] for k in ("next", "raids", "tribute")}} for name, known in towns(town).items()],
            "visit": now and {**{k: now[k] for k in ("from", "since", "until", "purpose", "gift", "days", "fed", "warmed", "returned", "stolen")},
                              "guests": [{"name": g["name"], "manner": g["manner"]} for g in now["guests"]]}}


def gift_text(gift: dict) -> str:
    return listing(gift) if gift else "no gift"
