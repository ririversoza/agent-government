"""The turns that other towns bring: delegates who visit, threats, and raids.

Each function takes the running `Day` and uses its `_turn`, `_public` and `_private`, like `dealings`.
"""
from dataclasses import replace

from town import abroad, consequences, delegate_prompts as ask, learning, realm, supper
from town.government import holder
from town.taxes import names_of
from town.world import STORE, listing

TOWN = "Town"


def _host(day) -> tuple:
    """Who speaks for the town today, and what they are called. No title if they only stand in."""
    leader, keeper = holder(day.town, "leader"), holder(day.town, "storekeeper")
    name = abroad.host(day.town, leader, keeper)
    return name, realm.title(day.town, name) if name == leader else "storekeeper" if name == keeper else ""


def _as_guest(day, name: str):
    return lambda: ask.role(day.town, day.day, name, *_host(day))


# --- morning ------------------------------------------------------------------------------------------------

def morning(day):
    """Whoever comes from outside: guests, a messenger with a threat, or raiders seen on the road."""
    day.town, came = abroad.arrive(day.town, day.day)
    if came:
        _welcome(day)
    for name, war in abroad.wars(day.town).items():
        if not war["told"]:
            day.town = abroad.with_war(day.town, name, told=True, next=max(war["next"], day.day + abroad.GRACE_DAYS))
            told = abroad.told(abroad.towns(day.town)[name]["war"], name)
            day._public("threat", TOWN, f"A messenger rides in from {name}. {told}", {"town": name})
            day.changes.append(f"{name} threatened war")
    day.town = abroad.one_raid_at_a_time(day.town, day.day)
    enemy = abroad.raid_by(day.town, day.day)
    if enemy:
        day._public("threat", TOWN, f"Raiders from {enemy} have been seen on the road and will be here TONIGHT. {abroad.raiders(day.town)} people on guard can drive them off. "
                    f"With enough on guard, each guard loses {abroad.HARM_HELD} health. With fewer, each loses {abroad.HARM_BEATEN}, and food and timber are taken from the common store. "
                    f"Peace can still be bought today.", {"town": enemy})
        day.changes.append(f"raiders came from {enemy}")
    day._show()


def _welcome(day):
    stay = abroad.visit(day.town)
    names, origin = abroad.guests(day.town), stay["from"]
    until = "tonight" if stay["until"] <= day.day else f"the evening of day {stay['until']}"
    brought = f"They bring {listing(stay['gift'])} as a gift, which goes to the common store." if stay["gift"] else "They bring no gift."
    day._public("guests", TOWN, f"{names_of(names)} {'arrives' if len(names) == 1 else 'arrive'} from the town of {origin} as {'a guest' if len(names) == 1 else 'guests'}, and will stay until {until}. {brought}",
                {"town": origin, "names": names})
    day.changes.append(f"delegates came from {origin}")


def warn(day):
    """Name everyone whom standing guard could kill tonight. Whoever was never named is spared by the raid."""
    if not abroad.raid_by(day.town, day.day):
        return
    for name in at_risk(day.town):
        if (name, "raid") not in day.warned:
            day.warned.add((name, "raid"))
            person = day.town.person(name)
            day._public("warning", "Clerk", f"Warning: {name} could die TODAY if they stand guard against the raid. Health {person.health} of 10. A guard can lose {abroad.HARM_BEATEN} health. "
                        "What would help: other work, enough others on guard, or healing.", {"name": name, "health": person.health, "today": True, "raid": True})


def at_risk(town) -> list:
    """Whoever might have too little health left by nightfall to survive the worst of a raid."""
    return [p.name for p in town.people if p.health - _other_harm(town, p) <= abroad.HARM_BEATEN]


def _other_harm(town, person) -> int:
    """What else tonight may take, at worst."""
    from town.sickness import ILLNESSES
    from town.work import FROST_HARM, STORM_HARM
    weather = {"storm": 0 if person.shelter else STORM_HARM, "frost": FROST_HARM}.get(town.weather, 0)
    hunger = sum(supper.shortage(town, person.name).values())
    return weather + min(2, hunger) + (ILLNESSES[person.ill].harm if person.ill else 0)


# --- during the day -------------------------------------------------------------------------------------------

def receive(day):
    """After the meeting: a raid may be bought off, then the guests are looked after and ask their questions."""
    _answer_threats(day)
    if not abroad.visit(day.town):
        return
    _look_after(day)
    for guest in abroad.guests(day.town):
        _talk(day, guest)


