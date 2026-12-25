"""What people can do in a day, and what the day then does to them."""
from dataclasses import dataclass, replace

from town import abroad, environment, fires, projects, sickness
from town.world import (COOKING_TIMBER, FOOD_NEEDED_PER_DAY, FULL_HEALTH, MAX_FIELDS, STORE, STORE_PRICE, UNTAXED, WAGE, Law, Person, Town, add_items,
                        bury)

FARM_WEATHER = {"clear": 0, "rain": 1, "storm": -4, "frost": -3, "drought": -3, "flood": -99}      # a flood leaves nothing to harvest
STORM_HARM, FROST_HARM = 3, 2
FIELD_COST, SHELTER_COST, SHELTER_COST_BUILDER = 3, 7, 4
FOOD_THAT_KEEPS, STORE_FOOD_THAT_KEEPS = 20, 40
TOOL_BREAKS, STORM_BREAKS_SHELTER = 1 / 12, 1 / 5


@dataclass(frozen=True)
class Work:
    kind: str
    target: str | None = None

    def label(self, by: str) -> str:
        """What this job is called by the person doing it."""
        own = self.target == by
        return {"shelter": "build your own shelter" if own else f"build a shelter for {self.target}",
                "heal": "heal yourself" if own else f"heal {self.target}"}.get(self.kind, self.kind)

    def told(self, by: str) -> str:
        """The same job, told about them."""
        return self.label(by).replace("your own", "their own").replace("yourself", "themself")


REST = Work("rest")


@dataclass(frozen=True)
class DayReport:
    """What happened to one person, in numbers the page and the diary can both use."""
    name: str
    did: str
    ate: int = 0
    hunger_harm: int = 0
    weather_harm: int = 0
    health: int = 0
    change: int = 0
    died: bool = False
    produced: int = 0
    completed: bool = True
    sick_harm: int = 0
    illness: str = ""
    uncooked: bool = False       # had food, but no timber to cook it
    raid_harm: int = 0           # only what a lost raid did

    def text(self) -> str:
        meal = "ate well" if self.ate == FOOD_NEEDED_PER_DAY else "ate only half a meal" if self.ate else (
            "had food but no timber to cook it" if self.uncooked else "had nothing to eat")
        hurt = ", was hurt by the weather" if self.weather_harm else ""
        ill = f", was ill with {sickness.ILLNESSES[self.illness].called}" if self.illness else ""
        hurt += ", was hurt in the raid" if self.raid_harm else ""
        return f"{self.name} {self.did}, {meal}{hurt}{ill}. Health {self.health} of {FULL_HEALTH} ({self.change:+d})."


def makes(person: Person, kind: str, town: Town, weather: str) -> int:
    """How much one day of this work brings in. Anyone ill gets half as much done."""
    amount = environment.adjust(town, person, kind, _base_yield(person, kind, town, weather))
    return (amount + 1) // 2 if person.ill else amount


def _base_yield(person, kind, town, weather):
    tool = 1 if person.items.get("tools", 0) else 0
    if kind == "farm":
        return max(0, (6 if person.job == "farmer" else 3) + town.fields + tool + FARM_WEATHER[weather])
    if kind == "forage":
        return (4 if person.job == "hunter" else 2) - (1 if weather in ("storm", "frost") else 0)
    if kind == "cut timber":
        return (4 if person.job == "builder" else 2) + tool - (1 if weather == "storm" else 0)
    if kind == "gather herbs":
        return max(0, (3 if person.job == "doctor" else 1) - (1 if weather == "frost" else 0))
    if kind == "make tools":
        return 2 if person.job == "builder" else 1
    if kind == "heal":
        return 4 if person.job == "doctor" else 2
    raise ValueError(f"no such work: {kind}")


USES_TIMBER = ("make tools", "improve the fields", "shelter", *("maintain " + name for name in projects.WHY))
PRODUCT = {"farm": "food", "forage": "food", "cut timber": "timber", "gather herbs": "herbs", "make tools": "tools"}


def shelter_cost(person: Person) -> int:
    return SHELTER_COST_BUILDER if person.job == "builder" else SHELTER_COST


