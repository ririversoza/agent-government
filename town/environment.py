"""Harvest costs, and a day's work for the land or for the whole town. How long buildings stand is in days."""
from dataclasses import replace

from town import projects
from town.mind import shift

STOCK = {"farm": "soil", "forage": "wildlife", "cut timber": "forest", "gather herbs": "water"}
WEAR, REGROWTH = 8, 4        # wear if the whole town works one stock: about half the town can work it for ever
MEAL = 2                     # tired land never takes a worker's own food for the day
MAINTAIN = 40


def available(town, person):
    if not town.society:
        return []
    jobs = [("restore " + key, "replenishes the resource by 20") for key in town.society["resources"]] + projects.jobs(town)
    if person.items.get("timber", 0) >= 2:
        jobs += [("maintain " + name, f"2 timber, the {projects.called(name)} stands {MAINTAIN} days longer") for name in town.society["projects"]]
    return jobs


def execute(town, person, kind):
    """Returns (town, note, change in the worker's goods)."""
    verb, key = kind.split()
    if verb == "build":
        town, _, help, finished = projects.add(town, person.name, key, 0, projects.DAY_OF_HELP)
        return town, f"gave {help} help to the {projects.called(key)}" + (" and finished it" if finished else ""), {}
    s = town.society
    if verb == "restore":
        resources = dict(s["resources"])
        shift(resources, **{key: 20})
        return replace(town, society={**s, "resources": resources}), "restored " + key, {}
    standing = {**s["projects"], key: min(projects.LONGEST, s["projects"][key] + MAINTAIN)}
    return replace(town, society={**s, "projects": standing}), "maintained the " + projects.called(key), {"timber": -2}


def adjust(town, person, kind, base):
    s = town.society
    if not s or base <= 0:
        return base
    m = s["minds"].get(person.name)
    if not m:
        return base
    built = s["projects"]
    bonus = m["skills"][kind] // 45
    if kind in STOCK:
        stock = s["resources"][STOCK[kind]]
        bonus -= (stock < 45) + (stock < 20)
    if kind == "farm":
        bonus += int(person.name in s["land"]) + int("irrigation" in built)
        bonus -= int(s["resources"]["water"] < 25 and "irrigation" not in built)
    if kind == "make tools":
        bonus += int("workshop" in built)
    if kind in STOCK and any(v == "cooperate" and person.name in k.split("|") for k, v in s["alliances"].items()):
        bonus += 1
    made = max(0, base + bonus - int(m["needs"].get("energy", 100) < 15))
    return max(made, min(base, MEAL)) if kind in ("farm", "forage") else made


def cycle(town, reports, works):
    s = town.society
    stock = s["resources"]
    worked = [works[r.name].kind for r in reports if r.produced]
    share = {kind: worked.count(kind) / len(reports) for kind in STOCK}
    wear = {STOCK[kind]: WEAR * part for kind, part in share.items()}
    wear["water"] += share["farm"] * (2 if "irrigation" in s["projects"] else 4)
    rain = {"drought": -12, "rain": 16, "flood": 20}.get(town.weather, REGROWTH)
    shift(stock, **{key: (rain if key == "water" else REGROWTH) - wear[key] for key in stock})
    for k in list(s["projects"]):
        s["projects"][k] -= 4 if town.weather in ("storm", "flood") else 1
        if s["projects"][k] <= 0:
            del s["projects"][k]
