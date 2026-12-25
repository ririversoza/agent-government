"""Stealing, accusing and punishing. Pure rules: code knows who stole, but the town has to judge for itself."""
from collections import Counter
from dataclasses import replace

from town import abroad, realm
from town.government import holder, in_power
from town.world import STORE, Law, Town, add_items, listing

MOST_STOLEN, CHANCE_SEEN = 3, 0.5
FINE, PAYBACK = 5, 3
ACCUSERS_NEEDED = 2          # one is enough in a town of 3 or fewer, or for a broken promise
DAYS_BETWEEN_TRIALS = 3      # nobody can be put on trial again at once
BROKEN_PROMISE = "breaking a promise"
CHARGES = ("theft", BROKEN_PROMISE, "abusing a post")
TAKES_POSTS = ("loses posts", "banishment")
THEFT_IS_FRESH = 5           # days
PROMISE_IS_FRESH = 10
PUNISHMENTS = {              # mildest first, so a tie picks the milder one
    "warning": "nothing more happens",
    "pay back": f"gives the accuser up to {PAYBACK} coins",
    "fine": f"pays up to {FINE} coins to the common store",
    "loses posts": "may not keep any post they hold",
    "banishment": "must leave the town for good",
}


def steal(town: Town, thief: str, victim: str, item: str, luck) -> tuple:
    """Take up to 3 of one item in secret. Returns (town, how many, who saw it or None)."""
    guest = victim in abroad.guests(town)
    owner = town.store if victim == STORE else abroad.belongings(town, victim) if guest else getattr(town.person(victim), "items", {})
    amount = min(MOST_STOLEN, owner.get(item, 0)) if victim != thief else 0
    if not amount:
        return town, 0, None
    left = add_items(owner, {item: -amount})
    town = replace(town, store=left) if victim == STORE else abroad.rob(town, victim, item, amount) if guest else town.with_person(replace(town.person(victim), items=left))
    person = town.person(thief)
    town = town.with_person(replace(person, items=add_items(person.items, {item: amount}), thefts=person.thefts + 1))
    others = [name for name in town.names() if name != thief]
    seen = luck() < CHANCE_SEEN and others
    return town, amount, others[int(luck() * len(others))] if seen else None


def may_be_tried(town: Town, name: str, day: int) -> bool:
    """A king and queen stand above the courts: only an uprising can touch them."""
    return name not in realm.rulers(town) and name in town.names() and day - town.tried.get(name, -DAYS_BETWEEN_TRIALS) >= DAYS_BETWEEN_TRIALS


def possible_charges(town: Town, day: int) -> list:
    """Only what someone could really have done: no theft charge if nothing is missing, no broken promise if none was made."""
    fresh = town.last_theft is not None and day - town.last_theft <= THEFT_IS_FRESH
    # someone who kept their own side of a bargain may still be waiting for the other side
    promised = any(c["status"] == "late" or c["status"] == "paid" and day - c["due"] <= PROMISE_IS_FRESH for c in town.society.get("contracts", []))
    real = {"theft": fresh, BROKEN_PROMISE: bool(town.law.rule) or promised,
            "abusing a post": bool(in_power(town) or any(holder(town, post) for post in town.law.posts))}
    return [charge for charge in CHARGES if real[charge]]


def pick_case(town: Town, accusations: list, day: int) -> tuple | None:
    """One trial a day: whoever most people accuse, or the first named. Cases with too few accusers come last.
    `accusations` is [(accuser, accused, charge, ...)]."""
    heard = [a for a in accusations if may_be_tried(town, a[1], day)]
    heard = [a for a in heard if has_backing(town, accusations, a)] or heard
    if not heard:
        return None
    most = Counter(accused for _, accused, *_ in heard).most_common(1)[0][0]
    return next(a for a in heard if a[1] == most)


def enough_accusers(town: Town, count: int, charge: str) -> bool:
    """Often only one person was wronged by a broken promise, so their word alone brings it to trial."""
    return count >= (1 if len(town.people) <= 3 or charge == BROKEN_PROMISE else ACCUSERS_NEEDED)


def has_backing(town: Town, accusations: list, case: tuple) -> bool:
    accusers = {by for by, who, *_ in accusations if who == case[1]}
    return enough_accusers(town, len(accusers), case[2])


def verdict(ballots: dict, jurors: int) -> str | None:
    """`ballots` is {juror: punishment, or None for not guilty}. More than half of all jurors must say guilty.
    Returns the punishment most of them want, or None."""
    guilty = Counter(wanted for wanted in ballots.values() if wanted)
    if sum(guilty.values()) * 2 <= jurors:
        return None
    return max(PUNISHMENTS, key=lambda kind: guilty[kind])


def _pay(town: Town, payer: str, most: int, to: str) -> tuple:
    person = town.person(payer)
    coins = min(most, person.items.get("coins", 0))
    town = town.with_person(replace(person, items=add_items(person.items, {"coins": -coins})))
    if to == STORE:
        return replace(town, store=add_items(town.store, {"coins": coins})), coins
    other = town.person(to)
    return town.with_person(replace(other, items=add_items(other.items, {"coins": coins}))), coins


def without_posts(law: Law, name: str) -> Law:
    """The same law with this person's posts left empty, until the next election or a new law."""
    return replace(law, leader=None if law.leader == name else law.leader,
                   posts={k: ("", title) if n == name else (n, title) for k, (n, title) in law.posts.items()})


def _lose_posts(town: Town, name: str) -> Town:
    return realm.unseat(replace(town, law=without_posts(town.law, name)), name)


def punish(town: Town, name: str, accuser: str, punishment: str, day: int) -> tuple:
    """Carry out what the town decided. Returns (town, what happened)."""
    if punishment == "pay back":
        town, coins = _pay(town, name, PAYBACK, accuser)
        return town, f"{name} gives {accuser} {listing({'coins': coins})}."
    if punishment == "fine":
        town, coins = _pay(town, name, FINE, STORE)
        return town, f"{name} pays {listing({'coins': coins})} to the common store."
    if punishment == "loses posts":
        return _lose_posts(town, name), f"{name} may not keep any post."
    if punishment == "banishment":
        town = _lose_posts(town, name)
        return (replace(town, people=tuple(p for p in town.people if p.name != name), gone=(*town.gone, (name, day))),
                f"{name} must leave the town for good, and takes their things with them.")
    return town, f"{name} is warned."
