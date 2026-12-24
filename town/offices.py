"""The turns that belong to the government: elections, rallies, work orders, serving the store and writing the town record.

Each function takes the running `Day` and uses its `_turn`, `_public` and `_private`.
"""
from collections import Counter
from dataclasses import asdict, replace

from town import prompts as p
from town.government import (after_recall, first_election_due, first_leader, hold_election, holder, in_power, posts_to_fill, rally_strength,
                             title_of)
from town.weather import day_luck
from town.work import store_queue
from town.world import Law, tidy

CLERK = "Clerk"


def post_name(law, what: str) -> str:
    return "leader" if what == "leader" else law.council_name if what == "council" else title_of(law, what)


def elect_first_leader(day):
    """Day 1: everyone speaks once, then votes in secret for a leader or for nobody."""
    task, fields = p.campaign_task(day.day)
    day._public("election_call", CLERK, "The town has no law yet. Today it may choose a first leader, or nobody.")
    for name in day.town.names():
        reply = day._turn(day._as(name), task, fields, day._own_words(name))
        if reply:
            day._public("speech", name, reply["speech"])
    day.ballot_chain = f"election:{day.day}"
    votes = {}
    for voter in day.town.names():
        reply = day._turn(day._as(voter), *p.first_ballot_task(day.town))
        if reply:
            votes[voter] = reply["leader"]
            day._private("vote", voter, day.clean(reply["reason"]), f"leader: {reply['leader']}")
    leader = first_leader(day.town, votes, day_luck(day.town.seed, day.day).random)
    tally = ", ".join(f"{name} {n}" for name, n in Counter(votes.values()).most_common()) or "nobody voted"
    day.town = replace(day.town, voted_on=day.day)
    if not leader:
        day._public("election", CLERK, f"No leader was chosen (votes: {tally}).", {})
        day.changes.append("no first leader was elected")
        return
    law = Law("the town", "The First Election", "leader", leader=leader, day=day.day)
    day.town = replace(day.town, law=law)
    lot = " Tied people drew lots." if _tied(votes, leader) else ""
    day._public("election", CLERK, f"Elected. Leader: {leader} (votes: {tally}).{lot}", {"leader": [leader]})
    day._public("law", CLERK, f'New law, "{law.title}". {law.describe(day.town.names())}', asdict(law))
    day.changes.append(f"{leader} elected the first leader")
    day._show()


def _tied(votes: dict, leader: str) -> bool:
    counts = Counter(votes.values())
    return any(n == counts[leader] for name, n in counts.items() if name != leader)


def elect(day):
    """On election day, vote on every post."""
    town = day.town
    if first_election_due(town, day.day):
        return elect_first_leader(day)
    seats = posts_to_fill(town, day.day)
    if not seats:
        day.town = replace(town, voted_on=day.day)
        return
    names = {what: post_name(town.law, what) for what in seats}
    day._public("election_call", CLERK, "Election today. To be chosen: " + ", ".join(
        f"{names[what]} ({count} seats)" if what == "council" else names[what] for what, count in seats.items()) + ".")
    day.ballot_chain = f"election:{day.day}"
    task, fields = p.ballot_task(town, seats, names)
    ballots = {}
    for voter in town.names():
        reply = day._turn(day._as(voter), task, fields)
        if reply:
            ballots[voter] = {what: [reply["council_1"], reply["council_2"]] if what == "council" else [reply[what]]
                              for what in seats}
            picked = "; ".join(f"{names[what]}: {' and '.join(dict.fromkeys(who))}" for what, who in ballots[voter].items())
            day._private("vote", voter, day.clean(reply["reason"]), picked)
    # day.town, not the copy above: a notice read during the vote may have changed the clerk's plans
    day.town, results = hold_election(day.town, seats, ballots, day_luck(town.seed, day.day).random)
    day.town = replace(day.town, voted_on=day.day)
    day._show()
    lines = []
    for what, (won, votes) in results.items():
        tally = ", ".join(f"{name} {n}" for name, n in votes.items()) or "nobody voted"
        lines.append(f"{names[what][:1].upper()}{names[what][1:]}: {', '.join(won)} (votes: {tally}).")
        day.changes.append(f"{' and '.join(won)} elected {names[what]}")
    day._public("election", CLERK, "Elected. " + " ".join(lines), {k: list(v[0]) for k, v in results.items()})


