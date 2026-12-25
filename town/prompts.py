"""Everything the agents are told.

SECRET: only `clerk_secret_role` may mention that the clerk controls weather, plagues, arrivals and delegates.
Nothing a townsperson sees, and nothing the clerk says in public, may be built from it.
"""
from town import abroad, civic, fires, learning, mind, projects, realm, shop, supper, taxes
from town.pledges import JOBS
from town.agents_file import EDITS, LONGEST_LINE, MOST_LINES, numbered
from town.character import nature_of
from town.family import partner_of
from town.government import CHANGE, KEEP, NONE, duties, holder, in_power, next_election
from town.justice import MOST_STOLEN, PUNISHMENTS, enough_accusers, may_be_tried, possible_charges
from town.market import BUYS, COIN_RULES, MERCHANT_EVERY, MOST_PER_DEAL, PRICES, SELLS, merchant_is_here, next_visit
from town.people import JOB_ITEMS, LARGEST_TOWN
from town.ties import FEELINGS, feelings
from town.sickness import CARE, ILLNESSES, looks
from town.weather import MAX_LENGTH, MAX_WAIT, WEATHER, season_of
from town.work import SHELTER_COST, SHELTER_COST_BUILDER, shelter_cost
from town.world import (COOKING_TIMBER, DAY_OFF_EVERY, MARKET_EVERY, ELECTION_EVERY, FOOD_NEEDED_PER_DAY, FULL_HEALTH, ITEMS, MAX_SHARE, MAX_TAX, POSTS,
                        STORE, STORE_PRICE, STORE_RULES, in_coins, is_day_off, is_market_night, listing)

MOST_ORDERS = MOST_SERVED_FIRST = 3
ORDERS = ("farm", "forage", "cut timber", "gather herbs")     # jobs anyone can always do
LONGEST_RECORD = 900
ARRIVING = {job: f"{job}s_arriving" for job in JOB_ITEMS}
TEXT = {"type": "string"}
YES_NO = {"type": "string", "enum": ["yes", "no"]}
CLERK_ROLE = ("You are the clerk of a tiny town. You run its meetings. You are neutral: you never vote, never take a "
              "side, never suggest a solution and never add facts. Speak plainly in one or two short sentences.")


def choice(options) -> dict:
    return {"type": "string", "enum": list(options)}


def whole(low: int, high: int) -> dict:
    return {"type": "integer", "minimum": low, "maximum": high}


def _own_illness(person) -> str:
    if not person.ill:
        return ""
    illness = ILLNESSES[person.ill]
    return (f"You are ill with {illness.called}. It takes {illness.harm} health a night for {person.ill_nights} more "
            f"night{'' if person.ill_nights == 1 else 's'}, and you get half as much work done. For 1 herb a doctor cures it, and anyone else shortens it by {CARE} "
            "nights. ")


def homes(town, day: int) -> str:
    """What anyone can see of homes and children. Nothing here explains how they come about."""
    pairs = [f"{a.name} and {a.partner} share a home" for a in town.people if partner_of(town, a.name) and a.name < a.partner]
    young = [f"{c.name} (age {c.age(day)}, child of {' and '.join(c.parents)})" for c in town.children]
    return " ".join(filter(None, [f"{'; '.join(pairs)}." if pairs else "", f"Children: {', '.join(young)}." if young else ""]))


def _merchant(day: int) -> str:
    return (f"The travelling merchant is here today. {PRICES}" if merchant_is_here(day) else
            f"A travelling merchant comes every {MERCHANT_EVERY} days, next on day {next_visit(day)}. {PRICES}")


def situation(town, day: int, stage: str = supper.BEFORE) -> str:
    """Public facts that anyone in the square could see."""
    kingdom = realm.how_laws_pass(town)
    law = town.law.describe(town.names(), kingdom) if town.law.day else f"There is no law yet. Nobody has to share. {kingdom}" if kingdom else (
        "There is no law yet. Nobody has to share, and to make a law, more than half must say yes.")
    leader = holder(town, "leader")
    if kingdom:
        law += " " + realm.described(town)
    elif realm.is_due(town, day):
        law += " Today the town becomes a kingdom. It is choosing a king and a queen for life now, and after that there is no elected leader."
    else:
        law += (f" {leader} is the elected leader, who directs the work but cannot make laws alone." if leader else
                " The town has no leader now, and elects one in the next morning vote.")
        law += f" {'The leader and every other post are' if town.law.posts else 'The leader is'} up for election every {ELECTION_EVERY} days, next on day {next_election(day)}."
    record = (f'\nThe town record, in the words of {town.chronicle_by} on day {town.chronicle_day}, who may be wrong: "{town.chronicle}"'
              if town.chronicle else "")
    dead = ", ".join(f"{name} (day {when}, {cause})" for name, _, when, cause in town.dead[-3:])
    return (f"It is day {day}, {season_of(day)}. Weather today: {WEATHER[town.weather]}. "
            f"The common store holds {listing(town.store)}. "
            f"People: {', '.join(f'{p.name} the {p.job} (age {p.age(day)}, {looks(p)}, {'has a' if p.shelter else 'no'} shelter)' for p in town.people)}. "
            f"{homes(town, day)} {_merchant(day)} {_days_off(day)} {_market_nights(day, stage)} {fires.described(town)} {projects.described(town)} {taxes.described(town)} {abroad.described(town)} "
            f"The law: {law}" + (f" Recently died: {dead}." if dead else " Nobody has died in this town.") +
            (f" Banished: {', '.join(name for name, _ in town.gone[-3:])}." if town.gone else "") + record)


def _food_left(person, town, night: str) -> str:
    days = person.items.get("food", 0) // supper.food_needed(town, person.name)
    return (f"Your own food lasts {days} more day{'' if days == 1 else 's'}" if days else
            f"You do not have enough food of your own for {night}")


