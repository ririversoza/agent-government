"""The town's tax: a coin from each day's wage, never anyone's goods or savings. A law can change it, and the leader says what it pays for."""
from dataclasses import replace

from town.world import STORE, UNTAXED, WAGE, Town, add_items

BUILDINGS, SUPPER, SAVE = "town buildings", "supper for the short", "savings"
SPENDING = {
    BUILDINGS: "1 coin for each timber and each evening of help that someone gives a town building",
    SUPPER: "up to 2 coins a night for anyone who is short of supper, to buy it with",
    SAVE: "nothing for now",
}
MOST_RELIEF = 2


def coins(n: int) -> str:
    return f"{n} coin{'' if n == 1 else 's'}"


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
    return (f"The tax: {town.law.tax} of the {WAGE} coins earned by a day's work goes to the town. Nobody with {UNTAXED} coins or fewer pays it, and it never takes goods or savings. The town has {coins(purse(town))} in its common store, "
            f"and the leader has it pay for {spending(town)}: {SPENDING[spending(town)]}. Only a law can change the tax.")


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
        need = sum(supper.shortage(day.town, name).values()) - day.town.person(name).items.get("coins", 0)
        day.town, paid = pay(day.town, name, min(MOST_RELIEF, need))
        if paid:
            helped[name] = paid
    if helped:
        day._public("tax", STORE, f"The tax helps people buy their supper: {', '.join(f'{name} gets {coins(n)}' for name, n in helped.items())}.")
