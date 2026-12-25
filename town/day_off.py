"""The day off: no meeting, no orders and no work. People talk, trade, make promises and plan."""
from town import dice, mind, prompts as p, shop, supper, taxes
from town.work import REST

TALKED = "Talked on our day off with"
ROUNDS = 2              # how often each person starts a conversation
CLERK, TOWN, EVERYONE = "Clerk", "Town", "everyone"


def spend(day):
    """Everyone's free time, in place of the meeting."""
    day._public("day_off", CLERK, "Today is a day off. There is no meeting, nobody gives orders and nobody has to work.")
    if supper.needs(day.town):
        day._public("needs", TOWN, supper.needs(day.town))
    day.changes.append("a day off")
    names = day.town.names()
    shift = day.day // len(names) % len(names)      # not always the same person first
    order = names[shift:] + names[:shift]
    taxes.hear_appeals(day, {name: _talk(day, name, may_appeal=True) for name in order})
    for _ in range(ROUNDS - 1):
        for name in order:
            _talk(day, name)


def _talk(day, name: str, may_appeal: bool = False) -> str:
    """One person starts a conversation. Returns what they also ask the town for, or no."""
    others = [n for n in day.town.names() if n != name]
    task, fields = p.free_time_task(day.town, day.town.person(name), others, day.works, dice.players(day, name))
    if may_appeal and taxes.appeal_answers(day.town):
        task, fields = task + p.appeal_choice(day.town), {**fields, "appeal": p.choice(taxes.appeal_answers(day.town))}
    said = {}

    def check(reply):       # a speech that cannot be used must not cost someone their appeal
        said.update(reply)
        if reply.get("dice_with", dice.NOBODY) != dice.NOBODY:
            dice.check(day, name, reply["dice_with"], reply["stake"])
        return day._own_words(name)(reply)

    reply = day._turn(day._as(name), task, fields, check)
    if not reply:
        return said.get("appeal", "no")
    listener = reply["talk_to"]
    if listener == EVERYONE:
        day._public("speech", name, reply["speech"])
    else:
        converse(day, name, listener, reply["speech"], TALKED)
    day.take_initiative(name, reply)
    shop.visit(day, name, reply)
    if reply["trade_with"] != "nobody" and reply["give_amount"] > 0:
        day._offer(name, reply)
    rival = reply.get("dice_with", dice.NOBODY)
    if rival != dice.NOBODY and _still_can(day, name, rival, reply["stake"]):
        dice.play(day, name, rival, reply["stake"], f"Dice, for {p.listing({'coins': reply['stake']})} each?")
    return reply.get("appeal", "no")


def _still_can(day, name: str, rival: str, stake: int) -> bool:
    """They may have spent the coins since they chose, on a trade in the same turn."""
    try:
        dice.check(day, name, rival, stake)
    except ValueError:
        return False
    return True


def converse(day, speaker: str, name: str, said: str, remembered_as: str):
    """One remark to one person, and their answer. Both remember the talk."""
    day._public("speech", speaker, f"(to {name}) {said}")
    reply = day._turn(day._as(name), f"{speaker} says to you: {said}\nAnswer them, in under 40 words. Say what you really think, or tell them something new.",
                      {"speech": p.TEXT}, day._own_words(name))
    if reply:
        day._public("speech", name, f"(to {speaker}) {reply['speech']}")
        mind.company(day.town, name, speaker, remembered_as)
        mind.company(day.town, speaker, name, remembered_as)


def choose_works(day):
    """Nobody has to work, but nobody should die of a holiday: whoever lacks supper, or could treat someone who badly needs it, may."""
    for name in day.town.names():
        badly_off = any(how != "weak" for how in supper.patients(day.town).values())
        may_work = supper.shortage(day.town, name) or day.town.person(name).items.get("herbs", 0) and badly_off
        day.works = {**day.works, name: day._choose_work(name) if may_work else REST}
        if may_work:
            day._warn()        # a job can use up the timber someone needs tonight