def person_role(person, town, day: int, stage: str = supper.BEFORE, works=None) -> str:
    """`stage` says whether work and supper are still to come today."""
    night = "tomorrow" if stage == supper.OVER else "tonight"
    memory = " ".join(filter(None, [person.story, *person.diary])) or "You have only just met."
    private = " ".join(filter(None, [feelings(person, town.names()),
                                     "Only you know this: " + " ".join(person.notes) if person.notes else ""]))
    nature = nature_of(town, person.name)
    home = f"You share a home with {person.partner}. " if partner_of(town, person.name) else ""
    return (f"You are {person.name}, the {person.job} in a tiny town that governs itself. You are {person.age(day)} years old.\n"
            f"{f'Your nature, which you cannot change: {nature}{chr(10)}' if nature else ''}"
            f"Your own AGENTS.md, the instructions you wrote for yourself and follow:\n{numbered(person.instructions)}\n\n"
            f"{situation(town, day, stage)}\n"
            f"Only you know what you own: {listing(person.items)}. Your health is {person.health} of {FULL_HEALTH} and "
            f"you have {'a' if person.shelter else 'no'} shelter. Everyone eats {FOOD_NEEDED_PER_DAY} food a day, cooked over a fire. {fires.told_to(town, person.name)}Without timber you cannot eat. "
            f"{'The cooking fire also keeps you warm in the frost. ' if town.weather == 'frost' else ''}"
            f"{_own_illness(person)}{_food_left(person, town, night)}. {supper.told_to(town, person, stage, works)}" + "Food comes only from farming, foraging, trades, the merchant or the common store. "
            "Missing food costs health, and at 0 health you die for good. Each person does one job a day. A shelter "
            f"protects only the one person it was built for, and costs a builder {SHELTER_COST_BUILDER} timber or anyone "
            f"else {SHELTER_COST}. {COIN_RULES}\n"
            f"{' '.join(duties(town, person.name))}\n"
            f"What you remember: {memory}\n{home}{private}\n"
            "Speak as yourself, in plain words, in two or three short sentences. Let your nature and your feelings show in "
            "what you say, choose and vote for, even when it is unwise or unfair. You are not an adviser or a peacemaker, unless "
            "that is your nature. Look after your own interests, and disagree when you disagree. Do not agree only to be polite. Do not repeat what was already said. The notice board in the square shows "
            "public announcements. Nobody knows who writes them, and you cannot talk to it. You may believe a "
            "notice, doubt it or ignore it.")


def clerk_public_role(town, day: int) -> str:
    return f"{CLERK_ROLE}\n{situation(town, day)}"


def clerk_secret_role() -> str:
    kinds = "; ".join(f"{k} = {v}" for k, v in WEATHER.items())
    return ("You secretly decide the weather, plagues, who moves to a tiny town, which delegates of other towns visit it and whether it becomes a kingdom. You only act when a public announcement "
            f"says or clearly suggests it. Weather kinds: {kinds}. Snow or cold means frost. Good weather means clear. Flooding means flood. "
            f"New people can be a {', a '.join(JOB_ITEMS)}, or any. If the announcement is about something else, "
            "change nothing.")


def secret_task(notice: str, town, earliest: str) -> tuple:
    task = (f'The announcement: "{notice}"\n\n'
            f"changes_weather: yes only if it speaks of weather, a season or a sky event. "
            "weather: flood if it mentions any flooding, otherwise the kind that fits best. "
            f"starts_in_days: the days until it starts, up to {MAX_WAIT}. 0, meaning {earliest}, only if it is here now or gives "
            f"no time; 'in two days' is {2 if earliest == 'today' else 1}. "
            f"lasts_days: how long it goes on, 1 to {MAX_LENGTH}; 'for six days' is 6. "
            f"people_arriving: how many people it says will come to live here for good, 0 if none. People who only visit do not count."
            f" The town has "
            f"{len(town.people)} people and room for {LARGEST_TOWN}. {', '.join(ARRIVING.values())}: how many of them have each job. 'A doctor and two builders' is {ARRIVING['doctor']} 1 and {ARRIVING['builder']} 2. Use 0 for a job it does not name. name: a name only if the "
            "announcement gives one, otherwise nobody. plague: yes only if it says a plague, epidemic or other sickness that "
            f"spreads is here or on its way. plague_in_days: the days until it starts, up to {MAX_WAIT}, counted like starts_in_days. kingdom: yes only if it says the town becomes a kingdom or a monarchy, or gets a king or a queen. A king in a story, a joke or another land is a no. kingdom_in_days: the days until then, up to {MAX_WAIT}, counted like starts_in_days. "
            "visitors: yes only if it says that delegates, envoys, ambassadors, guests or other visitors come to the town for a while. People who move here, a merchant and raiders are a no. "
            f"visitors_from: the town or land they come from, or nobody if it does not say. visitors_count: how many, 1 to {abroad.MOST_GUESTS}. 'An ambassador' or one named person is 1; 'delegates' without a number is 2. "
            f"visitors_in_days: the days until they come, up to {MAX_WAIT}, counted like starts_in_days. visitors_stay_days: how many days they stay, 1 to {abroad.LONGEST_STAY}; 2 if it does not say. "
            "visitors_gift: what they bring, none only if it says they bring nothing, or any if it does not say. visitors_purpose: why they come and what they will ask about, in a few words that start with to, "
            "using only what the announcement says, or none if it does not say. why: one short sentence.")
    fields = {"why": TEXT, "changes_weather": YES_NO, "weather": choice(WEATHER), "starts_in_days": whole(0, MAX_WAIT),
              "lasts_days": whole(1, MAX_LENGTH), "people_arriving": whole(0, LARGEST_TOWN),
              **{field: whole(0, LARGEST_TOWN) for field in ARRIVING.values()}, "name": TEXT,
              "plague": YES_NO, "plague_in_days": whole(0, MAX_WAIT),
              "kingdom": YES_NO, "kingdom_in_days": whole(0, MAX_WAIT),
              "visitors": YES_NO, "visitors_from": TEXT, "visitors_count": whole(1, abroad.MOST_GUESTS), "visitors_in_days": whole(0, MAX_WAIT),
              "visitors_stay_days": whole(1, abroad.LONGEST_STAY), "visitors_gift": choice(("any", "none", *ITEMS)), "visitors_purpose": TEXT}
    return task, fields


def opening_task(town) -> tuple:
    past = "; ".join(town.topics) or "none"
    task = ("Open today's meeting. Pick the one question that matters most today, given the facts above and what has "
            "happened this morning. If someone could die, that comes first. Next come people who are weak, ill or short for supper. A notice on the board comes after those. Otherwise avoid repeating recent questions: "
            f"{past}. topic: the question in under 12 words. speech: say it to the town.")
    return task, {"topic": TEXT, "speech": TEXT}


