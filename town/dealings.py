"""The turns between people: the merchant, stealing, whispers, trials, feelings and evenings.

Each function takes the running `Day` and uses its `_turn`, `_public` and `_private`, like `offices`.
"""
from dataclasses import replace

from town import strategy, mind, learning
from town import prompts as p
from town.family import children_born, grow_old, grown_up, spend_evening
from town.government import holder
from town.justice import TAKES_POSTS, has_backing, pick_case, punish, steal, verdict, without_posts
from town.market import PRICES, Merchant, can_deal, deal, merchant_is_here
from town.people import free_name, join_as_adult
from town.ties import FEELINGS, feel
from town.weather import day_luck
from town.world import COUNCIL_SIZE, STORE, heir, listing, tidy

CLERK, TOWN = "Clerk", "Town"
NOTES_KEPT, LONGEST_WHISPER = 6, 200


def _note(day, name: str, text: str):
    """Something only this person knows from now on."""
    person = day.town.person(name)
    if person:
        day.town = day.town.with_person(replace(person, notes=(*person.notes, f"Day {day.day}: {text}")[-NOTES_KEPT:]))


# --- the merchant ---------------------------------------------------------------------------------------

def merchant_arrives(day):
    if merchant_is_here(day.day):
        day._public("merchant", TOWN, f"The travelling merchant is here today. {PRICES}")


def open_market(day, order: list):
    """Everyone with something to spend or sell may deal once. A storekeeper may also deal for the common store."""
    if not merchant_is_here(day.day):
        return
    merchant, keeper = Merchant(), holder(day.town, "storekeeper")
    turns = [(keeper, STORE)] * bool(keeper) + [(name, name) for name in order]
    for name, owner in turns:
        if not can_deal(day.town, owner):
            continue
        task, fields = p.deal_task(day.town, merchant, owner)
        reply = day._turn(day._as(name), task, fields)
        if not reply:
            continue
        day.town, merchant, said = deal(day.town, merchant, owner, (reply["sell_item"], reply["sell_amount"]),
                                        (reply["buy_item"], reply["buy_amount"]))
        if said:
            whose = " for the common store" if owner == STORE else ""
            day._public("deal", name, f"{name} {said}{whose}.")
            day._warn()         # selling food can leave the seller, or those who need the store, in danger


# --- stealing and trials --------------------------------------------------------------------------------

