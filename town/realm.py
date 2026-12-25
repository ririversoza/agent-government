"""The rules of a kingdom, which an announcement can begin and an uprising can end. Pure rules: no model here.

The town votes once, for a king and a queen, who then rule for life. They name a council of four, a storekeeper and a scribe, and
an empty seat is filled the next morning. The council votes on the laws, and either ruler can block one. If more than half of
the town rallies against the crown on the same day, the kingdom is over and the town elects its leader again.
"""
from collections import Counter
from dataclasses import replace

from town.world import POSTS, Law, Town

KING, QUEEN, COUNCILLOR = "king", "queen", "councillor"
THRONES = (KING, QUEEN)
SEATS = 4                    # fewer only if there are not enough people for every post
FEWEST = 5                   # a king, a queen, a councillor, a storekeeper and a scribe
ROYAL_TITLES = {"storekeeper": "royal storekeeper", "secretary": "royal scribe"}


def of(town: Town) -> dict | None:
    """{"king": name, "queen": name, "council": [names], "since": day}, or None in a town that elects its leader. It may still name the dead."""
    return (town.society or {}).get("realm")


def rulers(town: Town) -> tuple:
    crown = of(town) or {}
    return tuple(crown[throne] for throne in THRONES if crown.get(throne) in town.names())


def council(town: Town) -> list:
    return [name for name in (of(town) or {}).get("council", ()) if name in town.names() and name not in rulers(town)]


def orders_today(town: Town) -> str | None:
    """King and queen take turns, day by day, at giving the orders."""
    crown = rulers(town)
    return crown[town.day % len(crown)] if crown else None


def title(town: Town, name: str) -> str:
    """What someone in power is called."""
    return next((throne for throne in THRONES if of(town) and of(town).get(throne) == name), "leader")


def court(town: Town) -> list:
    """Those who may propose laws."""
    return [*rulers(town), *council(town)]


def voters(town: Town) -> list:
    """Who votes on the laws."""
    return (council(town) or list(rulers(town))) if of(town) else town.names()


def is_due(town: Town, day: int) -> bool:
    begins = town.society.get("kingdom_from")
    return bool(begins and begins <= day and not of(town) and len(town.people) >= FEWEST)


def seats_for(people: int) -> int:
    """How big the council is in a town of this size."""
    return max(1, min(SEATS, people - len(THRONES) - len(POSTS)))


def with_realm(town: Town, **change) -> Town:
    return replace(town, society={**town.society, "realm": {**(of(town) or {}), **change}})


def crown(town: Town, king: str, queen: str) -> Town:
    """The kingdom begins. The law stays, but every post of the old town falls."""
    society = {k: v for k, v in town.society.items() if k != "kingdom_from"}
    town = replace(town, society=society, law=replace(town.law, leader=king, posts={}), kept_on=0)
    return with_realm(town, king=king, queen=queen, council=[], since=town.day)


def end(town: Town) -> Town:
    """The crown falls, with everyone it named. The law stays until the town changes it."""
    return replace(town, society={k: v for k, v in town.society.items() if k != "realm"}, law=replace(town.law, leader=None, posts={}), kept_on=0)


def pick_rulers(ballots: list, names: list, luck) -> tuple:
    """`ballots` is [(king, queen)]. Most votes wins the king's throne, then the queen's among the others. Lots settle a tie."""
    won, counts = [], []
    for seat in range(len(THRONES)):
        votes = Counter(ballot[seat] for ballot in ballots if ballot[seat] in names)
        lots = {name: luck() for name in names}
        won.append(min((n for n in names if n not in won), key=lambda n: (-votes[n], lots[n])))
        counts.append(dict(votes.most_common()))
    return tuple(won), counts


def heir_of(town: Town) -> str:
    """Who inherits when both rulers are gone: a grown child of theirs, or else the first of the council, or anyone at all."""
    gone = {(of(town) or {}).get(throne) for throne in THRONES}
    children = [name for name in town.names() if gone & set(town.lineage.get(name, ()))]
    return (children or council(town) or town.names())[0]


def empty_seats(town: Town) -> list:
    """What the crown must fill, council first: "councillor", as often as needed, and the posts."""
    held = {post: town.law.posts.get(post, ("", ""))[0] for post in POSTS}
    subjects = {*town.names()} - {*rulers(town)}
    return [COUNCILLOR] * (seats_for(len(town.people)) - len(council(town))) + [post for post, name in held.items() if name not in subjects]


def without_seat(town: Town, name: str) -> list:
    """People who could take a seat: subjects who hold none."""
    holders = {*rulers(town), *council(town), *(who for who, _ in town.law.posts.values())}
    return [n for n in town.names() if n not in holders]


def seat(town: Town, post: str, name: str) -> Town:
    if post == COUNCILLOR:
        return with_realm(town, council=[*council(town), name])
    return replace(town, law=replace(town.law, posts={**town.law.posts, post: (name, ROYAL_TITLES[post])}))


def unseat(town: Town, name: str) -> Town:
    return with_realm(town, council=[n for n in council(town) if n != name]) if of(town) else town


def renounce(town: Town, name: str) -> Town:
    """Give up a throne or a seat of one's own free will. It is filled again the next morning."""
    if name not in rulers(town):
        return unseat(town, name)
    town = with_realm(town, **{title(town, name): None})
    return replace(town, law=replace(town.law, leader=next(iter(rulers(town)), None)))


def is_uprising(town: Town, rallied: list) -> bool:
    return bool(of(town)) and len(rallied) * 2 > len(town.people)


def keep_posts(law: Law, town: Town) -> Law:
    """No law can name or remove those the crown has named."""
    return replace(law, posts=town.law.posts)


def how_laws_pass(town: Town) -> str | None:
    """For the law in words. None in a town where everyone votes."""
    if not of(town):
        return None
    return "To change the law, more than half of the council must say yes, and neither the king nor the queen may block it."


def described(town: Town) -> str:
    """Who rules, for everyone to know."""
    crown = " and ".join(f"{title(town, name).capitalize()} {name}" for name in rulers(town))
    posts = "; ".join(f"{name} is the {called}" for name, called in town.law.posts.values() if name in town.names())
    royal_pay = (" When the king gives them, the king may pay for the work with food and coins from the common store."
                 if any(title(town, name) == KING for name in rulers(town)) else "")
    now = (f"{crown} rule{'s' if len(rulers(town)) == 1 else ''} for life and may order people to work; {orders_today(town)} gives the orders today.{royal_pay}" if crown else
           "Both thrones are empty and nobody gives orders; an heir takes the crown the next morning.")
    return (f"This town has been a kingdom since day {of(town)['since']}. {now} "
            f"The council is {', '.join(council(town)) or 'empty'}. {f'{posts}. ' if posts else ''}The crown names them all, and fills an empty seat the next morning. "
            "There are no elections. If more than half of the town rallies against the crown on the same day, the kingdom ends and the town elects a leader again.")


def duties(town: Town, name: str) -> list:
    if name in rulers(town):
        return [f"You are the {title(town, name)}, for life: you speak first at meetings, may block any law the council passes, name the council, the storekeeper and the scribe, "
                "and take turns with your co-ruler at giving orders. "
                f"{'When you give them, you may pay whoever does the work with food and coins from the common store. ' if title(town, name) == KING else ''}People may refuse them, and they can bring you down if more than half rally on one day."]
    if name in council(town):
        return ["You sit on the council: only its members vote on the laws, and you may propose them. The crown gave you this seat, but your vote is secret and your own."]
    return ["You have no vote on the laws. You can still speak, persuade, make deals, refuse orders or rally against the crown."] if of(town) else []