def proposal_task(town, plans=()) -> tuple:
    law = town.law
    listed = "; ".join(f'"{plan.title}" by {plan.author}: {plan.food_share} food, {plan.timber_share} timber, tax {plan.tax}, store for {plan.store_for}, rule {plan.rule or "none"}' for plan in plans)
    taken = f"\nAlready proposed today: {listed}. Do not propose the same again. Say no and say what you think of it, or propose something truly different." if plans else ""
    now = (f"food_share {law.food_share}, timber_share {law.timber_share}, tax {law.tax}, store_for {law.store_for}, "
           f"rule {law.rule or 'none'}")
    task = (f"Do you want to change the law? The law now: {now}.{taken}\npropose: yes or no. Say no if the law suits you. "
            f"If yes, fill in the whole new law. It passes only if more than half of the {'council says yes and neither the king nor the queen blocks it' if realm.of(town) else 'town says yes'}, and no law can change "
            f"that or name the {'crown or its court' if realm.of(town) else 'leader'}. "
            f"food_share and timber_share: 0 to {MAX_SHARE}, the most each person must give the common store each "
            f"day. It is only taken from what they have left after setting aside tonight's supper, so nobody goes hungry for it. tax: 0 to {MAX_TAX}, the coins from each day's wage that go to the town. store_for: {'; '.join(f'{k} = {v}' for k, v in STORE_RULES.items())}. rule: for an enforceable pledge by you use exactly give 3 food to Common store in 5 days (vary quantity 1-20, item, recipient and days 1-30), or one promise in your own "
            "words that everyone must keep, or none. " + ("" if realm.of(town) else
            f"offices: officials. {KEEP} = leave them as they are, {CHANGE} = you name them next, "
            f"{NONE} = nobody holds a post. There can be a storekeeper who decides who "
            "buys food first in a shortage and deals with the merchant for the common store, and a secretary who writes the town's history. ") + ("title: a short name. speech: what you say to the town; it must "
            "match your choices, in under 50 words."))
    fields = {"propose": YES_NO, 
              "food_share": whole(0, MAX_SHARE), "timber_share": whole(0, MAX_SHARE), "tax": whole(0, MAX_TAX), "store_for": choice(STORE_RULES),
              "rule": TEXT, **({} if realm.of(town) else {"offices": choice((KEEP, CHANGE, NONE))}), "title": TEXT, "speech": TEXT}
    return task, fields


def own_plan(name: str, plans: list) -> str:
    mine = [f"plan {i + 1}" for i, plan in enumerate(plans) if plan.author == name]
    return f"You proposed {' and '.join(mine)} yourself. " if mine else ""


def offices_task(town, law) -> tuple:
    """The second half of a proposal: who sits where. Asked only of people who want to change the posts."""
    names = ["nobody", *town.names()]
    task = (f'Your plan "{law.title}": {law.describe(town.names())}\nNow name who holds which post in your plan. You may pick anyone, '
            "yourself too, or nobody for a post you do not want. " +
            " ".join(f"{post}: may {what.removeprefix('may ')}." for post, what in POSTS.items()) +
            " For each post, the matching title is the name you want to give it, in 1 to 3 words. It names a job, so it "
            "must not be a slogan, a person's name or the title of the plan. ")
    fields = {}
    for post in POSTS:
        fields |= {post: choice(names), f"{post}_title": TEXT}
    return task, fields


def petition_task(town) -> tuple:
    """What everyone outside the court may do at the start of a meeting in a kingdom."""
    return ("Only the crown and the council may propose laws, and only the council votes. You can still speak. speech: say what you want from them, what they do well or badly, "
            "or what you will do yourself, in under 50 words.", {"speech": TEXT})


def crown_speech_task() -> tuple:
    return ("In a moment everyone votes for a king and a queen, who will rule for life. Anyone can hold either title. speech: say in under 40 words whether you want a crown, who deserves one, "
            "or what you think of having a kingdom at all.", {"speech": TEXT})


def crown_ballot_task(names: list) -> tuple:
    return ("Vote in secret for a king and a queen. Pick two different people, yourself too if you like. They need not be a couple. Judge by what they have said and done, and by what they would do for you. "
            "reason: one honest sentence. king and queen: your choices.", {"reason": TEXT, "king": choice(names), "queen": choice(names)})


def appoint_task(town, ruler: str, seats: list, free: list) -> tuple:
    wanted = "; ".join(f"seat_{i + 1}: {'a councillor, who votes on the laws' if post == realm.COUNCILLOR else f'the {realm.ROYAL_TITLES[post]}, who may {POSTS[post]}'}" for i, post in enumerate(seats))
    return (f"You are the {realm.title(town, ruler)}, and these seats at your court are empty. You must fill them, each with a different person. {wanted}. "
            "Choose whom you trust, need, owe or want to keep close. speech: tell the town why, in one or two sentences.",
            {"speech": TEXT, **{f"seat_{i + 1}": choice(free) for i in range(len(seats))}})


def consort_task(throne: str, others: list) -> tuple:
    return (f"You rule alone now, and a kingdom needs a king and a queen. choose: who becomes {throne} and rules beside you for life. speech: tell the town why, in one or two sentences.",
            {"speech": TEXT, "choose": choice(others)})


def assent_task(law, words: str) -> tuple:
    return (f'The council has passed a new law, "{law.title}" by {law.author}: {words}\nYou may let it stand or block it. block: yes stops it, no accepts it. Think of what it does to you, to your people and to your power. '
            "speech: tell the town, in one or two sentences.", {"speech": TEXT, "block": YES_NO})


def rally_choice(town) -> str:
    if realm.of(town):
        return (f" rally: {' and '.join(in_power(town))} wear the crown. Say yes only if you want to end the kingdom: you stand up against them in public. If more than half of the town does so today, the crown "
                "falls at once and the town elects a leader again. Otherwise no.")
    return (f" rally: {' and '.join(in_power(town))} is the leader. If they act like a tyrant, say yes to stand up in public and "
            "rally to the clerk, who can call a vote to remove them. Otherwise no.")


def appeal_choice(town) -> str:
    return f" appeal: ask the town for food, timber or both, otherwise no. {taxes.appeal_rules(town)}"