def timber_used(person: Person, work) -> int:
    """How much of their own timber a chosen job will take before supper."""
    if work is None:
        return 0
    return {**dict.fromkeys(USES_TIMBER, 2), "make tools": 1, "improve the fields": FIELD_COST, "shelter": shelter_cost(person)}.get(work.kind, 0)


def possible_work(person: Person, town: Town, weather: str) -> dict:
    """Every job this person could really do today: {label: (Work, what it gives)}."""
    timber, herbs = person.items.get("timber", 0), person.items.get("herbs", 0)
    jobs = [(Work(kind), f"about {makes(person, kind, town, weather)} {PRODUCT[kind]}")
            for kind in ("farm", "forage", "cut timber", "gather herbs")]
    if timber >= 1:
        jobs.append((Work("make tools"), f"uses 1 timber, gives {makes(person, 'make tools', town, weather)} tools"))
    if timber >= FIELD_COST and town.fields < MAX_FIELDS:
        jobs.append((Work("improve the fields"), f"uses {FIELD_COST} timber, all farming gives 1 more food a day forever"))
    if timber >= shelter_cost(person):
        jobs += [(Work("shelter", p.name), f"uses {shelter_cost(person)} timber, protects {p.name} from storms")
                 for p in town.people if not p.shelter]
    if herbs >= 1:
        jobs += [(Work("heal", p.name), f"uses 1 herb, gives {p.name} {makes(person, 'heal', town, weather)} health{_care(person, p)}")
                 for p in town.people if p.health < FULL_HEALTH or p.ill]
    jobs.extend((Work(k), desc) for k, desc in environment.available(town, person))
    enemy = abroad.raid_by(town, town.day)
    if enemy:
        jobs.append((Work(abroad.DEFEND), f"{abroad.guard_duty(town, enemy)}; your health is {person.health}"))
    jobs.append((REST, "gives you 1 extra health"))
    jobs = [(work, gives + _fuel_warning(fires.fuel(town, person.name) - timber_used(person, work), weather, len(fires.around(town, person.name)) > 1) if work.kind in USES_TIMBER else gives) for work, gives in jobs]
    return {work.label(person.name): (work, gives) for work, gives in jobs}


def _care(healer: Person, patient: Person) -> str:
    if not patient.ill:
        return ""
    called = sickness.ILLNESSES[patient.ill].called
    return f" and cures {called}" if healer.job == "doctor" else f" and shortens {called} by {sickness.CARE} nights"


def _fuel_warning(left: int, weather: str, shared: bool = False) -> str:
    whose = "everyone at your fire" if shared else "you"
    if weather == "frost" and left < 1:
        return f"; DANGER: leaves {whose} no timber to burn in tonight's frost"
    return f"; DANGER: leaves {whose} {left} timber{'' if shared else ' of your own'}, and cooking tonight takes {COOKING_TIMBER}" if left < COOKING_TIMBER else ""


def do_work(town: Town, works: dict, weather: str, luck) -> tuple:
    """Return town, descriptions, healing, output quantities and names who completed work."""
    did, healing, made, produced, completed, care = {}, {}, 0, {}, set(), []
    for name in town.names():
        person, work = town.person(name), works.get(name)
        if work is None:
            did[name] = "did no work"
            continue
        allowed = possible_work(person, town, weather)
        if work.label(name) not in allowed:
            did[name] = f"could not {work.told(name)} after all, and rested"
            work = REST
        else:
            completed.add(name)
        change, note = {}, ""
        if work.kind in PRODUCT:
            amount = produced[name] = makes(person, work.kind, town, weather)
            change = {PRODUCT[work.kind]: amount}
            note = f"chose to {work.told(name)} and got {amount} {PRODUCT[work.kind]}"
            if work.kind == "make tools":
                change = {**change, "timber": -1}
            elif work.kind in ("farm", "cut timber") and person.items.get("tools", 0) and luck() < TOOL_BREAKS / (2 if "workshop" in town.society.get("projects", {}) else 1):
                change = {**change, "tools": -1}
                note += ", but a tool broke"
        elif work.kind == "improve the fields":
            change, town = {"timber": -FIELD_COST}, replace(town, fields=town.fields + 1)
        elif work.kind == "shelter":
            change = {"timber": -shelter_cost(person)}
            town = town.with_person(replace(town.person(work.target), shelter=True))
        elif work.kind == "heal":
            change = {"herbs": -1}
            healing = {**healing, work.target: healing.get(work.target, 0) + makes(person, "heal", town, weather)}
            care = [*care, (work.target, person.job == "doctor")]
        elif work.kind == abroad.DEFEND:
            note = "stood guard against the raid"
        elif work.kind == "rest":
            healing = {**healing, name: healing.get(name, 0) + 1}
        else:
            town, note, change = environment.execute(town, person, work.kind)
            note = f"chose to {work.kind} and {note}"
        made += change.get("food", 0)
        if work.kind != "rest":
            tax = min(town.law.tax, max(0, person.items.get("coins", 0) + WAGE - UNTAXED))
            change = {**change, "coins": WAGE - tax}
            town = replace(town, store=add_items(town.store, {"coins": tax}))
        person = town.person(name)
        town = town.with_person(replace(person, items=add_items(person.items, change)))
        did.setdefault(name, note or f"chose to {work.told(name)}")
    for patient, by_doctor in care:       # after everyone's work, so nobody's output depends on who was seen first
        town = town.with_person(sickness.treat(town.person(patient), by_doctor, town.day))
    return replace(town, food_made=made), did, healing, produced, completed


