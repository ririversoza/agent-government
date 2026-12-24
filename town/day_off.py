"""The day off: no meeting, no orders and no work. People talk, trade, make promises and plan."""
from town import mind, prompts as p, supper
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
    for _ in range(ROUNDS):
        for name in names[shift:] + names[:shift]:
            _talk(day, name)


def _talk(day, name: str):
    others = [n for n in day.town.names() if n != name]
    task, fields = p.free_time_task(day.town.person(name), others)
    reply = day._turn(day._as(name), task, fields, day._own_words(name))
    if not reply:
        return
    listener = reply["talk_to"]
    day._public("speech", name, reply["speech"] if listener == EVERYONE else f"(to {listener}) {reply['speech']}")
    if listener in others:
        _answer(day, listener, name, day.clean(reply["speech"]))
    day.take_initiative(name, reply)
    if reply["trade_with"] != "nobody" and reply["give_amount"] > 0:
        day._offer(name, reply)


def _answer(day, name: str, speaker: str, said: str):
    reply = day._turn(day._as(name), f"{speaker} says to you: {said}\nAnswer them, in under 40 words. Say what you really think, or tell them something new.",
                      {"speech": p.TEXT}, day._own_words(name))
    if reply:
        day._public("speech", name, f"(to {speaker}) {reply['speech']}")
        mind.company(day.town, name, speaker, TALKED)
        mind.company(day.town, speaker, name, TALKED)


def choose_works(day):
    """Nobody has to work, but nobody should die of a holiday: whoever lacks supper, or could treat someone who badly needs it, may."""
    for name in day.town.names():
        badly_off = any(how != "weak" for how in supper.patients(day.town).values())
        may_work = supper.shortage(day.town, name) or day.town.person(name).items.get("herbs", 0) and badly_off
        day.works = {**day.works, name: day._choose_work(name) if may_work else REST}
        if may_work:
            day._warn()        # a job can use up the timber someone needs tonight
