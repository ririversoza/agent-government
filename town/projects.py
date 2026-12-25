"""Buildings for the whole town. Anyone may add timber or an evening's help, so that nobody has to pay for one alone."""
from dataclasses import replace

from town import fires, realm, taxes
from town.mind import practice, shift
from town.world import COOKING_TIMBER, STORE, Town, add_items, is_day_off, listing

WHY = {
    "irrigation": "each farmer brings in 1 more food a day, drought hurts crops less and farming uses half the water",
    "granary": "the common store can keep 40 more food before any of it rots",
    "school": "people who are taught learn faster, children too",
    "workshop": "making tools gives 1 more, and tools break half as often",
    "bank": "people can deposit coins, which nobody can steal there, and buy insurance that pays up to 4 coins if their health falls below 6. Without one nobody can do either",
    "preservation": "everyone can keep 15 more food of their own before it rots",
    "reinforcement": "storms break shelters a third as often",
}
CALLED = {"irrigation": "water channels", "preservation": "food cellar", "reinforcement": "shelter supports"}      # plainer names, for reading only
SKILL = {"irrigation": "farm", "granary": "farm", "school": "teaching", "workshop": "make tools", "bank": "management",
         "preservation": "gather herbs", "reinforcement": "shelter"}
TIMBER, HELP = 8, 8             # what one building takes from everyone together
DAY_OF_HELP = 4                 # a whole day's work on it
STANDS, LONGEST = 60, 120       # days
REPAIR_FROM, REPAIR = 30, 10    # once it has this many days left, each timber adds this many
TIRING = 3                      # an evening of help costs a little energy
NONE = "none"
FUEL_DAYS = 5                   # the common store should keep cooking timber for this many days


def called(name: str) -> str:
    return CALLED.get(name, name)


def named(name: str) -> str:
    """The plain name, with the word that people pick it by."""
    return f"{called(name)} ({name})" if name in CALLED else name


def _site(town: Town, name: str) -> dict:
    return (town.society or {}).get("sites", {}).get(name, {"timber": 0, "help": 0, "by": {}, "since": town.day})