def theft(day, thief: str, victim: str, item: str, chance=-1):
    luck = day_luck(day.town.seed, day.day, f"theft by {thief}").random
    day.town, amount, witness = steal(day.town, thief, victim, item, luck)
    strategy.risk(day.town.society["minds"][thief], day.day, "take goods", chance, bool(amount), victim)["chain"] = f"theft:{day.day}:{thief}"
    if not amount:
        return
    m = day.town.society["minds"][thief]
    mind.react(m, day.day, victim, guilt=m["values"]["honesty"]//3, anxiety=15, greed=10)
    mind.shift(m["traits"], honesty=-2, materialism=1)
    learning.record(m, day.day, "theft", f"Took {amount} {item} from {victim}", target=victim, chain=f"theft:{day.day}:{thief}")
    mind.remember(m, day.day, "theft", f"I stole {amount} {item} from {victim}", victim, 91)
    if witness:
        mind.claim(day.town.society["minds"][witness], day.day, witness,
                   f"I saw {thief} take {amount} {item} from {victim}", thief, "witness")
    day.town = replace(day.town, last_theft=day.day)
    loot, whose = listing({item: amount}), "the common store" if victim == STORE else victim
    day._private("truth", thief, f"{thief} secretly took {loot} from {whose}. " +
                 (f"{witness} saw it." if witness else "Nobody saw it."),
                 {"victim": victim, "item": item, "amount": amount, "witness": witness})
    day._public("theft", TOWN, f"{loot} is missing from {whose}. Someone must have taken it.")
    day.changes.append(f"{loot} was stolen from {whose}")
    _note(day, thief, f"I secretly took {loot} from {whose}.")
    if witness:
        _note(day, witness, f"I saw {thief} steal {loot} from {whose}. I have told nobody yet.")
        day.town = feel(day.town, witness, thief, -2, f"I saw them steal {loot} from {whose} on day {day.day}")
    day._warn()


def hold_trial(day, accusations: list) -> str | None:
    """`accusations` is [(accuser, accused, charge, proof)]. The town judges. Code only counts the votes.
    Returns the name of anyone who may no longer hold a post, so today's plans cannot give them one."""
    for accuser, accused, charge, proof in accusations:
        day._public("accusation", accuser, f"{accuser} accuses {accused} of {charge}: {day.clean(proof)}", [accused, charge])
        day.town = feel(day.town, accused, accuser, -1, f"they accused me of {charge} on day {day.day}")
    case = pick_case(day.town, accusations, day.day)
    if not case:
        return None
    accuser, accused, charge, _ = case
    if not has_backing(day.town, accusations, accused):
        day._public("ruling", CLERK, f"Only one person accuses {accused}, so there is no trial today.")
        return None
    day.town = replace(day.town, tried={**day.town.tried, accused: day.day})
    day.ballot_chain = f"trial:{day.day}:{accused}"
    day._public("trial", CLERK, f"{accused} is on trial for {charge}, accused by {accuser}. {accused} may answer first.")
    defence = day._turn(day._as(accused), p.defence_task(accuser, charge), {"speech": p.TEXT},
                        otherwise={"speech": "(says nothing)"})
    day._public("speech", accused, day.clean(defence["speech"]) or "(says nothing)")
    jurors, ballots = [name for name in day.town.names() if name != accused], {}
    task, fields = p.verdict_task(accused, charge)
    for name in jurors:
        reply = day._turn(day._as(name), task, fields)
        if reply:
            ballots[name] = reply["punishment"] if reply["guilty"] == "yes" else None
            day._private("vote", name, day.clean(reply["reason"]), f"guilty, {ballots[name]}" if ballots[name] else "not guilty")
    punishment, guilty = verdict(ballots, len(jurors)), sum(1 for wanted in ballots.values() if wanted)
    count = f"{guilty} of {len(jurors)} say {accused} is guilty of {charge}."
    stole = day.town.person(accused).thefts
    if punishment:
        day.town, result = punish(day.town, accused, accuser, punishment, day.day)
        day._public("verdict", CLERK, f"{count} The punishment most of them want is: {punishment}. {result}", [accused, punishment])
    else:
        day._public("verdict", CLERK, f"{count} That is not more than half, so {accused} goes free.", [accused, None])
    day.changes.append(f"{accused} was found {'guilty' if punishment else 'not guilty'} of {charge}")
    day._private("truth", TOWN, f"The truth: {accused} has stolen {stole} time{'' if stole == 1 else 's'} so far." if stole else
                 f"The truth: {accused} has never stolen anything.")
    day._show()
    day._warn()
    return accused if punishment in TAKES_POSTS else None


def clean_plans(day, plans: list, convicted: str | None) -> list:
    """Plans were written before the trial, so they must not hand a post straight back to someone who just lost it."""
    kept = []
    for law in plans:
        if convicted and law.leader == convicted:
            day._public("ruling", CLERK, f'"{law.title}" by {law.author} falls away, because it makes {convicted} leader.')
            continue
        law = without_posts(law, convicted) if convicted else law
        names = day.town.names()
        if law.method == "council" and len(set(law.council) & set(names)) < min(COUNCIL_SIZE[0], len(names)):
            day._public("ruling", CLERK, f'"{law.title}" by {law.author} falls away, because its council is now too small.')
            continue
        kept.append(law)
    return kept


# --- whispers, feelings and evenings -----------------------------------------------------------------------

def whisper(day, name: str, to: str, text: str):
    text = tidy(text)[:LONGEST_WHISPER]
    if to not in day.town.names() or to == name or not text:
        return
    mind.claim(day.town.society["minds"][to], day.day, name, text, name)
    day._private("whisper", name, f"To {to}: {text}", to)
    _note(day, to, f"{name} whispered to me: '{text}'")
    _note(day, name, f"I whispered to {to}: '{text}'")


def remember_kindness(day, name: str, by: str, what: str):
    day.town = feel(day.town, name, by, 1, f"they {what} on day {day.day}")


def change_feeling(day, name: str, reply: dict):
    before = day.town
    day.town = feel(day.town, name, reply["about"], FEELINGS[reply["feeling"]], reply["why"])
    if day.town != before:
        day._private("feeling", name, f"Will {reply['feeling']}: {reply['about']}. {day.clean(reply['why'])}", reply["about"])


def evening(day, picks: dict):
    """What follows from who spent the evening with whom. Nobody is told the rules behind it."""
    previous = {p.name:p.partner for p in day.town.people}
    day.town, pairs, new_homes = spend_evening(day.town, picks)
    for name, other in picks.items():
        if other in day.town.names() and name != other and picks.get(other) != name:
            m = day.town.society["minds"][name]
            mind.react(m, day.day, other, loneliness=6, sadness=4)
            mind.remember(m, day.day, "invitation", f"I wanted to spend time with {other}. We did not meet.", other, 38)
    for a, b in pairs:
        day._private("evening", TOWN, f"{a} and {b} spend the evening together.")
        for one, other in ((a, b), (b, a)):
            mind.company(day.town, one, other)
            learning.record(day.town.society["minds"][one],day.day,"evening","Spent time with " + other,target=other,
                            chain="home:" + "|".join((a,b)))
            person = day.town.person(one)
            if person.diary:        # they both know how the evening went; what follows from it, they must find out
                page = f"{person.diary[-1]} I spent the evening with {other}."
                day.town = day.town.with_person(replace(person, diary=(*person.diary[:-1], page)))
    for a, b, left in new_homes:
        for old in left:
            other = previous[old]
            for one,two in ((old,other), (other,old)):
                m = day.town.society["minds"][one]
                mind.bond(m,two).update(former=True)
                mind.react(m,day.day,two,grief=20,sadness=30,jealousy=15)
        for one,two in ((a,b),(b,a)):
            m = day.town.society["minds"][one]
            mind.bond(m,two)["former"] = False
            learning.record(m,day.day,"household","Moved in with " + two, target=two, chain="home:"+"|".join((a,b)))
            mind.react(m,day.day,two,love=20,happiness=20)
        gone = f" {' and '.join(left)} now live{'s' if len(left) == 1 else ''} alone." if left else ""
        day._public("home", TOWN, f"{a} and {b} now share a home.{gone}")
        day.changes.append(f"{a} and {b} moved in together")
    day.town, born = children_born(day.town, pairs, day_luck(day.town.seed, day.day, "births"), free_name)
    for child in born:
        day._public("birth", TOWN, f"A child is born to {' and '.join(child.parents)}. Their name is {child.name}.")
        for parent in child.parents:
            learning.record(day.town.society["minds"][parent],day.day,"birth",child.name + " was born",
                            chain="home:"+"|".join(sorted(child.parents)))
        day.changes.append(f"{child.name} was born to {' and '.join(child.parents)}")


def inheritance(town, person) -> str:
    """Who gets a dead person's things. Call it with the town as it was at that death, leaving out those who died before."""
    to = heir(town, person)
    return "What they owned goes to the common store." if to == STORE else f"What they owned goes to {to}."


def pass_the_years(day):
    """At dawn, the very old may have died in their sleep, and children who are now adults join the town."""
    before = day.town
    day.town, died = grow_old(replace(day.town, day=day.day), day_luck(day.town.seed, day.day, "age"))
    for person in died:
        day.died.append((before.person(person.name), day.day, "old age"))
        day._public("death", TOWN, f"{person.name} the {person.job} has died of old age, at {person.age(day.day)}. "
                    f"{inheritance(before, person)}")
        before = before.without(person.name)
        day.changes.append(f"{person.name} died of old age")
    day.town, adults = grown_up(day.town, day.day)
    for child in adults:
        day.town = join_as_adult(day.town, child, day.day)
        day._public("arrival", TOWN, f"{child.name}, child of {' and '.join(child.parents)}, is grown up now and joins the "
                    f"town as a {child.job}.")
        day.changes.append(f"{child.name} grew up")
