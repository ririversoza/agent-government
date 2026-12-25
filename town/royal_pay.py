"""The king's pay: food and coins from the common store for whoever does the job the king ordered.

It is promised with the order and paid when the work is done, before supper. The code pays, so nobody is paid for work they did not do.
"""
from dataclasses import replace

from town import prompts as p
from town import realm, taxes
from town.government import holder
from town.world import FOOD_NEEDED_PER_DAY, Town, add_items, listing

MOST = {"food": 3, "coins": 10}         # for each person


def _spare(town: Town, item: str) -> int:
    """What the store can pay with. A full day of food for the whole town always stays, so that no pay costs someone else a meal."""
    kept = FOOD_NEEDED_PER_DAY * len(town.people) + len(town.children) if item == "food" else 0
    return max(0, town.store.get(item, 0) - kept)


def most(town: Town, workers: int) -> dict:
    """The most that each of this many workers can be promised today. Empty unless the king gives the orders."""
    chief = holder(town, "leader")
    if not chief or realm.title(town, chief) != realm.KING:
        return {}
    return {item: n for item, limit in MOST.items() if (n := min(limit, _spare(town, item) // max(1, workers)))}


def question(town: Town, workers: int) -> tuple:
    """What is added to the king's orders. Returns (text, fields)."""
    limits = most(town, workers)
    if not limits:
        return "", {}
    return (" As king you may promise pay from the common store to each person who does the job you order. They get it when the work is done, before supper, "
            f"on top of their usual wage, and whoever refuses gets nothing. {' '.join(f'pay_{item}: 0 to {n} {item} for each.' for item, n in limits.items())} "
            "The store always keeps a day of food for the whole town. Everyone will hear of it, and it is your choice.",
            {f"pay_{item}": p.whole(0, n) for item, n in limits.items()})


def promise(day, king: str, reply: dict):
    """Remember what the king promised with today's orders."""
    limits = most(day.town, p.MOST_ORDERS)
    day.royal_pay = {item: n for item, limit in limits.items() if (n := min(limit, reply.get(f"pay_{item}", 0))) > 0}
    day.paid_by = king


def told(day) -> str:
    return f" Whoever does it gets {listing(day.royal_pay)} from the common store when the work is done." if day.royal_pay else ""


def settle(day, completed: set):
    """After the day's work: pay everyone who did what the king ordered."""
    king = day.paid_by
    for name in day.obeyed:
        if not day.royal_pay or name not in completed or not day.town.person(name):
            continue
        paid = {item: got for item, n in day.royal_pay.items() if (got := min(n, _spare(day.town, item)))}
        short = {item: n - paid.get(item, 0) for item, n in day.royal_pay.items() if n > paid.get(item, 0)}
        person = day.town.person(name)
        day.town = replace(day.town.with_person(replace(person, items=add_items(person.items, paid))),
                           store=add_items(day.town.store, {item: -n for item, n in paid.items()}))
        text = f"{name} gets {listing(paid)} from the common store for doing the work King {king} ordered." if paid else f"{name} did the work King {king} ordered, but gets nothing for it."
        day._public("royal_pay", king, text + (f" The store cannot spare the other {listing(short)}." if short else ""), {"name": name, "paid": paid})
