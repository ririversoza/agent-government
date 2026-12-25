"""The town's tax: a coin from each day's wage, never anyone's goods or savings. A law can change it, and the leader says what it pays for."""
from dataclasses import replace

from town.world import STORE, UNTAXED, WAGE, Town, add_items

BUILDINGS, SUPPER, SAVE = "town buildings", "supper for the short", "savings"
SPENDING = {
    BUILDINGS: "1 coin for each timber and each help that someone gives a town building in the evening",
    SUPPER: "up to 2 coins a night for anyone who is short of supper, to buy it with",
    SAVE: "nothing for now",
}
MOST_RELIEF = 2
APPEAL_NEEDS = 2                    # people who must ask on the same day
APPEAL_COST = 10                    # the town must have more than this
LITTLE, APPEAL_GIVES = 5, 2         # everyone with less than the first gets the second
APPEAL_FOR, BOTH = ("food", "timber"), "both"


def coins(n: int) -> str:
    return f"{n} coin{'' if n == 1 else 's'}"


def names_of(names: list) -> str:
    return " and ".join(filter(None, [", ".join(names[:-1]), names[-1]]))


def purse(town: Town) -> int:
    return town.store.get("coins", 0)


def spending(town: Town) -> str:
    return (town.society or {}).get("spending", BUILDINGS)


def pay(town: Town, name: str, amount: int) -> tuple:
    """From the town's coins to one person, as far as they go. Returns (town, coins paid)."""
    paid = max(0, min(amount, purse(town)))
    person = town.person(name)
    town = town.with_person(replace(person, items=add_items(person.items, {"coins": paid})))
    return replace(town, store=add_items(town.store, {"coins": -paid})), paid


def pay_helper(town: Town, name: str, given: int) -> tuple:
    return pay(town, name, given) if spending(town) == BUILDINGS else (town, 0)


def described(town: Town) -> str:
    return (f"The tax: {town.law.tax} of the {WAGE} coins earned by a day's work goes to the town. It never leaves anyone with fewer than {UNTAXED} coins after their wage, and never takes goods or savings. The town has {coins(purse(town))} in its common store, "
            f"and these now pay for {spending(town)}: {SPENDING[spending(town)]}. {'The crown' if town.society.get('realm') else 'An elected leader'} can change that, but only a law can change the tax. "
            f"With more than {APPEAL_COST} coins the town can also answer an appeal for food or timber.")


def collected(day, before: int):
    """Tell the town what today's work brought in."""
    if purse(day.town) > before:
        day._public("tax", "Town", f"The town's tax brings in {coins(purse(day.town) - before)} from the day's work. It now has {coins(purse(day.town))}, for {spending(day.town)}.")


def decide(day, chief: str, choice: str):
    """The leader says what the tax pays for from now on."""
    if choice not in SPENDING or choice == spending(day.town):
        return
    day.town = replace(day.town, society={**day.town.society, "spending": choice})
    day._public("tax", chief, f"{chief} decides that the tax now pays for {choice}: {SPENDING[choice]}.")


def relief(day, first: tuple = ()):
    """Coins for whoever would go without supper tonight, so that they have something to offer."""
    from town import supper
    from town.work import would_go_hungry
    if spending(day.town) != SUPPER:
        return
    helped = {}
    for name in sorted(would_go_hungry(day.town, first), key=lambda n: day.town.person(n).health):
        if name not in would_go_hungry(day.town, first):
            continue        # coins for someone else at their fire have already lit it
        need = sum(supper.shortage(day.town, name).values()) - day.town.person(name).items.get("coins", 0)
        day.town, paid = pay(day.town, name, min(MOST_RELIEF, need))
        if paid:
            helped[name] = paid
    if helped:
        day._public("tax", STORE, f"The tax helps people buy their supper: {', '.join(f'{name} gets {coins(n)}' for name, n in helped.items())}.")


def _with_little(town: Town, item: str) -> list:
    return [p.name for p in town.people if p.items.get(item, 0) < LITTLE]


def appeal_answers(town: Town) -> list:
    """What someone may ask the town for today: only things that somebody has little of."""
    wanted = [item for item in APPEAL_FOR if _with_little(town, item)]
    return ["no", *wanted, *([BOTH] if len(wanted) > 1 else [])] if wanted else []


def appeal_rules(town: Town) -> str:
    return (f"If at least {APPEAL_NEEDS} people appeal for the same thing on the same day and the town has more than {APPEAL_COST} coins, "
            f"{APPEAL_COST} of them buy it at once: everyone with less than {LITTLE} food gets {APPEAL_GIVES} food, or for timber the same with timber. "
            f"Two appeals cost {APPEAL_COST} each. The town has {coins(purse(town))}.")


def hear_appeals(day, answers: dict):
    """`answers` is what each person asked for. The rules decide, not the clerk or the leader."""
    for item in APPEAL_FOR:
        asking = [name for name, wanted in answers.items() if wanted in (item, BOTH)]
        if asking:
            _hear(day, item, asking)


def _hear(day, item: str, asking: list):
    asked = f"{names_of(asking)} {'appeals' if len(asking) == 1 else 'appeal'} to the town for {item}."
    short, has = _with_little(day.town, item), purse(day.town)
    if len(asking) < APPEAL_NEEDS:
        refused = f"At least {APPEAL_NEEDS} people must ask for the same thing on the same day, so nothing is given."
    elif has <= APPEAL_COST:
        refused = f"The town has {coins(has)} and needs more than {APPEAL_COST}, so nothing is given."
    elif not short:
        refused = f"Everyone has at least {LITTLE} {item}, so nothing is given."
    else:
        people = tuple(replace(p, items=add_items(p.items, {item: APPEAL_GIVES})) if p.name in short else p for p in day.town.people)
        day.town = replace(day.town, people=people, store=add_items(day.town.store, {"coins": -APPEAL_COST}))
        day._public("appeal", "Town", f"{asked} The town spends {APPEAL_COST} coins, and {APPEAL_GIVES} {item} goes to each of {names_of(short)}. It has {coins(purse(day.town))} left.", asking)
        day.changes.append(f"the town gave {item} to {len(short)} people after an appeal")
        return
    day._public("appeal", "Town", f"{asked} {refused}", asking)
