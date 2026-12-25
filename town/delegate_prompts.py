"""What delegates from other towns are told, and what people are asked about them.

SECRET: nothing here may hint that announcements bring delegates, or explain how homes and children come about.
"""
from town import abroad, supper
from town.prompts import TEXT, choice, homes, whole
from town.world import FOOD_NEEDED_PER_DAY, ITEMS, STORE, listing

NOTHING, OWN = "nothing", "my own things"
REFUSE, PAY = "refuse", "pay "


def _who_rules(town, host: str, title: str) -> str:
    return f"{host} speaks for this town as its {title}." if title else f"This town has no leader now, so {host} speaks for it."


def _so_far(stay: dict) -> str:
    if not stay["days"]:
        return "You have only just arrived."
    return "So far you were " + "; ".join(what for _, what in abroad.reception(stay)) + "."


def role(town, day: int, name: str, host: str, title: str) -> str:
    """Only public facts, and what this delegate was sent to do."""
    stay = abroad.visit(town)
    me = next(guest for guest in stay["guests"] if guest["name"] == name)
    others = [guest for guest in abroad.guests(town) if guest != name]
    people = ", ".join(f"{p.name} the {p.job} (age {p.age(day)})" for p in town.people)
    war = abroad.towns(town)[stay["from"]]["war"]
    return (f"You are {name}, a delegate from the town of {stay['from']}. You are {me['manner']}. You are a guest in another, tiny town until "
            f"{'tonight' if stay['until'] <= day else 'the evening of day ' + str(stay['until'])}{', together with ' + ' and '.join(others) if others else ''}. "
            f"It is day {day}. You were sent {stay['purpose'] if stay['purpose'].startswith('to ') else 'for this: ' + stay['purpose']}.\n"
            f"{_who_rules(town, host, title)} The people here: {people}. {homes(town, day)}\n"
            f"Until now your town has seen this one as {abroad.word_for(abroad.standing(town, stay['from']))}. "
            f"{'Your town has threatened this one with war, and may still make peace. ' if war and war['told'] else ''}{_so_far(stay)}\n"
            "Speak as yourself, in plain words, in one or two short sentences. You do not live here, and you cannot vote, work or give orders. "
            "Never make up facts about this town. If something is unclear, ask.")


def question_task(names: list) -> tuple:
    return ("You may ask one person here one question that helps you do what you were sent for. Do not ask what was already answered. "
            "ask: who. speech: what you say to them, ending in your question.", {"ask": choice(names), "speech": TEXT})


def answer_task(guest: str, origin: str, said: str) -> tuple:
    return (f"{guest}, a delegate from {origin}, says to you: {said}\nAnswer them, in under 40 words. {origin} will judge this town partly by its talks. "
            "Say what you really think, politely or not.", {"speech": TEXT})


def farewell_task(origin: str) -> tuple:
    return (f"Your visit is over. Judge only the talks: how honestly and respectfully people here answered you. The meals, the fire, any gift and any theft are "
            f"counted separately. opinion: -{abroad.MOST_OPINION} = insulting, -1 = poor, 0 = neither good nor bad, 1 = good, {abroad.MOST_OPINION} = excellent. "
            f"reason: your honest private reason, in one sentence, for {origin} only. speech: your public words of goodbye, in one sentence.",
            {"reason": TEXT, "opinion": whole(-abroad.MOST_OPINION, abroad.MOST_OPINION), "speech": TEXT})


def _supplies(town, name: str) -> str:
    return (f"The common store holds {listing(town.store)}, and this town eats {FOOD_NEEDED_PER_DAY * len(town.people) + len(town.children)} food a day. "
            f"You yourself own {listing(town.person(name).items)}, and need {supper.food_needed(town, name)} food for your own supper.")


def meal_sources(town, name: str) -> list:
    """Where supper for the guests could come from without leaving this person short."""
    need = abroad.meal(town)
    spare = town.person(name).items.get("food", 0) - supper.food_needed(town, name) >= need
    return [*([STORE] if town.store.get("food", 0) >= need else []), *([OWN] if spare else []), NOTHING]


def host_task(town, name: str, title: str, last_day: bool) -> tuple:
    """How the town's host treats the guests today, and on the last day whether they go home with something."""
    stay, need = abroad.visit(town), abroad.meal(town)
    sources = meal_sources(town, name)
    task = (f"{f'You are the {title}' if title else 'The town has no leader, and you have been here longest'}, so you decide how the guests from {stay['from']} are treated today. "
            f"Number of guests: {len(stay['guests'])}, and their supper takes {need} food. {_supplies(town, name)} "
            f"{stay['from']} will remember how its people were treated, for good or ill. "
            f"supper_from: {'; '.join({STORE: f'{STORE} = {need} food from the store', OWN: f'{OWN} = {need} of your own food', NOTHING: f'{NOTHING} = they get no supper from you'}[s] for s in sources)}. "
            "fire: yes gives them a place at your fire tonight, which costs no extra timber. ")
    fields = {"supper_from": choice(sources), "fire": choice(("yes", "no"))}
    if last_day:
        givers = [STORE, OWN, NOTHING]
        task += (f"They leave tonight. gift_from: {STORE}, {OWN} or {NOTHING}. gift_item and gift_amount: what they take home, up to {abroad.LARGEST_GIFT}, never more than is there. ")
        fields |= {"gift_from": choice(givers), "gift_item": choice(ITEMS), "gift_amount": whole(0, abroad.LARGEST_GIFT)}
    return task + "speech: what you say to the guests, in one sentence.", {**fields, "speech": TEXT}


def neighbour_task(town, name: str, host: str, food: bool, fire: bool) -> tuple:
    stay, need = abroad.visit(town), abroad.meal(town)
    lacks = " and ".join(filter(None, ["any supper" if food else "", "a place at a fire" if fire else ""]))
    task = (f"{host} has not given the guests from {stay['from']} {lacks}. You could. You own {listing(town.person(name).items)}. {stay['from']} will remember how its people were "
            f"treated here. {f'give_supper: yes gives them {need} of your own food. ' if food else ''}{'fire: yes gives them a place at your fire, which costs no extra timber. ' if fire else ''}"
            "speech: what you say, in one sentence.")
    return task, {**({"give_supper": choice(("yes", "no"))} if food else {}), **({"fire": choice(("yes", "no"))} if fire else {}), "speech": TEXT}


def threat_task(town, name: str, title: str, enemy: str) -> tuple:
    """Pay, or risk a raid. Only what the store really holds is offered."""
    war = abroad.towns(town)[enemy]["war"]
    ways = abroad.payments(town, enemy)
    task = (f"{abroad.told(war, enemy)} {f'You are the {title}' if title else 'The town has no leader, and you have been here longest'}, so the answer is yours to give today. {_supplies(town, name)} "
            f"If they come, {abroad.raiders(town)} people on guard drive them off. With fewer, the guards are badly hurt and the raiders take food and timber. "
            f"answer: {REFUSE} for now, or {', or '.join(PAY + f'{war['tribute']} {item}' for item in ways)} from the common store, which ends it at once. speech: say why to the town, in one sentence.")
    return task, {"answer": choice([REFUSE, *(f"{PAY}{war['tribute']} {item}" for item in ways)]), "speech": TEXT}
