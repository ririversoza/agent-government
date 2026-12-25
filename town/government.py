"""Who holds which post, when they face a vote, and how a tyrant can be removed. Pure rules: no model here.

More than half of the town must say yes to change the law. The town always elects a leader, who directs the work but
cannot rule: on day 1, every 30 days, and the morning after the post falls empty. Other posts are made by law, and stay
empty until the next election or a new law. Between elections, people can rally to the clerk against the leader.
The clerk can only call a vote; only the town can remove anyone.
"""
from collections import Counter
from dataclasses import replace

from town import realm
from town.world import ELECTION_EVERY, POSTS, Law, Town, tidy

LONGEST_TITLE = 30
QUIET_DAYS = 3               # after a failed vote to remove them, how long before people can rally again
TAKEN = ("", "none", "nobody", "leader", "clerk", "town", "notice board")     # names that would confuse people
KEEP, CHANGE, NONE = "same as now", "change them", "none"


def holder(town: Town, post: str) -> str | None:
    """The living person who holds this post, if any."""
    if post == "leader":
        if realm.of(town):
            return realm.orders_today(town)
        return town.law.leader if town.law.leader in town.names() else None
    name = town.law.posts.get(post, (None, ""))[0]
    return name if name in town.names() else None


def title_of(law: Law, post: str) -> str:
    return law.posts[post][1]


def duties(town: Town, name: str) -> list:
    """What this person's posts let them do, in words."""
    law, found = town.law, []
    if realm.of(town):
        found += realm.duties(town, name)
    elif law.leader == name:
        found.append("You are the elected leader: you speak first at meetings and may order people to do a job, but they may "
                     "refuse, and your vote on the law counts no more than anyone else's.")
    return found + [f"You are the {title_of(law, post)}: you {what}." for post, what in POSTS.items()
                    if law.posts.get(post, (None,))[0] == name]


def _bare(text: str) -> str:
    return text.lower().strip(" .,:;!?'-").removeprefix("the ").strip()


def _title(text, plain: str, taken: list) -> str:
    """The name an agent gave a post, or the plain one if theirs is already the name of something else."""
    text = tidy(text)[:LONGEST_TITLE].strip()
    return plain if _bare(text) in {*TAKEN, *map(_bare, taken)} else text


def with_offices(law: Law, reply: dict, names: list) -> Law:
    """Add the posts an agent asked for."""
    taken = [*names, law.title]
    posts = {}
    for post in POSTS:
        if reply.get(post) in names:
            plain = [other.replace("_", " ") for other in POSTS if other != post]
            used = [*taken, *plain, *(title for _, title in posts.values())]
            posts[post] = (reply[post], _title(reply.get(f"{post}_title", ""), post.replace("_", " "), used))
    return replace(law, posts=posts)


def in_power(town: Town) -> tuple:
    """The living leader, the king and queen of a kingdom, or nobody."""
    if realm.of(town):
        return realm.rulers(town)
    return tuple(filter(None, [holder(town, "leader")]))


def leader_needed(town: Town, day: int) -> bool:
    """Day 1, every 30th day, and any morning without a living leader."""
    return day % ELECTION_EVERY == 0 or not in_power(town)


def first_round(votes: dict, names: list, luck) -> tuple:
    """`votes` is {voter: name}. Returns (winner, finalists). More than half of the votes wins at once; otherwise the two
    people with the most votes face a second vote, and people who are level draw lots for a place in it."""
    counts = Counter(name for name in votes.values() if name in names)
    ranked = _ranked(counts, luck)
    if ranked and counts[ranked[0]] * 2 > counts.total():
        return ranked[0], ()
    return None, tuple(ranked[:2])


def second_round(votes: dict, finalists: tuple, luck) -> tuple:
    """Returns (winner, were lots drawn?)."""
    counts = Counter({name: 0 for name in finalists})
    counts.update(name for name in votes.values() if name in finalists)
    return _ranked(counts, luck)[0], len(set(counts.values())) == 1


def _ranked(counts: Counter, luck) -> list:
    lots = {name: luck() for name in counts}
    return sorted(counts, key=lambda name: (-counts[name], lots[name]))


def next_election(day: int) -> int:
    """The first election day after `day`."""
    return (day // ELECTION_EVERY + 1) * ELECTION_EVERY


def posts_to_fill(town: Town, day: int) -> list:
    """The posts made by law that are up for election today. The leader is elected separately."""
    return [] if day % ELECTION_EVERY else list(town.law.posts)

def may_rally(town: Town, day: int) -> bool:
    return bool(in_power(town)) and (bool(realm.of(town)) or not town.kept_on or day > town.kept_on + QUIET_DAYS)


def rally_strength(town: Town, rallied: list) -> str:
    """"none": too few to be heard. "heard": the clerk must judge. "must": over half the town, so a vote is certain."""
    if len(rallied) * 2 > len(town.people):
        return "must"
    return "heard" if len(rallied) >= 2 and len(rallied) * 3 >= len(town.people) else "none"


def after_recall(town: Town, ballots: dict, day: int) -> tuple:
    """`ballots` is {voter: remove?}. Returns (town, removed?). More than half of the whole town must want them out."""
    if sum(ballots.values()) * 2 <= len(town.people):
        return replace(town, kept_on=day), False
    return replace(town, law=replace(town.law, leader=None)), True


def hold_election(town: Town, posts: list, ballots: dict, luck) -> tuple:
    """`ballots` is {voter: {post: name}}. Returns (town, {post: (winner, votes)}).
    Most votes wins. A tie goes to whoever holds the post already, then to a drawn lot."""
    held, results = dict(town.law.posts), {}
    for post in posts:
        votes = Counter(ballot[post] for ballot in ballots.values() if ballot.get(post) in town.names())
        now, title = held[post]
        lots = {name: luck() for name in town.names()}
        won = min(town.names(), key=lambda n: (-votes[n], n != now, lots[n]))
        held[post] = (won, title)
        results[post] = (won, dict(votes.most_common()))
    return replace(town, law=replace(town.law, posts=held)), results
