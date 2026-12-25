"""The crown's pay: food and coins from the common store for whoever does the job that the king or queen ordered.

It is set aside when it is promised, so nobody can buy it in the meantime, and paid when the work is done, before supper.
The code pays, so nobody is paid for work they did not do. What is not earned goes back to the store.
"""
from dataclasses import replace

from town import prompts as p
from town import realm, taxes
from town.government import holder
from town.world import FOOD_NEEDED_PER_DAY, Town, add_items, listing

MOST = {"food": 3, "coins": 10}         # for each person


def _spare(town: Town, item: str) -> int:
    """What the store can pay with. A full day of food for the whole town always stays, and the coins that can help everyone short of supper to buy it."""
    kept = {"food": FOOD_NEEDED_PER_DAY * len(town.people) + len(town.children),
            "coins": taxes.MOST_RELIEF * len(town.people)}
    return max(0, town.store.get(item, 0) - kept[item])


def most(town: Town, workers: int) -> dict:
    """The most that each of this many workers can be promised today. Empty unless a king or queen gives the orders."""
    chief = holder(town, "leader")
    if chief not in realm.rulers(town):
        return {}
    return {item: n for item, limit in MOST.items() if (n := min(limit, _spare(town, item) // max(1, workers)))}


def question(town: Town, workers: int) -> tuple:
    """What is added to the crown's orders. Returns (text, fields)."""
    limits = most(town, workers)
    if not limits:
        return "", {}
    return (f" As {realm.title(town, holder(town, 'leader'))} you may promise pay from the common store to each person who does the job you order; without it, obeying you earns them nothing extra. They get it when the work is done, before supper, "
            f"on top of their usual wage, and whoever refuses gets nothing. {' '.join(f'pay_{item}: 0 to {n} {item} for each.' for item, n in limits.items())} "
            f"It is set aside at once. The store always keeps a day of food and {taxes.coins(taxes.MOST_RELIEF)} for everyone. Everyone will hear of it, and it is your choice.",
            {f"pay_{item}": p.whole(0, n) for item, n in limits.items()})


def promise(day, ruler: str, reply: dict, workers: int):
    """Set the promised pay aside for this many workers. Refusing or failing the work gives it back in the evening."""
    limits = most(day.town, p.MOST_ORDERS)
    day.royal_pay = {item: n for item, limit in limits.items() if (n := min(limit, reply.get(f"pay_{item}", 0))) > 0}
    day.paid_by, day.set_aside = ruler, workers
    day.town = _store(day.town, day.royal_pay, -workers)


def _store(town: Town, pay: dict, times: int) -> Town:
    return replace(town, store=add_items(town.store, {item: n * times for item, n in pay.items()}))


def told(day) -> str:
    return f" Whoever does it gets {listing(day.royal_pay)} from the common store when the work is done." if day.royal_pay else ""


def settle(day, completed: set) -> int:
    """After the day's work: pay everyone who did what the ruler ordered, and put the rest back. Returns how many coins went back."""
    if not day.royal_pay:
        return 0
    earned = [name for name in day.obeyed if name in completed and day.town.person(name)]
    day.town = _store(day.town, day.royal_pay, day.set_aside - len(earned))
    for name in earned:
        person = day.town.person(name)
        day.town = day.town.with_person(replace(person, items=add_items(person.items, day.royal_pay)))
        day._public("royal_pay", day.paid_by, f"{name} gets {listing(day.royal_pay)} from the common store for doing the work {day.paid_by} ordered.",
                    {"name": name, "paid": day.royal_pay})
    return day.royal_pay.get("coins", 0) * (day.set_aside - len(earned))
