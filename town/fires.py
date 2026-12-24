"""Cooking fires. Up to four people may share one, so that its timber is found together and nobody has to cut a whole fire's worth alone."""
from dataclasses import replace

from town.world import COOKING_TIMBER, Town, add_items, listing

LARGEST_FIRE = 4        # adults; their children eat with them
NOBODY = "nobody"


def _shared(town: Town) -> list:
    """The shared fires as they are now, without anyone who has died or left."""
    here = set(town.names())
    fires = [{**fire, "members": [n for n in fire["members"] if n in here]} for fire in (town.society or {}).get("fires", [])]
    return [fire for fire in fires if len(fire["members"]) > 1]


def _save(town: Town, fires: list) -> Town:
    return replace(town, society={**town.society, "fires": [fire for fire in fires if len(fire["members"]) > 1]})


def _fire_of(town: Town, name: str):
    return next((fire for fire in _shared(town) if name in fire["members"]), None)


def around(town: Town, name: str) -> tuple:
    """Everyone who cooks on this person's fire, themselves too. The one whose fire it is comes first."""
    fire = _fire_of(town, name)
    return tuple(fire["members"]) if fire else (name,)


def every_fire(town: Town) -> list:
    return list(dict.fromkeys(around(town, name) for name in town.names()))


def fuel(town: Town, name: str) -> int:
    """The timber that everyone around this person's fire owns together."""
    return sum(town.person(n).items.get("timber", 0) for n in around(town, name))


def burn(town: Town, cooks: tuple, ate: dict) -> Town:
    """One night's fire. Each piece comes from whoever ate and has put in least so far, as long as they have any."""
    fire = _fire_of(town, cooks[0])
    given = dict(fire["given"]) if fire else {}
    for _ in range(COOKING_TIMBER):
        with_timber = [n for n in cooks if town.person(n).items.get("timber", 0)]
        payer = min(with_timber, key=lambda n: (not ate[n], given.get(n, 0)))
        person = town.person(payer)
        town = town.with_person(replace(person, items=add_items(person.items, {"timber": -1})))
        given[payer] = given.get(payer, 0) + 1
    if fire:
        town = _save(town, [{**f, "given": given} if f["members"] == fire["members"] else f for f in _shared(town)])
    return town


def join(town: Town, guest: str, host: str) -> Town:
    """Someone who cooks alone moves to another fire."""
    fire = _fire_of(town, host)
    others = [f for f in _shared(town) if f != fire]
    old = fire or {"members": [host], "given": {}, "since": town.day}
    return _save(town, [*others, {**old, "members": [*old["members"], guest], "given": {}}])        # everyone starts level, or the newcomer would pay for months


def leave(town: Town, name: str) -> Town:
    return _save(town, [{**fire, "members": [n for n in fire["members"] if n != name], "given": {n: v for n, v in fire["given"].items() if n != name}}
                        for fire in _shared(town)])


def described(town: Town) -> str:
    """Who cooks with whom, as anyone can see."""
    shared = [" and ".join(filter(None, [", ".join(fire["members"][:-1]), fire["members"][-1]])) for fire in _shared(town)]
    now = f"Sharing a fire: {'; '.join(shared)}. Everyone else cooks alone." if shared else "Everyone cooks alone now."
    return f"A cooking fire burns {COOKING_TIMBER} timber a night, whether one person or up to {LARGEST_FIRE} cook on it. {now}"


def told_to(town: Town, name: str) -> str:
    """What one person knows about their own fire."""
    fire = _fire_of(town, name)
    if not fire:
        return f"You cook alone, so your fire burns {COOKING_TIMBER} timber of yours each night. "
    mates = [n for n in fire["members"] if n != name]
    given = ", ".join(f"{'you' if n == name else n} {fire['given'].get(n, 0)}" for n in fire["members"])
    return (f"You share {'your' if fire['members'][0] == name else fire['members'][0] + chr(39) + 's'} cooking fire with {' and '.join(mates)}. It burns {COOKING_TIMBER} timber a night in all, "
            f"taken first from whoever has put in least. Timber put in since the last person joined: {given}. ")


def gather(day):
    """Before work, whoever cooks alone may ask one person to share a fire. That person may say no."""
    from town import prompts as p, supper        # they need this file too
    names = day.town.names()
    turn = day.day % len(names)
    for name in sorted(names[turn:] + names[:turn], key=lambda n: not supper.shortage(day.town, n)):       # those short of supper first
        room = [n for n in day.town.names() if n != name and len(around(day.town, n)) < LARGEST_FIRE]
        if len(around(day.town, name)) > 1 or not room:
            continue
        task, fields = p.fire_task(day.town, name, room)
        reply = day._turn(day._as(name), task, fields)
        if reply and reply["cook_with"] != NOBODY:
            _ask(day, name, reply["cook_with"], day.clean(reply["speech"]))


def _ask(day, guest: str, asked: str, said: str):
    from town import dealings, prompts as p
    host = around(day.town, asked)[0]
    day._public("speech", guest, f"(to {host}) {said}")
    reply = day._turn(day._as(host), p.fire_answer(day.town, host, guest, said), {"speech": p.TEXT, "accept": p.YES_NO},
                      otherwise={"speech": "(no answer)", "accept": "no"})
    answer = day.clean(reply["speech"])
    if reply["accept"] != "yes":
        day._public("fire", host, f"{guest} asked to share {host}'s cooking fire. {host} refused: {answer}")
        return
    day.town = join(day.town, guest, host)
    mates = [n for n in around(day.town, guest) if n != guest]
    day._public("fire", host, f"{guest} now cooks on one fire with {' and '.join(mates)}. {host} accepted: {answer}")
    dealings.remember_kindness(day, guest, host, "let me share their cooking fire")


def choices(town: Town, name: str) -> list:
    """What someone may change about their fire at the end of the day. Only the one whose fire it is can send others away."""
    members = around(town, name)
    if len(members) < 2:
        return []
    return ["stay", "cook alone", *(f"send {n} away" for n in members[1:] if members[0] == name)]


def change(day, name: str, choice: str):
    if choice not in choices(day.town, name) or choice == "stay":
        return
    leaving = name if choice == "cook alone" else choice.removeprefix("send ").removesuffix(" away")
    others = [n for n in around(day.town, name) if n != leaving]
    day.town = leave(day.town, leaving)
    day._public("fire", name, f"{name} will cook alone from tomorrow, no longer with {' and '.join(others)}." if leaving == name else
                f"{name} sends {leaving} away from the cooking fire they shared.")


def needs_timber(town: Town) -> list:
    """Every shared fire that is short of timber tonight, in words."""
    short = [(fire["members"], COOKING_TIMBER - fuel(town, fire["members"][0])) for fire in _shared(town)]
    return [f"the fire of {' and '.join(members)} needs {listing({'timber': n})}" for members, n in short if n > 0]