def _mouths(town: Town, name: str) -> int:
    return sum(name in child.parents for child in town.children)


def feeders(town: Town) -> list:
    """Who feeds each child tonight: the parent with most food left, or None for a child without parents."""
    left, chosen = {p.name: p.items.get("food", 0) for p in town.people}, []
    for child in town.children:
        parents = [name for name in left if name in child.parents]
        chosen.append(max(parents, key=left.get) if parents else None)
        if parents:
            left[chosen[-1]] = max(0, left[chosen[-1]] - 1)
    return chosen


def _feed_children(town: Town) -> Town:
    """Each child eats 1 food: from the parent who has most, or from the common store if there is no parent."""
    for name in feeders(town):
        if name:
            parent = town.person(name)
            if parent.items.get("food", 0):
                town = town.with_person(replace(parent, items=add_items(parent.items, {"food": -1})))
        elif town.store.get("food", 0):
            town = replace(town, store=add_items(town.store, {"food": -1}))
    return town


def _collect(town: Town, law: Law) -> tuple:
    """Take the shares the law asks for, never touching today's meal or the timber to cook it."""
    given = {}
    for person in town.people:
        gift = {"food": min(law.food_share, max(0, person.items.get("food", 0) - FOOD_NEEDED_PER_DAY - _mouths(town, person.name))),
                "timber": min(law.timber_share, max(0, person.items.get("timber", 0) - COOKING_TIMBER))}
        if any(gift.values()):
            given[person.name] = gift
            taken = {k: -n for k, n in gift.items()}
            town = town.with_person(replace(person, items=add_items(person.items, taken),
                                            given=person.given + sum(gift.values())))
            town = replace(town, store=add_items(town.store, gift))
    return town, given


def _may_use_store(town: Town) -> list:
    return [p for p in town.people if town.law.store_for == "anyone" or p.given]


