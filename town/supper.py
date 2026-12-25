"""Tonight's supper: what each person still lacks, who is told about it, and the market between work and supper."""
from town import fires
from town.sickness import looks
from town.work import PRODUCT, feeders, makes, timber_used, would_go_hungry
from town.world import COOKING_TIMBER, FOOD_NEEDED_PER_DAY, listing

ROUNDS = 3              # someone may lack both food and timber, or be turned down once
BEFORE, AFTER_WORK, OVER = "before", "after work", "over"      # how far the day is, for what someone can still do about supper


def food_needed(town, name: str) -> int:
    """One night's food for someone and the children they will feed."""
    return FOOD_NEEDED_PER_DAY + feeders(town).count(name)


def shortage(town, name: str) -> dict:
    """What someone still lacks for one night: food for them and their children, and timber for the fire they cook on."""
    items = town.person(name).items
    missing = {"food": food_needed(town, name) - items.get("food", 0), "timber": COOKING_TIMBER - fires.fuel(town, name)}
    return {item: n for item, n in missing.items() if n > 0}


def told_to(town, person, stage: str = BEFORE, works: dict | None = None) -> str:
    """What one person is told about their own supper. The store is only mentioned as a way out if it can really help."""
    from town import shop       # it needs this file too
    night = "tomorrow" if stage == OVER else "tonight"
    missing = shortage(town, person.name)
    if stage == BEFORE and works:       # a job someone at this fire has chosen may still take timber before supper
        used = sum(timber_used(town.person(n), works.get(n)) for n in fires.around(town, person.name))
        timber = COOKING_TIMBER - fires.fuel(town, person.name) + used
        missing = {**missing, **({"timber": timber} if timber > 0 else {})}
    if not missing:
        return f"You have {'food, and your fire has enough timber,' if len(fires.around(town, person.name)) > 1 else 'enough of your own'} for supper {night}. "
    lacking = f"For supper {night} YOU ARE STILL SHORT OF {listing(missing)}{' for the fire you share' if 'timber' in missing and len(fires.around(town, person.name)) > 1 else ''}. Without both food and fuel you do not eat. "
    if stage == AFTER_WORK:
        return lacking + "Work is over, so what the common store cannot sell you must come from a neighbour. "
    least = {item: n if item == "timber" else 1 for item, n in missing.items()}      # some food helps, but half a fire does not
    sold = {item: town.store[item] for item in missing if town.store.get(item, 0) >= least[item]}
    rest = [item for item, n in missing.items() if sold.get(item, 0) < n]
    by_day = shop.for_sale(town, person.name, works) if stage == BEFORE else {}
    now = all(by_day.get(item, 0) >= least[item] for item in sold)      # by day it holds back what others still need
    if sold and (town.law.store_for == "anyone" or person.given):
        lacking += f"The common store holds {listing(sold)}, so you could {'buy it there when you choose your work, or ' if now else ''}keep coins to buy it there {night}, if others do not buy it first. "
    elif sold:
        lacking += f"The common store holds {listing(sold)}, but you must give something to the store first, so that you may buy it there. "
    return lacking + (f"The common store cannot sell you enough {' or '.join(rest)}, so that must come from work, a trade or a gift. " if rest else "")


def patients(town) -> dict:
    """{name: how they look} for everyone who is ill or weak, as anyone can see."""
    worst_first = sorted(town.people, key=lambda p: p.health)
    return {p.name: looks(p) for p in worst_first if looks(p) != "healthy"}


def needs(town) -> str:
    """Everyone's urgent needs, said out loud. Empty if there are none."""
    alone = [name for name in town.names() if len(fires.around(town, name)) == 1]
    lacks = {name: {k: n for k, n in shortage(town, name).items() if k == "food" or name in alone} for name in town.names()}
    short = [f"{name} needs {listing(missing)}" for name, missing in lacks.items() if missing] + fires.needs_timber(town)
    sick = [f"{name} is {how}" for name, how in patients(town).items()]
    return " ".join(filter(None, [f"Still short for supper tonight: {'; '.join(short)}." if short else "",
                                  f"In need of care: {'; '.join(sick)}." if sick else ""]))


