"""The common store, open all day. It sells at one price, and keeps back what other people still need for tonight's supper."""
from dataclasses import replace

from town import fires, strategy, supper
from town.taxes import coins
from town.work import timber_used
from town.world import COOKING_TIMBER, STORE, STORE_PRICE, Town, add_items, listing

GOODS = ("food", "timber")
MOST_A_VISIT = 10       # of each, so that nobody can carry the whole store home at once
COUNTER = {item: f"store_{item}" for item in GOODS}        # the fields of the form


def may_use(town: Town, name: str) -> bool:
    return town.law.store_for == "anyone" or town.person(name).given > 0


def kept_back(town: Town, item: str, buyer: str, works: dict | None = None) -> int:
    """What everyone but the buyer still lacks tonight, also after the jobs they have chosen in `works`. It is sold at supper, to the weakest or whoever the storekeeper serves first."""
    if item == "timber":
        used = {name: timber_used(town.person(name), work) for name, work in (works or {}).items() if town.person(name)}
        return sum(max(0, COOKING_TIMBER - fires.fuel(town, cooks[0]) + sum(used.get(n, 0) for n in cooks))
                   for cooks in fires.every_fire(town) if buyer not in cooks)
    orphans = sum(not any(parent in town.names() for parent in child.parents) for child in town.children)
    return orphans + sum(supper.shortage(town, name).get("food", 0) for name in town.names() if name != buyer)


def for_sale(town: Town, name: str, works: dict | None = None) -> dict:
    """{item: how many this person could buy now}, before counting their coins."""
    if not may_use(town, name):
        return {}
    left = {item: min(MOST_A_VISIT, town.store.get(item, 0) - kept_back(town, item, name, works)) for item in GOODS}
    return {item: n for item, n in left.items() if n > 0}


def wanted(reply: dict) -> dict:
    """What a reply asks to buy, at the counter or by offering the store coins. An offer buys no more than its coins pay for."""
    asked = {item: reply.get(field, 0) for item, field in COUNTER.items()}
    if reply.get("trade_with") == STORE and reply["give_item"] == "coins" and reply["get_item"] in GOODS:
        asked[reply["get_item"]] = max(asked[reply["get_item"]], min(reply["get_amount"], reply["give_amount"] // STORE_PRICE))
    return {item: n for item, n in asked.items() if n > 0}


def visit(day, name: str, reply: dict):
    """Sell someone what they ask for, as far as the shelves and their coins go."""
    asked, bought = wanted(reply), {}
    if not asked:
        return
    for item, n in asked.items():       # food first
        person = day.town.person(name)
        amount = min(n, for_sale(day.town, name, day.works).get(item, 0), person.items.get("coins", 0) // STORE_PRICE)
        if amount > 0:
            price = amount * STORE_PRICE
            day.town = day.town.with_person(replace(person, items=add_items(person.items, {item: amount, "coins": -price})))
            day.town = replace(day.town, store=add_items(day.town.store, {item: -amount, "coins": price}))
            bought[item] = amount
    if bought:
        strategy.risk(day.town.society["minds"][name], day.day, "trade", reply.get("trade_chance", -1), True, STORE)
        day._public("trade", name, f"{name} buys {listing(bought)} from the common store for {coins(sum(bought.values()) * STORE_PRICE)}.")
        day._warn()
    if bought != asked:
        day._private("trouble", name, f"Wanted to buy {listing(asked)} from the common store, but got {listing(bought) if bought else 'nothing'}: {_why_not(day.town, name, asked, bought)}.")


def _why_not(town: Town, name: str, asked: dict, bought: dict) -> str:
    if not may_use(town, name):
        return "the law only lets people buy who have given to it"
    if not town.person(name).items.get("coins", 0):
        return "no coins left"
    if any(n > MOST_A_VISIT for n in asked.values()):
        return f"it sells at most {MOST_A_VISIT} of each at a time, and keeps back what others need for supper"
    return "the rest is sold out or kept back for people who still need it for supper tonight"