def _answer_threats(day):
    for enemy, war in list(abroad.wars(day.town).items()):
        name, title = _host(day)
        if not war["told"]:
            continue
        if not abroad.payments(day.town, enemy):
            day._public("threat", TOWN, f"The common store does not hold {war['tribute']} of food, timber or coins, so the town cannot buy peace with {enemy} today.", {"town": enemy})
            continue
        task, fields = ask.threat_task(day.town, name, title, enemy)
        reply = day._turn(day._as(name), task, fields)
        if not reply:
            continue
        item = reply["answer"].rpartition(" ")[2]
        if reply["answer"] == ask.REFUSE or item not in abroad.payments(day.town, enemy):
            day._public("threat", name, f"{name} does not pay {enemy}: {day.clean(reply['speech'])}", {"town": enemy})
            continue
        paid = {item: war["tribute"]}
        day.town = abroad.make_peace(abroad.take(day.town, STORE, paid), enemy, day.day, f"was paid {listing(paid)}")
        day._public("peace", name, f"{name} pays {enemy} {listing(paid)} from the common store, and {enemy} makes peace. {day.clean(reply['speech'])}", {"town": enemy})
        day.changes.append(f"the town bought peace with {enemy}")
        day._warn()


def _look_after(day):
    """Supper, a fire, and on the last day a gift. If the host leaves something out, one neighbour may step in."""
    name, title = _host(day)
    stay = abroad.visit(day.town)
    last = stay["until"] <= day.day
    task, fields = ask.host_task(day.town, name, title, last)
    reply = day._turn(day._as(name), task, fields, otherwise={"supper_from": ask.NOTHING, "fire": "no", "speech": "(says nothing)"})
    fed = reply["supper_from"] in ask.meal_sources(day.town, name) and reply["supper_from"] != ask.NOTHING
    if fed:
        day.town = abroad.take(day.town, STORE if reply["supper_from"] == STORE else name, {"food": abroad.meal(day.town)})
    warm = reply["fire"] == "yes"
    gave = _send_home_with(day, name, reply) if last else ""
    did = [f"gives them supper from {'the common store' if reply['supper_from'] == STORE else 'their own food'}" if fed else "gives them no supper",
           "gives them a place at their fire" if warm else "gives them no place at a fire", *([gave] if gave else [])]
    day._public("guests", name, f"{name} receives the guests from {stay['from']}: {names_of(did)}. {day.clean(reply['speech'])}", {"town": stay["from"]})
    if not (fed and warm):
        also_fed, also_warm = _neighbour(day, name, not fed, not warm)
        fed, warm = fed or also_fed, warm or also_warm
    day.town = abroad.treated(day.town, days=1, fed=int(fed), warmed=int(warm))
    day._warn()         # what the guests eat may be what someone here was counting on


def _send_home_with(day, name: str, reply: dict) -> str:
    source = {STORE: STORE, ask.OWN: name}.get(reply.get("gift_from"))
    if not source:
        return "sends them home with nothing"
    item, owned = reply["gift_item"], day.town.store if source == STORE else day.town.person(name).items
    amount = min(reply["gift_amount"], owned.get(item, 0))
    if not amount:
        return "sends them home with nothing"
    day.town = abroad.treated(abroad.take(day.town, source, {item: amount}), returned=amount)
    return f"sends them home with {listing({item: amount})} from {'the common store' if source == STORE else 'their own things'}"


def _neighbour(day, host: str, food: bool, fire: bool) -> tuple:
    """Whoever has most food to spare is asked. Returns (did they feed the guests, did they warm them)."""
    others = [p for p in day.town.people if p.name != host]
    if not others:
        return False, False
    name = max(others, key=lambda p: p.items.get("food", 0) - supper.food_needed(day.town, p.name)).name
    can_feed = food and ask.OWN in ask.meal_sources(day.town, name)
    if not (can_feed or fire):
        return False, False
    task, fields = ask.neighbour_task(day.town, name, host, can_feed, fire)
    reply = day._turn(day._as(name), task, fields)
    fed, warm = bool(reply and reply.get("give_supper") == "yes"), bool(reply and reply.get("fire") == "yes")
    if fed:
        day.town = abroad.take(day.town, name, {"food": abroad.meal(day.town)})
    if fed or warm:
        did = names_of([*(["gives them supper from their own food"] if fed else []), *(["gives them a place at their fire"] if warm else [])])
        day._public("guests", name, f"{name} steps in for the guests: {did}. {day.clean(reply['speech'])}", {"town": abroad.visit(day.town)["from"]})
    return fed, warm