def ruling_task(town, rallied: list, rulers: str) -> tuple:
    return (f"{len(rallied)} of {len(town.people)} people ({', '.join(rallied)}) rally to you against {rulers}, calling it "
            "tyranny. Judge only by the facts above. Tyranny means using power for oneself while others suffer, or silencing "
            "the town. Harsh words or bad luck are not tyranny. Calling a vote is not taking a side. tyranny: yes calls a vote where the whole town decides whether "
            "to remove them; no means no vote today. speech: give your reason to the town, without proposing a solution.",
            {"speech": TEXT, "tyranny": YES_NO})


def recall_task(rulers: str) -> tuple:
    return (f"The clerk has called a vote on {rulers}. Vote in secret. remove: yes takes away their post, "
            "and the town elects a leader tomorrow; no keeps them. reason: one honest sentence.",
            {"reason": TEXT, "remove": YES_NO})


def campaign_task(town, day: int) -> tuple:
    now = in_power(town)
    return ((f"{now[0]} is the leader until today's vote. " if now else "The town has no leader. ") +
            "In a moment everyone votes in secret for one. The leader speaks first at meetings and may order people to work, "
            f"but cannot make laws alone, and serves until the election on day {next_election(day)}. speech: say in under 40 "
            "words whether you want the post, or who should have it and why.", {"speech": TEXT})


def leader_ballot_task(candidates, again: bool) -> tuple:
    task = (f"Nobody got more than half of the votes, so this is the second and last vote. You may pick only {' or '.join(candidates)}. "
            if again else "Vote in secret for the leader. You may vote for anyone, yourself too. ")
    return (task + "Judge by what they have said and done. reason: one honest sentence. leader: your choice.",
            {"reason": TEXT, "leader": choice(candidates)})


def ballot_task(town, titles: dict) -> tuple:
    lines = [f"{post}: who should be {title}" for post, title in titles.items()]
    return ("It is election day for the other posts too. Vote in secret. You may vote for anyone, yourself too. Think of what they have done, not "
            f"only what they say. reason: one honest sentence. {'. '.join(lines)}.",
            {"reason": TEXT, **{post: choice(town.names()) for post in titles}})


def orders_task(town, others: list) -> tuple:
    task = (f"You are the {realm.title(town, holder(town, 'leader'))}. You may order up to {MOST_ORDERS} people to do a job today. They may refuse, but "
            f"everyone will hear of it. The town eats {FOOD_NEEDED_PER_DAY * len(town.people) + len(town.children)} food a day and the common "
            f"store holds {town.store.get('food', 0)}. {supper.needs(town)} One job brings one thing, so an order can cost someone their own supper. Cooking burns {COOKING_TIMBER * len(fires.every_fire(town))} timber a day and the store holds {town.store.get('timber', 0)}. Only farm and forage bring food; herbs heal but nobody can eat them. person_1 to person_{MOST_ORDERS}: a name, or nobody. job_1 to "
            f"job_{MOST_ORDERS}: their job. speech: say why, in one sentence. "
            f"The town has {town.store.get('coins', 0)} coins in its common store, from the tax and from sales. spend_tax: what they pay for from now on: {'; '.join(f'{k} = {v}' for k, v in taxes.SPENDING.items())}. Now it is {taxes.spending(town)}.")
    fields, jobs = {"speech": TEXT, "spend_tax": choice(taxes.SPENDING)}, ORDERS
    enemy = abroad.raid_by(town, town.day)
    if enemy:
        jobs = (abroad.DEFEND, *ORDERS)
        task += f" {abroad.DEFEND}: {abroad.guard_duty(town, enemy)}."
    spare, need = projects.spare_timber(town), projects.need_timber(town)
    if spare and need:
        task += (f" The store has {spare} timber to spare, beyond {projects.FUEL_DAYS} days of cooking for the whole town. You may send some of it to one town building: {'; '.join(f'{projects.named(name)} still needs {n} timber' + (f' and {projects.missing(town, name)["help"]} help' if projects.missing(town, name)["help"] else '') for name, n in need.items())}. "
                 "build_with_store: which building, or none. store_timber_sent: how much. Everyone will hear of it, and it is your choice.")
        fields |= {"build_with_store": choice([projects.NONE, *need]), "store_timber_sent": whole(0, min(spare, projects.LONGEST))}
    for i in range(MOST_ORDERS):
        fields |= {f"person_{i + 1}": choice(["nobody", *others]), f"job_{i + 1}": choice(jobs)}
    return task, fields


def order_received(chief: str, order: str, missing: dict, title: str = "leader", pay: dict | None = None) -> str:
    paid = f" If you do it, you get {listing(pay)} from the common store when the work is done, before supper, on top of your usual wage." if pay else ""
    missing = {item: n - (pay or {}).get(item, 0) for item, n in missing.items() if n > (pay or {}).get(item, 0)}
    hungry = (f" {'Even then you' if paid else 'You'} are short of {listing(missing)} for supper. If the order does not bring that, doing work that does is a fair reason to refuse."
              if missing else "")
    return (f"\n\n{chief}, the {title}, has ordered you to {order} today.{paid} Choose {order} to obey. If you choose anything "
            f"else, you refuse, and everyone will hear it. answer: what you say to them in public, one sentence.{hungry}")


def serving_task(town, title: str, waiting: dict, food: int) -> tuple:
    line = ", ".join(f"{name} needs {need} ({looks(town.person(name))})" for name, need in waiting.items())
    task = (f"You are the {title}. Tonight the common store holds {food} food, which is not enough. Waiting: {line}. "
            f"serve_1 to serve_{MOST_SERVED_FIRST}: who may buy first, in order, or nobody. Whatever is left can be bought by "
            "the weakest first. speech: tell the town why, in one sentence.")
    fields = {"speech": TEXT}
    return task, {**fields, **{f"serve_{i + 1}": choice(["nobody", *waiting]) for i in range(MOST_SERVED_FIRST)}}


def record_task(town, title: str, facts: str) -> tuple:
    lost = (f"Dead: {', '.join(name for name, *_ in town.dead)}." if town.dead else
            "Nobody has ever died here, so do not write about death.")
    task = (f"You are the {title}. Rewrite the official town record: the whole history that matters, in under 70 words. "
            "Everyone will read it, and newcomers will know the town only through it. Keep laws, elections, promises "
            f"and who did what. Alive today: {', '.join(town.names())}. {lost} What is written now: {town.chronicle or '(nothing yet)'}\n"
            f"What happened today:\n{facts}")
    return task, {"record": TEXT}


