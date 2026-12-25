"""The turns that belong to a kingdom: the crowning, naming the court, blocking a law and the uprising. The rules are in `realm`."""
from dataclasses import replace

from town import prompts as p, realm
from town.weather import day_luck

CLERK = "Clerk"


def morning(day) -> bool:
    """Crown the rulers when the day has come, and fill every empty seat. Returns whether the town is a kingdom, which holds no elections."""
    luck = day_luck(day.town.seed, day.day, "crown").random
    if realm.is_due(day.town, day.day):
        _crown(day, luck)
    elif not realm.of(day.town):
        return False
    elif len(day.town.people) < realm.FEWEST:
        day.town = realm.end(day.town)
        day._public("recall", CLERK, "Too few people are left for a court, so the kingdom is over. The town elects its leader again.")
        return False
    else:
        _fill_thrones(day)
    _fill_court(day, luck)
    day._show()
    return True


def _crown(day, luck):
    names = day.town.names()
    day._public("election_call", CLERK, f"The town becomes a kingdom today. Everyone votes once, for a king and a queen, who then rule for life. They name a council of {realm.seats_for(len(names))}, a storekeeper "
                "and a scribe. From now on only the council votes on the laws, and the king or the queen can block them. If more than half of the town ever rallies against them on one day, the kingdom ends.")
    task, fields = p.crown_speech_task()
    for name in names:
        reply = day._turn(day._as(name), task, fields, day._own_words(name))
        if reply:
            day._public("speech", name, reply["speech"])
    day.ballot_chain = f"election:{day.day}"
    task, fields = p.crown_ballot_task(names)
    ballots = []
    for voter in names:
        reply = day._turn(day._as(voter), task, fields, _two_people)
        if reply:
            ballots.append((reply["king"], reply["queen"]))
            day._private("vote", voter, day.clean(reply["reason"]), f"king: {reply['king']}; queen: {reply['queen']}")
    (king, queen), counts = realm.pick_rulers(ballots, names, luck)
    day.town = realm.crown(day.town, king, queen)
    told = [", ".join(f"{name} {n}" for name, n in votes.items()) or "nobody voted" for votes in counts]
    day._public("election", CLERK, f"Crowned. King: {king} (votes: {told[0]}). Queen: {queen} (votes: {told[1]}). They rule from today.", {"king": [king], "queen": [queen]})
    day.changes.append(f"the town became a kingdom under King {king} and Queen {queen}")


def _two_people(reply):
    if reply["king"] == reply["queen"]:
        raise ValueError("king and queen must be two different people")
    return reply


def _fill_thrones(day):
    """One ruler left names the other. With both gone, the heir takes the throne first."""
    crown, living = realm.of(day.town), realm.rulers(day.town)
    if len(living) == len(realm.THRONES):
        return
    if not living:
        heir = realm.heir_of(day.town)
        day.town = _enthrone(day.town, realm.KING, heir)
        day._public("ruling", CLERK, f"Both thrones are empty. {heir} inherits the crown and is now king.")
        day.changes.append(f"{heir} inherited the crown")
        living = (heir,)
    ruler, crown = living[0], realm.of(day.town)
    throne = next(t for t in realm.THRONES if crown[t] != ruler)
    others = [n for n in day.town.names() if n != ruler]
    task, fields = p.consort_task(throne, others)
    reply = day._turn(day._as(ruler), task, fields)
    partner = day.town.person(ruler).partner
    chosen = reply["choose"] if reply else partner if partner in others else others[0]
    day.town = _enthrone(day.town, throne, chosen)
    day._public("ruling", ruler, f"{ruler} names {chosen} as {throne}.{f' {day.clean(reply['speech'])}' if reply else ''}")
    day.changes.append(f"{chosen} became {throne}")


def _enthrone(town, throne: str, name: str):
    """A ruler gives up any other seat."""
    posts = {post: held for post, held in town.law.posts.items() if held[0] != name}
    town = realm.with_realm(town, **{throne: name, "council": [n for n in realm.council(town) if n != name]})
    return replace(town, law=replace(town.law, leader=realm.rulers(town)[0], posts=posts))


def _fill_court(day, luck):
    """King and queen share the naming. Lots fill what they leave open, because no seat may stay empty."""
    seats, crown = realm.empty_seats(day.town), realm.rulers(day.town)
    for turn, ruler in enumerate(crown):
        mine = seats[turn::len(crown)]
        free = realm.without_seat(day.town, ruler) or [n for n in realm.council(day.town) if realm.COUNCILLOR not in mine]
        if not mine:
            continue
        reply = None
        if free:
            task, fields = p.appoint_task(day.town, ruler, mine, free)
            reply = day._turn(day._as(ruler), task, fields)
        named = []
        for i, post in enumerate(mine):
            free = realm.without_seat(day.town, ruler) or [n for n in realm.council(day.town) if post != realm.COUNCILLOR]
            if not free:
                continue
            wanted = reply[f"seat_{i + 1}"] if reply else None
            chosen = wanted if wanted in free else free[int(luck() * len(free))]
            if post != realm.COUNCILLOR:
                day.town = realm.unseat(day.town, chosen)       # in a small town a councillor may have to take a post instead
            day.town = realm.seat(day.town, post, chosen)
            named.append(f"{chosen} as {realm.ROYAL_TITLES.get(post, post)}")
        if named:
            day._public("ruling", ruler, f"{realm.title(day.town, ruler).capitalize()} {ruler} names {', '.join(named)}.{f' {day.clean(reply['speech'])}' if reply else ''}")


def blocked_by(day, law) -> str | None:
    """Both rulers see a law the council has passed. Returns who blocks it, if anyone."""
    for ruler in realm.rulers(day.town):
        if ruler == law.author:
            continue
        task, fields = p.assent_task(law, law.describe(day.town.names(), realm.how_laws_pass(day.town)))
        reply = day._turn(day._as(ruler), task, fields, otherwise={"speech": "", "block": "no"})
        blocks = reply["block"] == "yes"
        day._public("ruling", ruler, f"{realm.title(day.town, ruler).capitalize()} {ruler} {'blocks' if blocks else 'accepts'} \"{law.title}\". {day.clean(reply['speech'])}")
        if blocks:
            return ruler
    return None


def hear_uprising(day, rallied: list):
    """More than half of the town on one day ends the kingdom at once. Fewer are only heard."""
    if not rallied:
        return
    crown, n = " and ".join(realm.rulers(day.town)), len(day.town.people)
    risen = realm.is_uprising(day.town, rallied)
    day._public("rally", CLERK, f"{', '.join(rallied)} rally against the crown of {crown}: {len(rallied)} of {n}." + ("" if risen else " It takes more than half on one day to end the kingdom."), rallied)
    if not risen:
        return
    day.town = realm.end(day.town)
    day._show()
    day._public("recall", CLERK, f"An uprising: {len(rallied)} of {n} have turned against {crown}, so the kingdom is over. The council and the royal posts are gone too. The law stays, and the town elects a leader tomorrow.")
    day.changes.append(f"an uprising ended the rule of {crown}")