def _talk(day, guest: str):
    """One question from a guest, and the answer."""
    origin = abroad.visit(day.town)["from"]
    task, fields = ask.question_task(day.town.names())
    reply = day._turn(_as_guest(day, guest), task, fields, day._own_words(guest))
    if not reply or reply["ask"] not in day.town.names():
        return
    day._public("guest_talk", guest, f"(to {reply['ask']}) {reply['speech']}", {"town": origin})
    task, fields = ask.answer_task(guest, origin, reply["speech"])
    answer = day._turn(day._as(reply["ask"]), task, fields, day._own_words(reply["ask"]))
    if answer:
        day._public("speech", reply["ask"], f"(to {guest}) {answer['speech']}")


# --- night ------------------------------------------------------------------------------------------------------

def farewell(day):
    """On their last evening the guests judge the talks, and their town makes up its mind."""
    stay = abroad.visit(day.town)
    if not stay or stay["until"] > day.day:
        return
    opinions, origin = [], stay["from"]
    for guest in abroad.guests(day.town) if day.town.people else ():      # nobody may have lived through supper
        task, fields = ask.farewell_task(origin)
        reply = day._turn(_as_guest(day, guest), task, fields, day._own_words(guest))
        if reply:
            opinions.append(reply["opinion"])
            day._public("guest_talk", guest, reply["speech"], {"town": origin})
            day._private("thought", guest, f"{day.clean(reply['reason'])} (Judges the talks {reply['opinion']:+d}.)")
    at_war = (abroad.towns(day.town)[origin]["war"] or {}).get("told")
    day.town, before, after, why = abroad.leave(day.town, opinions, day.day)
    now = abroad.word_for(after)
    changed = f"It now sees this town as {now}." if now != abroad.word_for(before) else f"It still sees this town as {now}."
    day._public("guests", TOWN, f"The guests go home to {origin}. {changed} What counted: {', '.join(why)}.", {"town": origin, "before": before, "after": after})
    day.changes.append(f"{origin} now sees the town as {now}")
    if at_war and not abroad.towns(day.town)[origin]["war"]:
        day._public("peace", TOWN, f"{origin} takes back its threat. There is peace.", {"town": origin})
    day._show()


def guards_tonight(day, works: dict) -> list:
    """Whoever is alive after supper and chose to stand guard."""
    if not abroad.raid_by(day.town, day.day):
        return []
    return [name for name in day.town.names() if works.get(name) and works[name].kind == abroad.DEFEND]


def raid_tonight(day, works: dict, reports: list, given: dict) -> list:
    """After supper, when everyone's health for the night is known. Returns what happened, for the diaries."""
    enemy = abroad.raid_by(day.town, day.day)
    if not enemy:
        return []
    guards = guards_tonight(day, works)
    spared = [name for name in guards if (name, "raid") not in day.warned]
    before = day.town
    day.town, held, loot, hurt, _ = abroad.raid(day.town, enemy, guards, spared)
    who = f"{names_of(guards)} {'stands' if len(guards) == 1 else 'stand'} guard" if guards else "Nobody stands guard"
    end = "and drive them off. Nothing is taken" if held else f"{'but' if guards else 'and'} {'there is nothing in the common store to take' if not loot else f'they take {listing(loot)} from the common store'}"
    harm = f" {', '.join(f'{name} loses {n} health' for name, n in hurt.items())}." if hurt else ""
    fact = f"Raiders from {enemy} come in the night. {who}, {end}.{harm}"
    day._public("raid", TOWN, fact, {"town": enemy, "guards": guards, "held": held, "loot": loot, "hurt": hurt})
    day.changes.append(f"the town {'drove off' if held else 'was raided by'} raiders from {enemy}")
    learned = []        # what standing guard was like is only known now
    for report in reports:
        if report.name in hurt:
            lost = hurt[report.name]
            learned.append(replace(report, raid_harm=0 if held else lost, health=report.health - lost, change=report.change - lost, died=report.health <= lost))
    learning.outcomes(day.town, works, learned)
    consequences.effects(day.town, learned, given)
    facts = [fact, *day._announce_deaths(before)]
    if not abroad.towns(day.town)[enemy]["war"]:
        day._public("peace", TOWN, f"The raiders of {enemy} have had enough and go home for good. There is peace, but {enemy} stays cold.", {"town": enemy})
    return facts