def is_fair_refusal(town, name: str, ordered: str, chosen: str, pay: dict | None = None) -> bool:
    """Someone short of supper may turn down an order that would not bring what they lack, to do work that does. `pay` is what the order brings besides."""
    missing, person = {item: n for item, n in shortage(town, name).items() if n > (pay or {}).get(item, 0)}, town.person(name)

    def helps(kind):
        return PRODUCT.get(kind) in missing and makes(person, kind, town, town.weather) > 0
    return helps(chosen) and not helps(ordered)


def _someone_has_spare(town, name: str, missing: dict) -> bool:
    def spare(p, item):
        return p.items.get(item, 0) > food_needed(town, p.name) if item == "food" else p.items.get(item, 0) and fires.fuel(town, p.name) > COOKING_TIMBER
    return any(spare(p, item) for p in town.people if p.name != name for item in missing)


def open_market(day, brought: dict, first: tuple = ()):
    """After work and before supper, whoever would go without asks a neighbour, weakest first. Nobody has to help."""
    from town import prompts as p       # it needs this file too
    gave_up, turned_down = set(), {}
    for _ in range(ROUNDS):
        for name in sorted(would_go_hungry(day.town, first), key=lambda n: day.town.person(n).health):
            missing = shortage(day.town, name)
            if name in gave_up or name not in would_go_hungry(day.town, first) or not _someone_has_spare(day.town, name, missing):
                continue
            mates = fires.around(day.town, name) if "food" not in missing else (name,)       # their timber is already counted
            others = [n for n in day.town.names() if n not in mates and n not in turned_down.get(name, ())]
            if not others:
                continue
            task, fields = p.supper_task(day.town.person(name), missing, others, brought, turned_down.get(name, ()))
            reply = day._turn(day._as(name), task, fields)
            if not reply or reply["ask"] == "nobody":
                gave_up.add(name)
                continue
            if not _ask(day, name, reply, first):
                turned_down[name] = (*turned_down.get(name, ()), reply["ask"])


def _leaves_a_mate_hungry(town, buyer: str, seller: str, give: dict, get: dict, first: tuple = ()) -> bool:
    """Would a swap take the timber from under someone who shares a fire with either of them, and has no say in it?"""
    from town.work import trade
    others = {*fires.around(town, buyer), *fires.around(town, seller)} - {buyer, seller}
    if not others:
        return False
    return bool(others & set(would_go_hungry(trade(town, buyer, seller, give, get), first)) - set(would_go_hungry(town, first)))


def _ask(day, name: str, reply: dict, first: tuple = ()) -> bool:
    """Ask one neighbour. Returns whether they agreed."""
    seller, item = reply["ask"], reply["want"]
    wanted, there = reply["want_amount"], day.town.person(seller).items.get(item, 0)
    if not there:
        day._private("trouble", name, f"Asked {seller} for {listing({item: wanted})}, but {seller} has none.")      # nobody is told what others own
        return False
    amount, coin = min(wanted, there), reply["pay_with"]
    offered = 0 if coin in ("nothing", item) else min(reply["pay_amount"], day.town.person(name).items.get(coin, 0))

    def swap(amount):
        pay = -(-offered * amount // wanted)        # less than was asked for costs less, rounded up
        return {coin: pay} if pay else {}, {item: amount}

    amount = next((n for n in range(amount, 0, -1) if not _leaves_a_mate_hungry(day.town, name, seller, *swap(n), first)), 0)
    asked = ({coin: offered} if offered else {}, {item: wanted})
    if not amount:
        day._private("trouble", name, f"Asked {seller} for {listing({item: wanted})}, but others at {seller}'s fire or yours need it for their own supper.")
        return False
    return day.bargain(name, seller, *swap(amount), day.clean(reply["speech"]), asked=asked)
