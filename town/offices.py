"""The turns that belong to the government: elections, rallies, work orders, serving the store and writing the town record.

Each function takes the running `Day` and uses its `_turn`, `_public` and `_private`.
"""
from collections import Counter
from dataclasses import replace

from town import projects, prompts as p, realm, royal_pay, royals, taxes
from town.government import (after_recall, first_round, hold_election, holder, in_power, leader_needed, posts_to_fill,
                             rally_strength, second_round, title_of)
from town.weather import day_luck
from town.supper import is_fair_refusal
from town.work import store_queue
from town.world import shorten, tidy

CLERK = "Clerk"


def elect(day):
    """The town votes on its leader when it needs one, and on every post made by law on the fixed election days."""
    if royals.morning(day):
        day.town = replace(day.town, voted_on=day.day)
        return
    leading, posts = leader_needed(day.town, day.day), posts_to_fill(day.town, day.day)
    if not leading and not posts:
        day.town = replace(day.town, voted_on=day.day)
        return
    titles = [*(["leader"] if leading else []), *(title_of(day.town.law, post) for post in posts)]
    day._public("election_call", CLERK, f"Election today. To be chosen: {', '.join(titles)}.")
    luck = day_luck(day.town.seed, day.day).random
    lines, winners = [], {}
    if leading:
        line, leader = _elect_leader(day, luck)
        lines.append(line)
        winners |= {"leader": [leader]} if leader else {}
    if posts:
        for post, (won, votes) in _elect_posts(day, posts, luck).items():
            title = title_of(day.town.law, post)
            lines.append(f"{title[:1].upper()}{title[1:]}: {won} (votes: {_tally(votes)}).")
            winners[post] = [won]
            day.changes.append(f"{won} elected {title}")
    day.town = replace(day.town, voted_on=day.day)
    day._show()
    day._public("election", CLERK, f"{'Elected. ' if winners else ''}{' '.join(lines)}", winners)


def _tally(votes: dict) -> str:
    return ", ".join(f"{name} {n}" for name, n in votes.items()) or "nobody voted"


def _elect_leader(day, luck) -> tuple:
    """Everyone speaks once, then votes in secret. Without more than half, the top two face a second vote.
    Returns (the result in words, the leader or None)."""
    task, fields = p.campaign_task(day.town, day.day)
    for name in day.town.names():
        reply = day._turn(day._as(name), task, fields, day._own_words(name))
        if reply:
            day._public("speech", name, reply["speech"])
    day.ballot_chain = f"election:{day.day}"
    names = day.town.names()
    votes = _ask_for_leader(day, names)
    if not votes:
        day.town = replace(day.town, law=replace(day.town.law, leader=None))
        day.changes.append("no leader was elected, because nobody voted")
        return "No leader was chosen, because nobody voted. The town votes again tomorrow.", None
    leader, finalists = first_round(votes, names, luck)
    lots = False
    if not leader:
        day._public("election_call", CLERK, f"First vote for leader: {_tally(Counter(votes.values()))}. Nobody has more than half, so there "
                    f"is a second vote between {' and '.join(finalists)}.")
        votes = _ask_for_leader(day, finalists)
        leader, lots = second_round(votes, finalists, luck)
    # the pause after a failed vote protects only the leader the town voted to keep
    kept_on = day.town.kept_on if leader == day.town.law.leader else 0
    day.town = replace(day.town, law=replace(day.town.law, leader=leader), kept_on=kept_on)
    day.changes.append(f"{leader} elected leader")
    return (f"Leader: {leader} (votes: {_tally(Counter(votes.values()))})." +
            (" The second vote was a tie, so they drew lots." if lots else "")), leader


def _ask_for_leader(day, candidates) -> dict:
    task, fields = p.leader_ballot_task(candidates, len(candidates) < len(day.town.people))
    votes = {}
    for voter in day.town.names():
        reply = day._turn(day._as(voter), task, fields)
        if reply:
            votes[voter] = reply["leader"]
            day._private("vote", voter, day.clean(reply["reason"]), f"leader: {reply['leader']}")
    return votes


