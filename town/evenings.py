"""The quiet end of the day: talk around the shared fires after supper, and what two people do with an evening together.

Only words. Nothing said here moves goods or makes a promise.
"""
from town import fires, prompts as p

LONGEST_PASTIME = 90
TOWN = "Town"


def _names(names) -> str:
    *most, last = names
    return f"{', '.join(most)} and {last}" if most else last


def supper_talk(day, ate: set):
    """Everyone who shares a fire says one thing to the others there. A different person starts each night.
    A fire where nobody of `ate` sits never burned."""
    for around in fires.every_fire(day.town):
        if len(around) < 2 or not ate & set(around):
            continue
        shift = day.day % len(around)
        day._public("supper", TOWN, f"{_names(around)} sit around their fire after supper.", list(around))
        for name in around[shift:] + around[:shift]:
            mates = [n for n in around if n != name]
            task, fields = p.fireside_task(day.town, name, mates)
            reply = day._turn(day._as(name), task, fields, day._own_words(name))
            if reply:
                day._public("speech", name, f"(at the fire) {reply['speech']}")


def together(day, a: str, b: str) -> str:
    """One of them chooses what they do and says something, and the other answers. Returns what they did, or "" if nothing is known."""
    first, second = (a, b) if day.day % 2 else (b, a)
    task, fields = p.together_task(day.town, first, second)

    def check(reply):
        reply = day._own_words(first)(reply)
        if not day.clean(reply["we_do"]).strip(" ."):
            raise ValueError("say what you two do together")
        return reply

    began = day._turn(day._as(first), task, fields, check)
    if not began:
        day._private("evening", TOWN, f"{a} and {b} spend the evening together.", [a, b])
        return ""
    did, said = day.clean(began["we_do"])[:LONGEST_PASTIME].strip(" ."), day.clean(began["speech"])
    task, fields = p.together_answer(day.town, second, first, did, said)
    answer = day._turn(day._as(second), task, fields, day._own_words(second), otherwise={"speech": "(smiles and says nothing)"})
    day._private("evening", TOWN, f"{a} and {b} spend the evening together: {did}.\n{first}: {said}\n{second}: {day.clean(answer['speech'])}", [a, b])
    return did
