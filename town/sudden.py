"""Sudden events, set off with a button on the page. The townspeople only see them happen, never that somebody chose them.

An event strikes at dawn, or right after the meeting while people can still choose their work (never in the middle of a day off, when few of them work), so whoever it puts in danger is warned first."""
from dataclasses import dataclass, replace

from town import abroad, sickness
from town.dealings import note
from town.dice import supper_coins
from town.people import SMALLEST_TOWN, call_newcomers
from town.weather import WEATHER, plan_weather
from town.world import add_items, in_coins, listing

TOWN, KIND = "Town", "sudden"
NEWCOMERS = 3


@dataclass(frozen=True)
class Event:
    label: str
    about: str              # what the button does, for whoever presses it
    group: str
    bad: bool = False
    weather: tuple = ()     # (kind, days)
    at_dawn: bool = False   # it can only begin with a new day
    loses: tuple = ()       # half of these leave the common store
    brings: tuple = ()      # ((item, how many for each person), ...) for the common store
    text: str = ""          # what the town sees; {items} is what was lost or found


EVENTS = {
    "storm": Event("Storm", "A violent storm for 1 day. It hurts anyone without a shelter.", "Weather", True, ("storm", 1), text="The sky turns black and a violent storm breaks over the town."),
    "flood": Event("Flood", "The fields are under water for 3 days and no crops grow.", "Weather", True, ("flood", 3), text="The river bursts its banks and floods the fields."),
    "frost": Event("Hard frost", "Two days of frost. It hurts anyone who cannot make a fire.", "Weather", True, ("frost", 2), text="A bitter cold comes down on the town without warning."),
    "plague": Event("Plague", "Up to two people wake up with the plague, and it can spread. Whoever had it lately is safe.", "Trouble", True, at_dawn=True),
    "fire": Event("Store fire", "Half of the food and timber in the common store burns.", "Trouble", True, loses=("food", "timber"), text="A fire breaks out in the common store. {items} burn before it is put out."),
    "thieves": Event("Thieves", "Strangers steal half of the coins each person carries, but leave what they need for supper. Coins in the bank and the common store are safe.", "Trouble", True,
                     text="Thieves from outside the town went from home to home and got away with {items} from people's own pockets."),
    "supplies": Event("Supply cart", "A cart brings the common store 2 food and 1 timber for each person.", "Good news", brings=(("food", 2), ("timber", 1)), text="A lost supply cart rolls into town and nobody claims it. Its {items} go to the common store."),
    "treasure": Event("Buried coins", "Someone digs up 2 coins for each person. They go to the common store.", "Good news", brings=(("coins", 2),), text="An old chest is dug up near the well. Its {items} go to the common store."),
    "newcomers": Event("Newcomers", f"{NEWCOMERS} new people come to live in the town, if there is room.", "Visitors", at_dawn=True),
    "delegates": Event("Delegates", "Two delegates from another town visit for 2 days.", "Visitors", at_dawn=True),
}


def buttons() -> list:
    """What the page shows."""
    return [{"name": name, "label": e.label, "about": e.about, "group": e.group, "when": "at the next dawn" if e.at_dawn else "at the next dawn, or right after the meeting if today's is not over yet"}
            for name, e in EVENTS.items()]


def strike(day, dawn: bool) -> list:
    """Let every waiting event happen, one after another. Returns [(what the town sees, what the page is told)]. At dawn the caller tells them after the weather."""
    seen = []
    for name in day.record.take_sudden(day.day, _ready(day, dawn)):
        event = EVENTS[name]
        day.new_weather = day.new_weather or bool(event.weather)
        text = _happen(day, name, event, dawn)
        if text:
            seen.append((text, {"event": name, "bad": event.bad}))
    return seen


def _ready(day, dawn: bool) -> list:
    """The waiting rows that can happen now. The rest keeps waiting: a second kind of weather for another day, and new delegates until the present ones have left."""
    ready, weather = [], day.new_weather
    for row in day.record.waiting_sudden():
        event = EVENTS[row["event"]]
        if event.at_dawn and not dawn or row["event"] == "delegates" and abroad.visit(day.town) or event.weather and weather:
            continue
        weather = weather or bool(event.weather)
        ready.append(row)
    return ready


def tell(day, seen: list):
    for text, data in seen:
        day._public(KIND, TOWN, text, data)
        day.changes.append(text[0].lower() + text[1:].rstrip("."))


def after_meeting(day):
    """The same day, for what does not need a dawn."""
    seen, before = strike(day, False), day.town.weather
    if not seen:
        return
    tell(day, seen)
    planned = dict(day.town.planned).get(day.day)
    if any(EVENTS[data["event"]].weather for _, data in seen) and planned and planned != before:
        day.town = replace(day.town, weather=planned)
        day._public("weather", TOWN, f"The weather is now {WEATHER[planned]}.", {"weather": planned})
    day._show()
    day._warn()


def _happen(day, name: str, event: Event, dawn: bool) -> str:
    """Change the town. Returns what everyone sees at once; the rest shows itself later in the morning."""
    town, items = day.town, {}
    if event.weather:
        day.town = plan_weather(town, event.weather[0], day.day, event.weather[1])
    elif name == "plague":
        day.town = sickness.call_plague(town, day.day)
        day.plague_called = True
    elif name == "newcomers":
        day.town, room = call_newcomers(town, NEWCOMERS, [], "", day.day)
        if not room:
            day._private("trouble", TOWN, "The newcomers did not come, because the town is full.")
    elif name == "delegates":
        day.town, plan = abroad.plan_visit(town, day.day, "", 2, 2, "", "")
        if not plan:
            day._private("trouble", TOWN, "The delegates did not come, because too many are already on their way.")
    elif name == "thieves":
        return _pick_pockets(day, event)
    else:
        lost = {item: -((town.store.get(item, 0) + 1) // 2) for item in event.loses}
        found = {item: n * (len(town.people) or SMALLEST_TOWN) for item, n in event.brings}
        items = {item: abs(n) for item, n in {**lost, **found}.items() if n}
        if not items:
            day._private("trouble", TOWN, f"{event.label}: there was nothing in the common store to lose.")
            return ""
        day.town = replace(town, store=add_items(town.store, {**lost, **found}))
    return event.text.format(items=listing(items).replace(", ", " and "))


def _pick_pockets(day, event: Event) -> str:
    """Half of what each person carries is gone, but never the coins for tonight's supper. The town hears only the total; each person knows their own loss."""
    before = day.town
    taken = {q.name: max(0, min(q.items.get("coins", 0) // 2, q.items.get("coins", 0) - supper_coins(before, q.name))) for q in before.people}
    taken = {name: n for name, n in taken.items() if n}
    if not taken:
        day._private("trouble", TOWN, f"{event.label}: nobody carried enough coins to steal.")
        return ""
    for name, n in taken.items():
        person = day.town.person(name)
        day.town = day.town.with_person(replace(person, items=add_items(person.items, {"coins": -n})))
        note(day, name, f"Thieves from outside the town took {in_coins(n)} from my pocket.")
    day._private("truth", TOWN, "The thieves took " + ", ".join(f"{in_coins(n)} from {name}" for name, n in taken.items()) + ".")
    bank = " The coins in the bank were not touched." if "bank" in before.society["projects"] else ""
    total = in_coins(sum(taken.values())) if len(taken) > 2 else "some coins"        # with fewer, the total would give away what one person lost
    return event.text.format(items=total) + bank