def debate_task(name: str) -> str:
    return (f"Now talk about today's question. You are {name}. Answer one of the others by name: agree, object, bargain, "
            "or ask for something you need. If you are short of food or fuel tonight, or someone is ill, deal with that before anything else: "
            "say what you need or can spare, how much, and with whom. You need not go along with the others. Use under 50 words and do not repeat anyone.")


def building_talk(town, name: str) -> str:
    """Only for those with supper in hand: something to think about beyond today."""
    buildings = projects.open_to_help(town)
    if supper.shortage(town, name) or not buildings:
        return ""
    begun = [b for b in buildings if b in town.society.get("sites", {})]
    return (f" Your own supper is safe today, so you can also think further ahead. {f'The town has begun: {', '.join(projects.called(b) for b in begun)}. ' if begun else ''}"
            "If a town building would make life better for you or others, say which one, why, and who should join you. If you think it is not worth it, you may say that instead, or talk about something else.")


def private_choices(town, name: str, day: int) -> tuple:
    """What goes with a speech in the debate: an accusation for all to hear, and a whisper only one person hears."""
    others = [n for n in town.names() if n != name]
    task = (" whisper_to: usually nobody. If you have a real secret, a plan or a warning for one person only, their name. "
            "whisper: what you tell them, in under 25 words, or empty.")
    fields = {"whisper_to": choice(["nobody", *others]), "whisper": TEXT}
    charges, open_to_trial = possible_charges(town, day), [n for n in others if may_be_tried(town, n, day)]
    if not charges or not open_to_trial:
        return task, fields
    alone = [charge for charge in charges if enough_accusers(town, 1, charge)]
    needs = ("that is enough for a trial today" if alone == charges else
             "if someone else accuses them too there is a trial today" + (f", but for {alone[0]} your word alone is enough" if alone else ""))
    task += (" proof: one thing you saw yourself or were told that proves someone did wrong, or: I have no proof. accuse: "
             f"without proof, nobody. With proof you may name the one who did it, never the one it was done to; everyone "
             f"hears it, and {needs}. A bad plan or a disagreement is not a crime. charge: what they did.")
    if realm.of(town):
        task += " The king and the queen cannot be accused."
    closed = [n for n in others if n not in open_to_trial and n not in in_power(town)]
    if closed:      # without this, people with proof about someone they cannot name just name someone else
        task += (f" Tried too recently to be accused again today: {', '.join(closed)}. If your proof is about them, "
                 "accuse nobody.")
    return task, {**fields, "proof": TEXT, "accuse": choice(["nobody", *open_to_trial]), "charge": choice(charges)}


def defence_task(accuser: str, charge: str) -> str:
    return (f"You are on trial for {charge}, accused by {accuser}. The others will judge you. speech: answer the town in "
            "under 50 words. You may tell the truth, lie, admit it or accuse someone else.")


def verdict_task(accused: str, charge: str, record: str = "") -> tuple:
    return (f"Judge {accused}, on trial for {charge}. Vote in secret. Think about what you saw and heard yourself; an "
            f"accusation alone is not proof. {record}guilty: yes or no. punishment, used only if more than half say guilty: "
            f"{'; '.join(f'{k} = {v}' for k, v in PUNISHMENTS.items())}. reason: one honest sentence.",
            {"reason": TEXT, "guilty": YES_NO, "punishment": choice(PUNISHMENTS)})


def deal_task(town, merchant, owner: str) -> tuple:
    items = town.store if owner == STORE else town.person(owner).items
    goods = dict(merchant.goods)
    whose = (f"You keep the common store, so you may deal for it now. It holds {listing(items)}. Its coins and goods belong "
             "to the town" if owner == STORE else f"You may deal for yourself now. You have {listing(items)}")
    task = (f"The travelling merchant is here. {whose}. {PRICES} The merchant has {listing(goods)} and {merchant.coins} "
            "coins left. You sell first, then you can spend what you got. sell_item and sell_amount: what you sell, or "
            f"nothing and 0. buy_item and buy_amount: what you buy, or nothing and 0. Nobody can eat timber or coins, but every cooking fire takes {COOKING_TIMBER} timber a night.")
    return task, {"sell_item": choice(["nothing", *(i for i in BUYS if items.get(i, 0))]), "sell_amount": whole(0, MOST_PER_DEAL),
                  "buy_item": choice(["nothing", *(i for i in SELLS if goods.get(i, 0))]), "buy_amount": whole(0, MOST_PER_DEAL)}


def after_deal(town, person, give: dict, get: dict, giver: str = "") -> str:
    """What someone would be left with, so that nobody trades away their own supper by mistake."""
    left = {item: person.items.get(item, 0) + give.get(item, 0) - get.get(item, 0) for item in ("food", "timber")}
    mates = [n for n in fires.around(town, person.name) if n != person.name]
    theirs = sum(town.person(n).items.get("timber", 0) for n in mates) + (get.get("timber", 0) - give.get("timber", 0) if giver in mates else 0)
    return f"If you accept, you will have {left['food']} food and {left['timber']} timber. Your supper tonight takes {supper.food_needed(town, person.name)} food{', your children included,' if supper.food_needed(town, person.name) > FOOD_NEEDED_PER_DAY else ''} and {COOKING_TIMBER} timber for the fire{f', and those who share it with you will have {theirs}' if mates else ''}."


def supper_task(person, missing: dict, others: list, brought: dict, tried=()) -> tuple:
    seen = "; ".join(f"{name} brought in {listing(goods)}" for name, goods in brought.items()) or "nobody brought in anything"
    task = (f"Work is over and supper is next. You have {listing(person.items)}, and you are still short of {listing(missing)}. If you do nothing you go hungry. "
            f"Everyone saw today's work: {seen}. {f'You have already tried {" and ".join(tried)}. ' if tried else ''}You may ask one person for one thing now, and they may say no. ask: who, or nobody. "
            "want and want_amount: what you need from them. pay_with and pay_amount: what you give for it, coins too, or nothing and 0 to ask for a gift. "
            "Keep what you need for your own supper. speech: what you say to them, one sentence.")
    owned = [item for item in ITEMS if person.items.get(item, 0)]
    return task, {"speech": TEXT, "ask": choice(["nobody", *others]), "want": choice(missing), "want_amount": whole(1, 20),
                  "pay_with": choice(["nothing", *owned]), "pay_amount": whole(0, 20)}