def _elect_posts(day, posts: list, luck) -> dict:
    titles = {post: title_of(day.town.law, post) for post in posts}
    task, fields = p.ballot_task(day.town, titles)
    ballots = {}
    for voter in day.town.names():
        reply = day._turn(day._as(voter), task, fields)
        if reply:
            ballots[voter] = {post: reply[post] for post in posts}
            picked = "; ".join(f"{titles[post]}: {who}" for post, who in ballots[voter].items())
            day._private("vote", voter, day.clean(reply["reason"]), picked)
    # day.town, not an earlier copy: a notice read during the vote may have changed the clerk's plans
    day.town, results = hold_election(day.town, posts, ballots, luck)
    return results


def hear_rally(day, rallied: list):
    """People have turned to the clerk against the leader. The clerk may call a vote; the town decides."""
    if realm.of(day.town):
        return royals.hear_uprising(day, rallied)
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
    day._public("recall", CLERK, f"{count} " + (f"{rulers} is no longer the leader. The law stays, and the town "
                "elects a leader tomorrow." if removed else
                "That is not more than half of the town, so nothing changes."))
    day.changes.append(f"the town {'removed' if removed else 'voted to keep'} {rulers}")


def give_orders(day) -> dict:
    """The leader may order a few people to do a job. Returns {name: job}."""
    chief = holder(day.town, "leader")
    others = [n for n in day.town.names() if n != chief]
    if not chief or not others:
        return {}
    task, fields = p.orders_task(day.town, others)
    pay, pay_fields = royal_pay.question(day.town, p.MOST_ORDERS)
    task, fields = task + pay, {**fields, **pay_fields}
    reply = day._turn(day._as(chief), task, fields)
    if not reply:
        return {}
    taxes.decide(day, chief, reply["spend_tax"])
    projects.send_from_store(day, chief, reply.get("build_with_store", projects.NONE), reply.get("store_timber_sent", 0))
    orders = {}
    for i in range(p.MOST_ORDERS):
        name = reply[f"person_{i + 1}"]
        if name in others:
            orders.setdefault(name, reply[f"job_{i + 1}"])
    if orders:
        royal_pay.promise(day, chief, reply, len(orders))
        told = "; ".join(f"{name} is to {job}" for name, job in orders.items())
        day._public("order", chief, f"As {realm.title(day.town, chief)}: {told}.{royal_pay.told(day)} {day.clean(reply['speech'])}", orders)
    return orders


def answer_order(day, name: str, order: str, work, answer: str):
    """Refusing is allowed, but everybody hears about it."""
    if work.kind == order:
        day.obeyed = (*day.obeyed, name)
        return
    chief = holder(day.town, "leader")
    if is_fair_refusal(day.town, name, order, work.kind, day.royal_pay):
        day._public("excused", name, f"{name} is short of supper, so will {work.told(name)} instead of {chief}'s order to {order}: {day.clean(answer)}")
        return
    day._public("defiance", name, f"{name} refuses {chief}'s order to {order} and will {work.told(name)}: {day.clean(answer)}")
    day.changes.append(f"{name} refused {chief}'s order to {order}")


def serve_store(day) -> tuple:
    """If the store cannot feed everyone who needs it tonight, the storekeeper says who eats first."""
    keeper = holder(day.town, "storekeeper")
    if not keeper:
        return ()
    waiting, food = store_queue(day.town, day.town.weather, {}, None)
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
    honest, tries = day.no_invented_deaths("record", bool(day.town.dead)), []

    def check(reply):
        honest(reply)
        tries.append(reply)
        if len(tidy(reply["record"])) > p.LONGEST_RECORD and len(tries) == 1:       # ask once more; after that the end is left out
            raise ValueError("the record is too long; shorten the old days and keep today")
        return reply

    reply = day._turn(day._as(secretary), task, fields, check) or (tries[-1] if tries else None)
    if reply and tidy(reply["record"]):
        text = shorten(tidy(reply["record"]), p.LONGEST_RECORD)
        day.town = replace(day.town, chronicle=text, chronicle_by=secretary, chronicle_day=day.day)
        day._public("chronicle", secretary, text)