def missing(town: Town, name: str) -> dict:
    """What a building still needs. A standing one only needs timber, once it is worn."""
    left = (town.society or {}).get("projects", {}).get(name)
    if left is not None:
        return {"timber": (LONGEST - left) // REPAIR, "help": 0} if left <= REPAIR_FROM else {"timber": 0, "help": 0}
    site = _site(town, name)
    return {"timber": TIMBER - site["timber"], "help": HELP - site["help"]}


def open_to_help(town: Town) -> list:
    """What people could add to, those already started first."""
    started = (town.society or {}).get("sites", {})
    return sorted((name for name in WHY if any(missing(town, name).values())), key=lambda name: name not in started)


def help_in_an_evening(day: int) -> int:
    return 2 if is_day_off(day) else 1


def add(town: Town, person: str, name: str, timber: int, help: int) -> tuple:
    """Someone's timber and help, never more than is needed or than they own. Returns (town, timber added, help added, finished?)."""
    need, owner = missing(town, name), town.person(person)
    timber, help = max(0, min(timber, need["timber"], owner.items.get("timber", 0))), max(0, min(help, need["help"]))
    town = town.with_person(replace(owner, items=add_items(owner.items, {"timber": -timber})))
    return _put(town, person, name, timber, help)


def _put(town: Town, giver: str, name: str, timber: int, help: int) -> tuple:
    """Timber and help that have already left their giver go into a building."""
    if not timber and not help:
        return town, 0, 0, False
    standing = town.society.get("projects", {})
    if name in standing:
        projects = {**standing, name: min(LONGEST, standing[name] + REPAIR * timber)}
        return replace(town, society={**town.society, "projects": projects}), timber, 0, False
    site = _site(town, name)
    before = site["by"].get(giver, [0, 0])
    site = {**site, "timber": site["timber"] + timber, "help": site["help"] + help, "by": {**site["by"], giver: [before[0] + timber, before[1] + help]}}
    sites = {**town.society.get("sites", {}), name: site}
    finished = site["timber"] >= TIMBER and site["help"] >= HELP
    if finished:
        sites = {k: v for k, v in sites.items() if k != name}
        standing = {**standing, name: STANDS}
    helpers = {**town.society.get("helpers", {}), **({name: site["by"]} if finished else {})}
    return replace(town, society={**town.society, "sites": sites, "projects": standing, "helpers": helpers}), timber, help, finished


def spare_timber(town: Town) -> int:
    """What the common store holds beyond some days of cooking for the whole town."""
    return max(0, town.store.get("timber", 0) - FUEL_DAYS * COOKING_TIMBER * len(fires.every_fire(town)))


def need_timber(town: Town) -> dict:
    return {name: missing(town, name)["timber"] for name in open_to_help(town) if missing(town, name)["timber"]}


def send_from_store(day, chief: str, project: str, amount: int):
    """The leader gives a building some of the timber that the store can spare."""
    timber = min(amount, spare_timber(day.town), need_timber(day.town).get(project, 0))
    if timber <= 0:
        return
    town = replace(day.town, store=add_items(day.town.store, {"timber": -timber}))
    day.town, _, _, finished = _put(town, STORE, project, timber, 0)
    repaired = project in day.town.society["projects"] and not finished
    day._public("project", chief, f"As {realm.title(day.town, chief)}, {chief} sends {listing({'timber': timber})} from the common store to {'repair ' if repaired else ''}the {called(project)}." +
                ("" if repaired or finished else f" It has {progress(day.town, project)}."))
    if finished:
        announce(day, project)


def progress(town: Town, name: str) -> str:
    site = _site(town, name)
    return f"{site['timber']} of {TIMBER} timber and {site['help']} of {HELP} help"


def described(town: Town) -> str:
    """What the town has built, is building and could build, and what each is good for."""
    s = town.society or {}
    sites, standing = s.get("sites", {}), s.get("projects", {})
    built = "; ".join(f"{named(name)}, {days} days left: {WHY[name]}" for name, days in standing.items() if name in WHY)
    begun = "; ".join(f"{named(name)}, with {progress(town, name)} so far, from {', '.join(site['by'])}: {WHY[name]}" for name, site in sites.items())
    rest = "; ".join(f"{named(name)}: {why}" for name, why in WHY.items() if name not in standing and name not in sites)
    return (f"Town buildings are for everyone and need {TIMBER} timber and {HELP} help each, from anyone together. Any evening someone may add timber or an evening's help (1, or 2 on a day off), "
            f"and a whole day's work gives {DAY_OF_HELP} help. {'The crown' if s.get('realm') else 'The leader'} may also send spare timber from the common store. Standing: {built or 'none'}. {f'Being built: {begun}. ' if begun else ''}{f'Nobody has started: {rest}. ' if rest else ''}"
            "Nobody has to build anything.")


def overview(society: dict) -> list:
    """Every building for the page: where it stands, who helped and what it is for."""
    standing, sites = society.get("projects", {}), society.get("sites", {})
    def one(name):
        site = sites.get(name)
        return {"name": called(name), "why": WHY[name], "days_left": standing.get(name), "timber": site and site["timber"], "help": site and site["help"],
                "timber_needed": TIMBER, "help_needed": HELP, "by": site["by"] if site else society.get("helpers", {}).get(name, {}) if name in standing else {}}
    return sorted(map(one, WHY), key=lambda b: (b["days_left"] is None, b["timber"] is None))


def jobs(town: Town) -> list:
    """A whole day's work on a building, as (kind of work, what it gives)."""
    return [("build " + name, f"gives {min(DAY_OF_HELP, missing(town, name)['help'])} of the {missing(town, name)['help']} help that the {called(name)} still needs, and uses none of your timber")
            for name in open_to_help(town) if missing(town, name)["help"]]


def spend_evening(day, name: str, reply: dict):
    """What someone adds after supper."""
    project = reply.get("project", NONE)
    if project not in open_to_help(day.town):
        return
    help = help_in_an_evening(day.day) if reply["project_help"] == "yes" else 0
    day.town, timber, help, finished = add(day.town, name, project, reply["project_timber"], help)
    if not timber and not help:
        return
    m, why = day.town.society["minds"][name], day.clean(reply.get("project_reason", ""))
    if help:
        shift(m["needs"], energy=-TIRING * help)
        practice(m, SKILL[project], day.day, 2 * help)
    day.town, paid = taxes.pay_helper(day.town, name, timber + help)
    given = " and ".join([*([listing({"timber": timber})] if timber else []), *(["an evening's help"] if help else [])])
    repaired = project in day.town.society["projects"] and not finished
    day._public("project", name, f"{name} adds {given} to {'repair ' if repaired else ''}the {called(project)}." + ("" if repaired or finished else f" It has {progress(day.town, project)}.") +
                (f" The tax pays them {taxes.coins(paid)}." if paid else "") + (f" {name}: {why}" if why else ""))
    if finished:
        announce(day, project)


def announce(day, project: str):
    """A building is finished."""
    day._public("built", "Town", f"The town has finished its {called(project)}, good for about {STANDS} days: {WHY[project]}.", project)
    day.changes.append(f"the town finished its {called(project)}")