def _duties_today(person, town, contracts: list) -> str:
    short = shelter_cost(person) - person.items.get("timber", 0)
    agreed = [f"{JOBS[c['item']].format(c['to'])} by day {c['due']}" + (", which is overdue" if c["status"] == "late" else "") +
              (f", for which you still lack {short} timber" if c["item"] == "shelter" and short > 0 else "") + (f" for {listing(c['pay'])}" if c["pay"] else "") for c in contracts]
    ill = [f"{name} is {how}" for name, how in supper.patients(town).items() if name != person.name] if person.items.get("herbs", 0) else []
    return ((f"You have a contract to {'; and to '.join(agreed)}. " if agreed else "") +
            (f"You have herbs, and {'; '.join(ill)}. You may treat them for nothing, or first offer to heal them for pay. " if ill else ""))


def _trade_choices(person, others: list) -> tuple:
    """The part of a turn where someone may offer a trade or a gift."""
    owned = [item for item in ITEMS if person.items.get(item, 0)] or ["food"]
    return ("You may also offer one trade or gift. trade_with: a person, Common store (only for a gift to it) or nobody. You give "
            "give_amount of give_item and get get_amount of get_item. For a gift, get_amount is 0. You can only give what you own. "
            "Predict trade_chance for acceptance, -1 if unsure. ",
            {"trade_with": choice(["nobody", *others]), "give_item": choice(owned), "give_amount": whole(0, 20),
             "get_item": choice(ITEMS), "get_amount": whole(0, 20), "trade_chance": whole(-1, 100)})


def _store_choices(town, person, works=None) -> tuple:
    """The part of a turn where someone may buy from the common store."""
    left, coins = shop.for_sale(town, person.name, works), person.items.get("coins", 0)
    if not left or not coins:
        return "", {}
    after_law = [f"{n} {item}" for item, n in (("food", town.law.food_share), ("timber", town.law.timber_share)) if n]
    return (f"The common store is open. For {STORE_PRICE} coin each you can buy up to {listing(left)} now, and you have {listing({'coins': coins})}. {' and '.join(shop.COUNTER[item] for item in left)}: how many you buy, or 0. "
            "It is yours at once: for supper, to keep, to trade, or for tomorrow's work. "
            f"{f'Tonight the law still takes up to {' and '.join(after_law)} of whatever you have beyond your supper. ' if after_law else ''}",
            {shop.COUNTER[item]: whole(0, n) for item, n in left.items()})


def _initiative_choices(others: list) -> tuple:
    """The part of a turn where someone may do something for or with others, besides work."""
    return ("Optional initiative uses with_person, resource, quantity (1-20), within (1-30 days), skill and topic_detail. "
            "For a loan match the request. Pay or extend a specific resource debt. Paid training offers coins. "
            "Hire asks with_person to build your shelter or heal you within that many days, and resource and quantity are what you pay them when it is done. An offer to heal or build a shelter for pay is the other way round: you do it for with_person, and they pay you that much of resource when it is done, if they agree. A promise to build a shelter for with_person is free. You can also forgive or extend work that someone has agreed to do for you. "
            "Use topic_detail for a named party, custom, appeal grounds or private advice. Ally and cooperate require mutual choice. "
            "Admire privately. Mediate with_person and the person in topic_detail. Job change needs 40 skill. A plot costs 8 coins. Insurance costs 2 for 15 days. Deposit and insure need a finished bank. Use none when unsure. ",
            {"initiative": choice(civic.ACTIONS), "with_person": choice(["nobody", *others]), "resource": choice(ITEMS),
             "quantity": whole(1, 20), "within": whole(1, 30), "skill": choice(mind.SKILLS), "topic_detail": TEXT})


def work_task(jobs: dict, person, town, others: list, contracts=(), works=None) -> tuple:
    options = "\n".join(f"- {label}: {gives}" for label, (_, gives) in jobs.items())
    trading, trade_fields = _trade_choices(person, others)
    buying, store_fields = _store_choices(town, person, works)
    initiative, initiative_fields = _initiative_choices(others)
    begin = "It is a day off, but you may work if you want to." if is_day_off(town.day) else "The meeting is over. Choose your work for today:"
    task = (f"{begin}\n{options}\n\n{_duties_today(person, town, contracts)}{supper.told_to(town, person, works=works)}"
            "What you bring in today counts for supper, but one job brings only one thing. After work, whoever is still short may ask a neighbour, who may say no. "
            f"{buying}{trading}steal_from: someone to steal from today, or nobody. Your nature and your needs decide, not good manners. A thief takes up to "
            f"{MOST_STOLEN} of steal_item from someone, may be seen, and can be put on trial. thought: your honest private reason, one sentence. "
            f"Predict chance 0-100 of completing work, eating fully and avoiding injury (-1 uses past rates), and theft_chance for obtaining goods. {initiative}")
    return task, {"thought": TEXT, "work": choice(jobs), **store_fields, **trade_fields, "steal_from": choice(["nobody", *others, *abroad.guests(town)]), "steal_item": choice(ITEMS),
                  "theft_chance": whole(-1, 100), "chance": whole(-1, 100), **initiative_fields}


def free_time_task(town, person, others: list, works=None, gamblers: list = (), most: int = 0) -> tuple:
    """One conversation on a day off."""
    trading, trade_fields = _trade_choices(person, [*others, STORE])
    initiative, initiative_fields = _initiative_choices([*others, STORE])
    buying, store_fields = _store_choices(town, person, works)
    task = ("It is your day off, with time to spend as you like. Talk about anything: yourself, someone here, a memory, a joke, gossip, a quarrel, "
            "a dream, a plan, a deal or something the town could build together. It need not be about food or work, and it should sound like you. talk_to: one person, who will answer you, or everyone. "
            f"speech: what you say, in under 50 words. Do not repeat what was already said. {buying}{trading}{initiative}"
            + (f" dice_with: someone to play dice with, or nobody. {_dice_rules(gamblers, most)}" if gamblers else ""))
    dice_fields = {"dice_with": choice(["nobody", *gamblers]), "stake": whole(0, most)} if gamblers else {}
    return task, {"talk_to": choice(["everyone", *others]), "speech": TEXT, **store_fields, **trade_fields, **initiative_fields, **dice_fields}