def hear_rally(day, rallied: list):
    """People have turned to the clerk against whoever is in power. The clerk may call a vote; the town decides."""
    strength = rally_strength(day.town, rallied)
    if not rallied:
        return
    rulers = " and ".join(in_power(day.town))
    day._public("rally", CLERK, f"{', '.join(rallied)} rally to the clerk against {rulers}." +
                (" Too few to be heard today." if strength == "none" else ""), rallied)
    if strength == "none":
        return
    if strength == "heard":
        task, fields = p.ruling_task(day.town, rallied, rulers)
        ruling = day._turn(day._as_clerk, task, fields, otherwise={"speech": "Let the town decide.", "tyranny": "yes"})
        called = ruling["tyranny"] == "yes"
        day._public("ruling", CLERK, f"{'I call a vote' if called else 'I call no vote'}. {day.clean(ruling['speech'])}")
        if not called:
            return
    else:
        day._public("ruling", CLERK, "More than half the town has rallied, so there must be a vote.")
    day.ballot_chain = f"recall:{day.day}"
    task, fields = p.recall_task(rulers)
    ballots = {}
    for voter in day.town.names():
        reply = day._turn(day._as(voter), task, fields)
        if reply:
            ballots[voter] = reply["remove"] == "yes"
            day._private("vote", voter, day.clean(reply["reason"]), "remove them" if ballots[voter] else "keep them")
    day.town, removed = after_recall(day.town, ballots, day.day)
    day._show()
    count = f"{sum(ballots.values())} of {len(day.town.people)} voted to remove {rulers}."
    day._public("recall", CLERK, f"{count} " + (f"{rulers} no longer decide{'s' if ' and ' not in rulers else ''} alone. "
                "The law stays, but from now on more than half of the town must say yes to change it." if removed else
                "That is not more than half of the town, so nothing changes."))
    day.changes.append(f"the town {'removed' if removed else 'voted to keep'} {rulers}")


def give_orders(day) -> dict:
    """The work chief may order a few people to do a job. Returns {name: job}."""
    chief = holder(day.town, "work_chief")
    others = [n for n in day.town.names() if n != chief]
    if not chief or not others:
        return {}
    title = title_of(day.town.law, "work_chief")
    task, fields = p.orders_task(day.town, title, others)
    reply = day._turn(day._as(chief), task, fields)
    if not reply:
        return {}
    orders = {}
    for i in range(p.MOST_ORDERS):
        name = reply[f"person_{i + 1}"]
        if name in others:
            orders.setdefault(name, reply[f"job_{i + 1}"])
    if orders:
        told = "; ".join(f"{name} is to {job}" for name, job in orders.items())
        day._public("order", chief, f"As {title}: {told}. {day.clean(reply['speech'])}", orders)
    return orders


def answer_order(day, name: str, order: str, work, answer: str):
    """Refusing is allowed, but everybody hears about it."""
    if work.kind == order:
        return
    chief = holder(day.town, "work_chief")
    day._public("defiance", name, f"{name} refuses {chief}'s order to {order} and will {work.told(name)}: {day.clean(answer)}")
    day.changes.append(f"{name} refused {chief}'s order to {order}")


def serve_store(day, works) -> tuple:
    """If the store cannot feed everyone who needs it tonight, the storekeeper says who eats first."""
    keeper = holder(day.town, "storekeeper")
    if not keeper:
        return ()
    waiting, food = store_queue(day.town, day.town.weather, works, day_luck(day.town.seed, day.day).random)
    if not 0 < food < sum(waiting.values()):
        return ()
    title = title_of(day.town.law, "storekeeper")
    task, fields = p.serving_task(day.town, title, waiting, food)
    reply = day._turn(day._as(keeper), task, fields)
    if not reply:
        return ()
    first = tuple(dict.fromkeys(reply[f"serve_{i + 1}"] for i in range(p.MOST_SERVED_FIRST)
                                if reply[f"serve_{i + 1}"] in waiting))
    if first:
        day._public("serving", keeper, f"As {title}, with {food} food for {len(waiting)} hungry people, serves first: "
                    f"{', '.join(first)}. {day.clean(reply['speech'])}", list(first))
    return first


def write_record(day):
    """The secretary rewrites the one short history that everybody, newcomers included, is given to read."""
    secretary = holder(day.town, "secretary")
    if not secretary:
        return
    title = title_of(day.town.law, "secretary")
    task, fields = p.record_task(day.town, title, day.night_facts)
    reply = day._turn(day._as(secretary), task, fields, day.no_invented_deaths("record", bool(day.town.dead)))
    if reply and day.clean(reply["record"]):
        text = tidy(day.clean(reply["record"]))[:p.LONGEST_RECORD]
        day.town = replace(day.town, chronicle=text, chronicle_by=secretary, chronicle_day=day.day)
        day._public("chronicle", secretary, text)