def store_queue(town: Town, weather: str, works: dict, luck) -> tuple:
    """Who will need the store tonight, looking ahead without changing anything. Returns ({name: food needed}, food there)."""
    town, *_ = do_work(town, works, weather, luck)
    town, _ = _collect(town, town.law)
    town = _feed_children(town)
    town = _get_fuel(town)
    needs = {p.name: min(FOOD_NEEDED_PER_DAY - p.items.get("food", 0), p.items.get("coins", 0) // STORE_PRICE)
             for p in _may_use_store(town) if _can_cook(town, p.name)}
    return {name: need for name, need in needs.items() if need > 0}, town.store.get("food", 0)


def _buy(town: Town, name: str, item: str, wanted: int) -> tuple:
    """Buy from the common store, as far as the store and this person's coins go. Returns (town, how many)."""
    person = town.person(name)
    amount = max(0, min(wanted, town.store.get(item, 0), person.items.get("coins", 0) // STORE_PRICE))
    price = amount * STORE_PRICE
    town = town.with_person(replace(person, items=add_items(person.items, {"coins": -price})))
    return replace(town, store=add_items(town.store, {item: -amount, "coins": price})), amount


def _can_cook(town: Town, name: str) -> bool:
    return fires.fuel(town, name) >= COOKING_TIMBER


def _get_fuel(town: Town, first: tuple = (), without: frozenset = frozenset()) -> Town:
    """Whoever's fire lacks timber buys it from the store, if they would also have something to cook."""
    allowed = {p.name for p in _may_use_store(town)}
    order = dict.fromkeys([*first, *(p.name for p in sorted(town.people, key=lambda p: p.health))])
    for name in order:
        person = town.person(name)
        if name not in allowed or name in without or _can_cook(town, name):
            continue
        short = COOKING_TIMBER - fires.fuel(town, name)
        must_buy_food = not person.items.get("food", 0)
        if town.store.get("timber", 0) < short or (must_buy_food and not town.store.get("food", 0)):
            continue
        mates = [name, *(n for n in fires.around(town, name) if n != name and n in allowed and n not in without)]
        shares = _split_the_cost(town, mates, short)
        for buyer, amount in shares.items():
            town, bought = _buy(town, buyer, "timber", amount)
            town = town.with_person(replace(town.person(buyer), items=add_items(town.person(buyer).items, {"timber": bought})))
    return town


def _split_the_cost(town: Town, buyers: list, amount: int) -> dict:
    """What each buys of the timber their fire lacks. Coins that nobody needs for food go first, then all but the coin for a first bite.
    Empty if they cannot pay for all of it together."""
    shares, left = dict.fromkeys(buyers, 0), amount
    for full_meal in (True, False):
        for name in buyers:
            items = town.person(name).items
            for_food = max(0, (FOOD_NEEDED_PER_DAY if full_meal else 1) - items.get("food", 0))
            more = min(left, max(0, items.get("coins", 0) // STORE_PRICE - for_food - shares[name]))
            shares[name] += more
            left -= more
    return {} if left else {name: n for name, n in shares.items() if n}


def _dine(town: Town, first: tuple) -> tuple:
    """Cook and eat. Returns (town, {name: food eaten}, names who had food but could not cook it)."""
    before, without = town, frozenset()
    while True:
        town = _get_fuel(before, first, without)
        cooks = {name for name in town.names() if _can_cook(town, name)}
        uncooked = {p.name for p in town.people if p.name not in cooks and p.items.get("food", 0)}
        town, ate = _use(town, "food", FOOD_NEEDED_PER_DAY, first, cooks)
        misled = {name for name in cooks if not _can_cook(before, name) and not any(ate[n] for n in fires.around(town, name))}
        if not misled:
            break
        without |= misled       # others got the last food, so they never buy fuel and it stays in the store
    for cooks in fires.every_fire(town):
        if any(ate[name] for name in cooks):
            town = fires.burn(town, cooks, ate)
    return town, ate, uncooked


def _use(town: Town, item: str, need: int, first: tuple, who: set) -> tuple:
    """Only for those in `who`. Everyone uses their own, then anyone the storekeeper put `first` buys a full share from the store, in order.
    After that the weakest buy first, one piece at a time. What is bought is used at once."""
    used = {}
    for person in town.people:
        used[person.name] = min(need, person.items.get(item, 0)) if person.name in who else 0
        town = town.with_person(replace(person, items=add_items(person.items, {item: -used[person.name]})))
    allowed = sorted((p for p in _may_use_store(town) if p.name in who), key=lambda p: p.health)
    for name in first:
        if any(p.name == name for p in allowed):
            town, bought = _buy(town, name, item, need - used[name])
            used[name] += bought
    for _ in range(need):
        for person in allowed:
            if used[person.name] < need:
                town, bought = _buy(town, person.name, item, 1)
                used[person.name] += bought
    return town, used


def _spoil(town: Town) -> Town:
    """Big heaps of food rot a little each night, so nobody can hoard for ever."""
    def rot(items, keeps):
        return add_items(items, {"food": -((max(0, items.get("food", 0) - keeps) + 3) // 4)})
    return replace(town, store=rot(town.store, STORE_FOOD_THAT_KEEPS + 40 * ("granary" in town.society.get("projects", {}))),
                   people=tuple(replace(p, items=rot(p.items, FOOD_THAT_KEEPS + 15 * ("preservation" in town.society.get("projects", {})))) for p in town.people))


def _cause(hunger: int, harm: int, illness: str, weather: str) -> str:
    causes = [*(["hunger"] if hunger else []), *(["the weather" if hunger or illness else f"the {weather}"] if harm else []),
              *([sickness.ILLNESSES[illness].called] if illness else [])]
    return " and ".join(filter(None, [", ".join(causes[:-1]), causes[-1]])) if causes else "weakness"


def after_shares(town: Town) -> Town:
    """The town once the law has taken its shares."""
    return _collect(town, town.law)[0]


def would_go_hungry(town: Town, first: tuple = ()) -> list:
    """Who would miss a full meal if supper were now, counting what the law collects and the store can sell."""
    town, _ = _collect(town, town.law)
    _, ate, _ = _dine(_feed_children(town), first)
    return [name for name, food in ate.items() if food < FOOD_NEEDED_PER_DAY]


def live_day(town: Town, weather: str, works: dict, luck, first: tuple = ()) -> tuple:
    """Work, share, eat, face the weather. `luck()` gives numbers from 0 to 1. `first` eat first from the store. Returns (town, reports, gifts)."""
    town, *done = do_work(town, works, weather, luck)
    return live_night(town, weather, done, luck, first)


def live_night(town: Town, weather: str, done: list, luck, first: tuple = ()) -> tuple:
    """Everything after work. `done` is what `do_work` returned besides the town."""
    did, healing, produced, completed = done
    start = {p.name: p.health for p in town.people}
    town, given = _collect(town, town.law)
    town = _feed_children(town)
    around = {name: fires.around(town, name) for name in town.names()}
    town, ate, uncooked = _dine(town, first)
    warm = {name: any(ate[n] for n in around[name]) for name in ate}
    burned = warm           # a cooking fire keeps everyone around it warm too
    if weather == "frost":
        town, extra = _use(town, "timber", 1, (), {name for name in warm if not warm[name]})
        burned = {name: warm[name] or extra[name] for name in warm}
    reports, living, died = [], [], []
    for person in town.people:
        name = person.name
        hunger = FOOD_NEEDED_PER_DAY - ate[name]
        harm = STORM_HARM if weather == "storm" and not person.shelter else 0
        harm += FROST_HARM if weather == "frost" and not burned[name] else 0
        sick = sickness.ILLNESSES[person.ill].harm if person.ill else 0
        mending = 0 if hunger or harm or sick else 1
        health = max(0, min(FULL_HEALTH, person.health - hunger - harm - sick + mending + healing.get(name, 0)))
        lost = person.shelter and weather == "storm" and luck() < STORM_BREAKS_SHELTER / (3 if "reinforcement" in town.society.get("projects", {}) else 1)
        note = did[name] + (", and the storm broke their shelter" if lost else "")
        reports.append(DayReport(name, note, ate[name], hunger, harm, health, health - start[name], health == 0,
                                 produced.get(name, 0), name in completed, sick, person.ill, name in uncooked))
        if health:
            living.append(sickness.night_passes(replace(person, health=health, shelter=person.shelter and not lost), town.day))
        else:
            cause = _cause(hunger, harm, person.ill, weather)
            living.append(person)
            died.append((person, cause))
    town = replace(town, people=tuple(living))
    for person, cause in died:
        town = bury(town, person, cause)
    return _spoil(town), reports, given


def trade(town: Town, giver: str, taker: str, give: dict, get: dict) -> Town:
    """Swap items. Raises ValueError if either side does not have what was promised."""
    if any(n < 0 for n in (*give.values(), *get.values())):
        raise ValueError("amounts cannot be negative")
    def minus(items):
        return {k: -n for k, n in items.items()}
    person = town.person(giver)
    if taker == STORE:
        if any(get.values()):
            raise ValueError("the common store only takes gifts")
        town = town.with_person(replace(person, items=add_items(person.items, minus(give)),
                                        given=person.given + sum(give.values())))
        return replace(town, store=add_items(town.store, give))
    other = town.person(taker)
    if other is None or giver == taker:
        raise ValueError("there is nobody to trade with")
    paid = replace(person, items=add_items(add_items(person.items, minus(give)), get))
    return town.with_person(paid).with_person(
        replace(other, items=add_items(add_items(other.items, minus(get)), give)))