def fireside_task(town, name: str, mates: list) -> tuple:
    """A few words around the fire on a night without a market."""
    return (f"Supper is over and you sit around the fire with {' and '.join(mates)}. Say one thing to them, in under 35 words: a story, a joke, a memory, a worry, some gossip, thanks, a tease, or what you really thought of today. "
            "If someone at your fire has just spoken, you may answer them. Enough has been said about how much food and timber there is. speech: what you say.", {"speech": TEXT})


def _of_each_other(town, one: str, other: str) -> str:
    """Only what they already know. Nobody is told how homes or families come about."""
    if town.person(one).partner != other:
        return ""
    children = [c.name for c in town.children if one in c.parents and other in c.parents]
    return " You two share a home." + (f" Your children together: {', '.join(children)}." if children else "")


def together_task(town, one: str, other: str) -> tuple:
    return (f"You and {other} chose to spend this evening together.{_of_each_other(town, one, other)} we_do: what you two do, in 3 to 12 words, starting with a verb ending in -ing, such as walking by the river or mending a coat. "
            "Make it fit the two of you, tonight's weather and your day, and do something you did not do lately. It costs nothing, and gives, sells or builds nothing. "
            f"speech: what you say to {other} while you do it, in under 40 words, as you would only say it to them. Keep it tender, funny or honest, and nothing explicit.", {"we_do": TEXT, "speech": TEXT})


def together_answer(town, one: str, other: str, did: str, said: str) -> tuple:
    return (f"You and {other} spend this evening together: {did}.{_of_each_other(town, one, other)} {other} says to you: {said}\nspeech: what you answer, in under 40 words, as you would only say it to them. Keep it tender, funny or honest, and nothing explicit.",
            {"speech": TEXT})


def _days_off(day: int) -> str:
    if is_day_off(day):
        return "Today is a day off, so nobody has to work."
    left = DAY_OFF_EVERY - day % DAY_OFF_EVERY
    coming = f"Every {DAY_OFF_EVERY}th day is a day off, next on day {day + left}."
    return coming + (" People still eat that day, so bring in food and timber for it beforehand." if left <= 2 else "")


def _market_nights(day: int, stage: str) -> str:
    if not is_market_night(day) or stage == supper.OVER:
        return f"Every {MARKET_EVERY} days there is a night market after work, next on day {(day // MARKET_EVERY + 1) * MARKET_EVERY}."
    tonight = "This evening is the night market, where anyone may put out a stall and sell spare goods, a treatment or a shelter at their own price, and people play dice for coins."
    return tonight if is_day_off(day) or stage == supper.AFTER_WORK else f"{tonight} So what you bring in today beyond your own needs can earn you something."


def stall_task(town, person, goods: list, nothing: str) -> tuple:
    """What someone sells tonight, if anything."""
    spare = {"food": person.items.get("food", 0) - supper.food_needed(town, person.name) - town.law.food_share,
             "timber": min(person.items.get("timber", 0), fires.fuel(town, person.name) - COOKING_TIMBER) - town.law.timber_share}
    spare = {item: n for item, n in spare.items() if n > 0}
    task = (f"The night market is opening. You have {listing(person.items)}. After supper tonight{' and what the law collects' if town.law.food_share or town.law.timber_share else ''} you would have {listing(spare) if spare else 'no food or timber'} to spare. "
            f"You may put out one stall. sell: what you sell, or {nothing} if you only want to look around. amount: how much of it one buyer gets. "
            "price and price_in: what they pay you for that, usually coins. how_many: how many buyers you have enough for. If you sell nothing, these are 0. A treatment or a shelter can be sold once. A treatment is healing one person "
            "on the next working day for 1 herb, and a shelter is building one within 3 days; you are paid when the work is done, and everyone hears if you do not do it. "
            "Set your own price: what is it worth to others, and what do you want tonight? speech: what you call out to people passing by, in your own way, in under 25 words.")
    return task, {"sell": choice([nothing, *goods]), "amount": whole(0, 20), "price": whole(0, 40), "price_in": choice(["coins", *(i for i in ITEMS if i != "coins")]),
                  "how_many": whole(0, 10), "speech": TEXT}


def browse_task(town, person, stalls: dict, others: list, busy: list, ways: tuple, gamblers: list = (), most: int = 0) -> tuple:
    """One visit at the night market. `gamblers` are those who could play dice."""
    chat, buy, haggle = ways
    listed = "\n".join(f"- {name}: {offer}" for name, offer in stalls.items()) or "- nobody has anything left to sell"
    task = (f"You are at the night market. The stalls with something left:\n{listed}\n\nYou have {listing(person.items)}. {supper.told_to(town, person, supper.AFTER_WORK)}"
            f"{f'{" and ".join(busy)} already had plenty of company tonight. ' if busy else ''}visit: one person, or nobody to go home. do: {buy} at the asking price, {haggle}, where they may say no, {'dice, or ' if gamblers else 'or '}{chat}, about anything you like, with anyone, stall or not. "
            f"{_dice_rules(gamblers, most) if gamblers else ''}"
            "offer: if you haggle, how much you would pay instead, in what they ask for. A treatment or a shelter is paid for when the work is done, and what you cannot pay then you will owe. "
            "You do not have to buy, but food and timber keep for tomorrow, tools help with work and herbs heal. This is an evening out, not a meeting: leave laws, posts, orders and who refused what "
            "for another day. Joke, flirt, gossip, tell a story, admire or mock what is on sale, or ask about someone's life. speech: what you say to them, in under 35 words. Sound like yourself, and do not repeat what was already said.")
    fields = {"visit": choice(["nobody", *others]), "do": choice([*ways, "dice"] if gamblers else ways), "offer": whole(0, 40), "speech": TEXT}
    return task, {**fields, "stake": whole(0, most)} if gamblers else fields


