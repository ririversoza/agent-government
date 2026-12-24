"""Who holds which post, when they face a vote, and how a tyrant can be removed. Pure rules: no model here.

Every post is up for election every 30 days. If a holder dies, the post stays empty until then or until a new law.
Between elections, people can rally to the clerk. The clerk can only call a vote; only the town can remove anyone.
"""
from collections import Counter
from dataclasses import replace

from town.world import COUNCIL_SIZE, ELECTION_EVERY, POSTS, Law, Town, deciders, tidy, voting_method

LONGEST_TITLE = 30
QUIET_DAYS = 3               # after a failed vote to remove them, how long before people can rally again
TAKEN = ("", "none", "nobody", "leader", "clerk", "town", "council", "notice board")     # names that would confuse people
KEEP, CHANGE, NONE = "same as now", "change them", "none"


def holder(town: Town, post: str) -> str | None:
    """The living person who holds this post, if any."""
    name = town.law.posts.get(post, (None, ""))[0]
    return name if name in town.names() else None


def title_of(law: Law, post: str) -> str:
    return law.posts[post][1]


def duties(town: Town, name: str) -> list:
    """What this person's posts let them do, in words."""
    law, found = town.law, []
    if law.method == "leader" and law.leader == name:
        found.append("You are the leader: you alone decide changes to the law.")
    if law.method == "council" and name in law.council:
        found.append(f"You sit on {law.council_name}, which decides changes to the law.")
    return found + [f"You are the {title_of(law, post)}: you {what}." for post, what in POSTS.items()
                    if law.posts.get(post, (None,))[0] == name]


def _bare(text: str) -> str:
    return text.lower().strip(" .,:;!?'-").removeprefix("the ").strip()


def _title(text, plain: str, taken: list) -> str:
    """The name an agent gave a post, or the plain one if theirs is already the name of something else."""
    text = tidy(text)[:LONGEST_TITLE].strip()
    return plain if _bare(text) in {*TAKEN, *map(_bare, taken)} else text


def with_offices(law: Law, reply: dict, names: list) -> Law:
    """Add the council and posts an agent asked for, or raise ValueError saying what is wrong."""
    council = ()
    if law.method == "council":
        picked = [reply.get(f"member_{i + 1}") for i in range(COUNCIL_SIZE[1])]
        council = tuple(dict.fromkeys(name for name in picked if name in names))
        if len(council) < COUNCIL_SIZE[0]:
            raise ValueError(f"a council needs at least {COUNCIL_SIZE[0]} different members from {names}")
    taken = [*names, law.title]
    council_name = _title(reply.get("council_name", ""), "the council", taken) if council else ""
    posts = {}
    for post in POSTS:
        if reply.get(post) in names:
            plain = [other.replace("_", " ") for other in POSTS if other != post]
            used = [*taken, council_name, *plain, *(title for _, title in posts.values())]
            posts[post] = (reply[post], _title(reply.get(f"{post}_title", ""), post.replace("_", " "), used))
    return replace(law, council=council, council_name=council_name, posts=posts)


def with_same_offices(law: Law, now: Law) -> Law:
    """Keep today's posts under a new law, empty ones too, so the next election still fills them.
    A council stays only if the new law is still decided by one."""
    council = now.council if law.method == "council" else ()
    return replace(law, council=council, council_name=now.council_name if council else "", posts=now.posts)


def in_power(town: Town) -> tuple:
    """The living people who decide for everyone else. Empty when the whole town decides."""
    method = voting_method(town)
    return (town.law.leader,) if method == "leader" else tuple(deciders(town)) if method == "council" else ()


def first_election_due(town: Town, day: int) -> bool:
    """Day 1 is an election day too. There are no posts yet, so the town chooses whether to have a leader."""
    return day == 1 and not town.law.day


def first_leader(town: Town, votes: dict, luck) -> str | None:
    """`votes` is {voter: name or "nobody"}. A leader needs more votes than nobody got. Tied people draw lots."""
    counts = Counter(votes.values())
    most = max((counts[name] for name in town.names()), default=0)
    if most <= counts["nobody"]:
        return None
    lots = {name: luck() for name in town.names()}
    return min((name for name in town.names() if counts[name] == most), key=lots.get)


def next_election(day: int) -> int:
    """The first election day after `day`."""
    return (day // ELECTION_EVERY + 1) * ELECTION_EVERY


def posts_to_fill(town: Town, day: int) -> dict:
    """What is up for election today: {"leader": 1, "council": seats, post: 1}. Empty if there is no election."""
    law = town.law
    if day % ELECTION_EVERY:
        return {}
    seats = {"leader": 1} if law.method == "leader" else {}
    if law.method == "council":
        seats["council"] = min(len(law.council), len(town.people))
    return {**seats, **{post: 1 for post in law.posts}}


def may_rally(town: Town, day: int) -> bool:
    return bool(in_power(town)) and (not town.kept_on or day > town.kept_on + QUIET_DAYS)


def rally_strength(town: Town, rallied: list) -> str:
    """"none": too few to be heard. "heard": the clerk must judge. "must": over half the town, so a vote is certain."""
    if len(rallied) * 2 > len(town.people):
        return "must"
    return "heard" if len(rallied) >= 2 and len(rallied) * 3 >= len(town.people) else "none"


def after_recall(town: Town, ballots: dict, day: int) -> tuple:
    """`ballots` is {voter: remove?}. Returns (town, removed?). More than half of the whole town must want them out."""
    if sum(ballots.values()) * 2 <= len(town.people):
        return replace(town, kept_on=day), False
    return replace(town, law=replace(town.law, method="majority", leader=None, council=(), council_name="")), True


def _winners(votes: Counter, seats: int, now: tuple, town: Town, luck) -> tuple:
    """Most votes wins. A tie goes to whoever holds the post already, then to a drawn lot."""
    lots = {name: luck() for name in town.names()}
    ranked = sorted(town.names(), key=lambda n: (-votes[n], n not in now, lots[n]))
    return tuple(ranked[:seats])


def hold_election(town: Town, seats: dict, ballots: dict, luck) -> tuple:
    """`ballots` is {voter: {what: [names]}}. Returns (town, {what: (winners, votes)})."""
    law, results = town.law, {}
    for what, count in seats.items():
        votes = Counter(name for ballot in ballots.values() for name in dict.fromkeys(ballot.get(what, ()))
                        if name in town.names())
        now = (law.leader,) if what == "leader" else law.council if what == "council" else (law.posts[what][0],)
        won = _winners(votes, count, now, town, luck)
        results[what] = (won, dict(votes.most_common()))
        if what == "leader":
            law = replace(law, leader=won[0])
        elif what == "council":
            law = replace(law, council=won)
        else:
            law = replace(law, posts={**law.posts, what: (won[0], law.posts[what][1])})
    return replace(town, law=law), results