def _dice_rules(gamblers: list, most: int) -> str:
    return (f"Dice: you and one other each stake the same coins and roll two dice, and the higher total takes both stakes. It is pure luck, and each of you is as likely to win. "
            f"You could ask {', '.join(gamblers)}, who may say no. stake: the coins each of you puts in, at most {most}, or 0 if you do not play dice. ")


def dice_question(person, asker: str, asked: int, stake: int, said: str) -> str:
    begin = f"{asker} asks you to play dice for {in_coins(asked)} each. They say: {said}\nYou have {listing(person.items)}."
    if not stake:
        return f"{begin} You cannot play, because you have no coins beyond what tonight's supper may need. accept: no. Give a short answer to them, in under 25 words. You need not tell them why."
    less = f" You can stake only {in_coins(stake)}, so it would be for that." if stake < asked else ""
    return (f"{begin}{less} You each roll two dice, and the higher total takes both stakes. "
            "It is pure luck, and each of you is as likely to win. Do you accept? Give a short answer to them, in under 25 words. Sound like yourself.")


def fire_task(town, name: str, room: list) -> tuple:
    return (f"Before work, you may ask someone to share a cooking fire from tonight. {fires.told_to(town, name)}{fires.described(town)} "
            "Whoever shares one needs to cut less timber and has more time for other things, but depends on the others. "
            "cook_with: one person, who may refuse, or nobody if you would rather cook alone. speech: what you say to them, in under 25 words.",
            {"cook_with": choice([fires.NOBODY, *room]), "speech": TEXT})


def fire_answer(town, host: str, guest: str, said: str) -> str:
    around = [n for n in fires.around(town, host) if n != host]
    return (f"{guest} asks to share {'the fire you share with ' + ' and '.join(around) if around else 'a cooking fire with you'} from tonight: {said}\n"
            f"One fire burns {COOKING_TIMBER} timber a night however many of you cook on it, taken first from whoever has put in least, but someone with no timber puts in none. "
            "You could end it any evening. Do you accept? Give a short answer to them.")


def night_task(facts: str, town, person, day: int) -> tuple:
    others = [n for n in town.names() if n != person.name]
    task = (f"The day is over. What happened:\n{facts}\n\ndiary: one sentence, under 25 words, about what you most need "
            "to remember: who helped, who lied, who owes whom, or what you plan.\n"
            "You may also make one edit to your AGENTS.md. It is yours alone and shapes who you are from tomorrow. Edit it "
            "only if today taught you something lasting; most nights choose none. edit: none, add, change or remove. "
            f"line: the line number to change or remove, otherwise 0. text: the new line, written as I, without a number, under "
            f"{LONGEST_LINE} characters, or empty. It can hold at most {MOST_LINES} lines.\n"
            "about, feeling and why: if today changed how you feel about someone, who, how, and the reason in under 12 words; "
            "otherwise nobody and no change. evening_with: who you would like to spend this evening with, or nobody.")
    task += (" Review in one sentence what surprised you, how you felt, who helped or hurt, your values and progress. "
             "Give one tentative lesson or none and a plan for tomorrow. Keep, abandon or set a goal, "
             "with priority 1-100, motive and horizon. For repair trust identify the person in about. For personal, name an ambition in your own words. Rate progress on your personal ambition 0-100 in self_assessment (0 if none).")
    task += (" Pick one value that today's events reinforced or challenged, or none. "
             "Only describe what you know. Mark guesses as uncertain. Keep each reply field under 25 words.")
    extra, fields = _evening_choices(town, person, day)
    return task + extra, {**fields, "ambition": TEXT, "self_assessment":whole(0,100), "principle": choice(["none", *mind.VALUES]), "reconsider": choice(["unchanged","reinforced","challenged"]),
                  "review": TEXT, "lesson": TEXT, "tomorrow": TEXT, "goal": choice(learning.GOALS),
                  "priority": whole(1,100), "motive": TEXT, "horizon": choice(learning.HORIZONS), "diary": TEXT, "edit": choice(EDITS), "line": whole(0, MOST_LINES), "text": TEXT,
                  "about": choice(["nobody", *others]), "feeling": choice(FEELINGS), "why": TEXT,
                  "evening_with": choice(["nobody", *others])}


def _evening_choices(town, person, day: int) -> tuple:
    """What someone may still do for a town building, or change about their fire, after supper."""
    buildings, at_fire = projects.open_to_help(town), fires.choices(town, person.name)
    only_timber = [b for b in buildings if not projects.missing(town, b)["help"]]
    task, fields = "", {}
    if buildings:
        progress = [f"{projects.called(b)} has {projects.progress(town, b)}" for b in buildings if b in town.society.get("sites", {})]
        task += (f"\nOne more decision, about the town's buildings. {'So far ' + '; '.join(progress) + '.' if progress else 'Nobody has started one yet.'} You may add to one tonight, or to none. "
                 f"project_reason: first weigh it up in one sentence: which building would change most for you or the people you care about, and is an evening or some timber worth it now? If you help, everyone hears this sentence. project: which one, or none. project_timber: how much of your {person.items.get('timber', 0)} timber, or 0; tomorrow's fire needs timber too. "
                 f"project_help: yes to spend the evening working on it, which gives {projects.help_in_an_evening(day)} help and tires you a little.{f" {', '.join(only_timber)} need only timber now, so help does nothing there." if only_timber else ""} Either answer is fine, and people will see any help you give."
                 + (f" The town pays 1 coin for each timber and each help, as long as its {taxes.purse(town)} coins last." if taxes.spending(town) == taxes.BUILDINGS and taxes.purse(town) else ""))
        fields = {"project_reason": TEXT, "project": choice([projects.NONE, *buildings]), "project_timber": whole(0, projects.LONGEST), "project_help": YES_NO}
    if at_fire:
        task += "\nfire: stay at the cooking fire you share, or change that from tomorrow."
        fields = {**fields, "fire": choice(at_fire)}
    return task, fields


def story_task(person, old: list) -> str:
    return (f"Your life so far: {person.story or '(nothing written)'}\nOlder diary pages:\n" + "\n".join(old) +
            "\n\nRewrite your life so far in under 70 words. Keep names, debts, promises, grudges and deaths.")


HEADLINE_TASK = ("Write today's headline for the town record: one sentence under 16 words, using only the facts above. "
                 "Do not take a side.")
