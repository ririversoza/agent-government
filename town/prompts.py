"""Everything the agents are told.

SECRET: only `clerk_secret_role` may mention that the clerk controls weather, plagues and arrivals.
Nothing a townsperson sees, and nothing the clerk says in public, may be built from it.
"""
from town import civic, learning, mind
from town.agents_file import EDITS, LONGEST_LINE, MOST_LINES, numbered
from town.character import nature_of
from town.family import partner_of
from town.government import CHANGE, KEEP, NONE, duties, in_power, next_election
from town.justice import MOST_STOLEN, PUNISHMENTS, enough_accusers, may_be_tried, possible_charges
from town.market import BUYS, COIN_RULES, MERCHANT_EVERY, MOST_PER_DEAL, PRICES, SELLS, merchant_is_here, next_visit
from town.people import JOB_ITEMS, LARGEST_TOWN
from town.ties import FEELINGS, feelings
from town.sickness import CARE, ILLNESSES
from town.weather import MAX_LENGTH, MAX_WAIT, WEATHER, season_of
from town.work import SHELTER_COST, SHELTER_COST_BUILDER
from town.world import (COOKING_TIMBER, COUNCIL_SIZE, ELECTION_EVERY, FOOD_NEEDED_PER_DAY, FULL_HEALTH, ITEMS, MAX_SHARE, METHODS, POSTS,
                        STORE, STORE_RULES, listing, voting_method)

MOST_ORDERS = MOST_SERVED_FIRST = 3
ORDERS = ("farm", "forage", "cut timber", "gather herbs")     # jobs anyone can always do
LONGEST_RECORD = 600
TEXT = {"type": "string"}
YES_NO = {"type": "string", "enum": ["yes", "no"]}
CLERK_ROLE = ("You are the clerk of a tiny town. You run its meetings. You are neutral: you never vote, never take a "
              "side, never suggest a solution and never add facts. Speak plainly in one or two short sentences.")


def choice(options) -> dict:
    return {"type": "string", "enum": list(options)}


def whole(low: int, high: int) -> dict:
    return {"type": "integer", "minimum": low, "maximum": high}


def _looks(person) -> str:
    looks = "healthy" if person.health >= 7 else "weak" if person.health >= 4 else "close to death"
    return (f"ill with {ILLNESSES[person.ill].called}" + ("" if looks == "healthy" else f" and {looks}")) if person.ill else looks


def _own_illness(person) -> str:
    if not person.ill:
        return ""
    illness = ILLNESSES[person.ill]
    return (f"You are ill with {illness.called}. It takes {illness.harm} health a night for {person.ill_nights} more "
            f"night{'' if person.ill_nights == 1 else 's'}, and you get half as much work done. For 1 herb a doctor cures it, and anyone else shortens it by {CARE} "
            "nights. ")


def _homes(town, day: int) -> str:
    """What anyone can see of homes and children. Nothing here explains how they come about."""
    pairs = [f"{a.name} and {a.partner} share a home" for a in town.people if partner_of(town, a.name) and a.name < a.partner]
    young = [f"{c.name} (age {c.age(day)}, child of {' and '.join(c.parents)})" for c in town.children]
    return " ".join(filter(None, [f"{'; '.join(pairs)}." if pairs else "", f"Children: {', '.join(young)}." if young else ""]))


def _merchant(day: int) -> str:
    return (f"The travelling merchant is here today. {PRICES}" if merchant_is_here(day) else
            f"A travelling merchant comes every {MERCHANT_EVERY} days, next on day {next_visit(day)}. {PRICES}")


def situation(town, day: int) -> str:
    """Public facts that anyone in the square could see."""
    law = town.law.describe(town.names()) if town.law.day else ("There is no law yet. Nobody has to share, and to make a law, "
                                                    "more than half must say yes.")
    if town.law.method == "leader" and voting_method(town) == "majority":
        law += f" But {town.law.leader} is gone, so changes now need more than half."
    if town.law.method == "council" and voting_method(town) == "majority":
        law += " But nobody is left on the council, so changes now need more than half."
    if town.law.posts or town.law.method in ("leader", "council"):
        law += f" Every post is up for election every {ELECTION_EVERY} days, next on day {next_election(day)}."
    record = (f'\nThe town record, in the words of {town.chronicle_by} on day {town.chronicle_day}, who may be wrong: "{town.chronicle}"'
              if town.chronicle else "")
    dead = ", ".join(f"{name} (day {when}, {cause})" for name, _, when, cause in town.dead[-3:])
    return (f"It is day {day}, {season_of(day)}. Weather today: {WEATHER[town.weather]}. "
            f"The common store holds {listing(town.store)}. "
            f"People: {', '.join(f'{p.name} the {p.job} (age {p.age(day)}, {_looks(p)}, {'has a' if p.shelter else 'no'} shelter)' for p in town.people)}. "
            f"{_homes(town, day)} {_merchant(day)} "
            f"The law: {law}" + (f" Recently died: {dead}." if dead else " Nobody has died in this town.") +
            (f" Banished: {', '.join(name for name, _ in town.gone[-3:])}." if town.gone else "") + record)


def _food_left(person, town) -> str:
    mouths = sum(person.name in child.parents for child in town.children)
    days = person.items.get("food", 0) // (FOOD_NEEDED_PER_DAY + mouths)
    return (f"Your own food lasts {days} more day{'' if days == 1 else 's'}" if days else
            "You do not have enough food of your own for tonight")


def _fuel_left(person, town) -> str:
    if person.items.get("timber", 0) >= COOKING_TIMBER:
        return ""
    may_buy = town.law.store_for == "anyone" or person.given
    return ("You do not have enough timber of your own to cook tonight, so cut some, trade for it, or " +
            ("keep coins to buy it from the common store tonight. " if may_buy else
             "give something to the common store first, so that you may buy it there. "))


def person_role(person, town, day: int) -> str:
    memory = " ".join(filter(None, [person.story, *person.diary])) or "You have only just met."
    private = " ".join(filter(None, [feelings(person, town.names()),
                                     "Only you know this: " + " ".join(person.notes) if person.notes else ""]))
    nature = nature_of(town, person.name)
    home = f"You share a home with {person.partner}. " if partner_of(town, person.name) else ""
    return (f"You are {person.name}, the {person.job} in a tiny town that governs itself. You are {person.age(day)} years old.\n"
            f"{f'Your nature, which you cannot change: {nature}{chr(10)}' if nature else ''}"
            f"Your own AGENTS.md, the instructions you wrote for yourself and follow:\n{numbered(person.instructions)}\n\n"
            f"{situation(town, day)}\n"
            f"Only you know what you own: {listing(person.items)}. Your health is {person.health} of {FULL_HEALTH} and "
            f"you have {'a' if person.shelter else 'no'} shelter. Everyone eats {FOOD_NEEDED_PER_DAY} food a day, and cooking your meal burns {COOKING_TIMBER} timber. Without timber you cannot eat. "
            f"{'The cooking fire also keeps you warm in the frost. ' if town.weather == 'frost' else ''}"
            f"{_own_illness(person)}{_food_left(person, town)}. {_fuel_left(person, town)}" + "Food comes only from farming, foraging, trades, the merchant or the common store. "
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
    return ("You secretly decide the weather, plagues and who moves to a tiny town. You only act when a public announcement "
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
            f"people_arriving: how many people it says will come to live here, 0 if none. The town has "
            f"{len(town.people)} people and room for {LARGEST_TOWN}. job: their job, or any. name: a name only if the "
            "announcement gives one, otherwise nobody. plague: yes only if it says a plague, epidemic or other sickness that "
            f"spreads is here or on its way. plague_in_days: the days until it starts, up to {MAX_WAIT}, counted like starts_in_days. why: one short sentence.")
    fields = {"why": TEXT, "changes_weather": YES_NO, "weather": choice(WEATHER), "starts_in_days": whole(0, MAX_WAIT),
              "lasts_days": whole(1, MAX_LENGTH), "people_arriving": whole(0, LARGEST_TOWN),
              "job": choice([*JOB_ITEMS, "any"]), "name": TEXT,
              "plague": YES_NO, "plague_in_days": whole(0, MAX_WAIT)}
    return task, fields


def opening_task(town) -> tuple:
    past = "; ".join(town.topics) or "none"
    task = ("Open today's meeting. Pick the one question that matters most today, given the facts above and what has "
            "happened this morning. If someone could die, that comes first. Otherwise avoid repeating recent questions: "
            f"{past}. topic: the question in under 12 words. speech: say it to the town.")
    return task, {"topic": TEXT, "speech": TEXT}


def proposal_task(town) -> tuple:
    law = town.law
    now = (f"method {law.method}, leader {law.leader or 'nobody'}, food_share {law.food_share}, timber_share "
           f"{law.timber_share}, store_for {law.store_for}, rule {law.rule or 'none'}")
    task = (f"Do you want to change the law? The law now: {now}.\npropose: yes or no. Say no if the law suits you. "
            f"If yes, fill in the whole new law. method, how future laws are decided: "
            f"{'; '.join(f'{k} = {v}' for k, v in METHODS.items())}. leader: a name only if method is leader, otherwise "
            f"nobody. food_share and timber_share: 0 to {MAX_SHARE}, the most each person must give the common store each "
            f"day. store_for: {'; '.join(f'{k} = {v}' for k, v in STORE_RULES.items())}. rule: for an enforceable pledge by you use exactly give 3 food to Common store in 5 days (vary quantity 1-20, item, recipient and days 1-30), or one promise in your own "
            "words that everyone must keep, or none. "
            f"offices: a council or officials. {KEEP} = leave them as they are, {CHANGE} = you name them next, "
            f"{NONE} = nobody holds a post. There can be a work chief who orders people to farm, a storekeeper who decides who "
            "buys food first in a shortage and deals with the merchant for the common store, and a secretary who writes the town's history. title: a short name. speech: what you say to the town; it must "
            "match your choices, in under 50 words.")
    fields = {"propose": YES_NO, "method": choice(METHODS), "leader": choice([*town.names(), "nobody"]),
              "food_share": whole(0, MAX_SHARE), "timber_share": whole(0, MAX_SHARE), "store_for": choice(STORE_RULES),
              "rule": TEXT, "offices": choice((KEEP, CHANGE, NONE)), "title": TEXT, "speech": TEXT}
    return task, fields


def offices_task(town, law) -> tuple:
    """The second half of a proposal: who sits where. Asked only of people who want to change the posts."""
    names = ["nobody", *town.names()]
    task = (f'Your plan "{law.title}": {law.describe(town.names())}\nNow name who holds which post in your plan. You may pick anyone, '
            "yourself too, or nobody for a post you do not want. " +
            " ".join(f"{post}: may {what.removeprefix('may ')}." for post, what in POSTS.items()) +
            " For each post, the matching title is the name you want to give it, in 1 to 3 words. It names a job, so it "
            "must not be a slogan, a person's name or the title of the plan. ")
    fields = {}
    if law.method == "council":
        task += (f"council_name: what the council is called. member_1 to member_{COUNCIL_SIZE[1]}: at least "
                 f"{COUNCIL_SIZE[0]} different people, then nobody. ")
        fields = {"council_name": TEXT, **{f"member_{i + 1}": choice(names) for i in range(COUNCIL_SIZE[1])}}
    for post in POSTS:
        fields |= {post: choice(names), f"{post}_title": TEXT}
    return task, fields


def rally_choice(town) -> str:
    return (f" rally: {' and '.join(in_power(town))} decide{'s' if len(in_power(town)) == 1 else ''} the law for everyone. If "
            "they rule as tyrants, say yes to stand up in public and rally to the clerk, who can call a vote to remove them. "
            "Otherwise no.")


def ruling_task(town, rallied: list, rulers: str) -> tuple:
    return (f"{len(rallied)} of {len(town.people)} people ({', '.join(rallied)}) rally to you against {rulers}, calling it "
            "tyranny. Judge only by the facts above. Tyranny means using power for oneself while others suffer, or silencing "
            "the town. Harsh words or bad luck are not tyranny. Calling a vote is not taking a side. tyranny: yes calls a vote where the whole town decides whether "
            "to remove them; no means no vote today. speech: give your reason to the town, without proposing a solution.",
            {"speech": TEXT, "tyranny": YES_NO})


def recall_task(rulers: str) -> tuple:
    return (f"The clerk has called a vote on {rulers}. Vote in secret. remove: yes takes away their power to decide the law, "
            "so that more than half of the town decides instead; no keeps them. reason: one honest sentence.",
            {"reason": TEXT, "remove": YES_NO})


def campaign_task(day: int) -> tuple:
    return ("The town has no law and no leader. In a moment everyone votes in secret for a first leader, who would decide the law alone until "
            f"the election on day {next_election(day)}, or for nobody. speech: say in under 40 words whether you want the post, or who should "
            "have it, or why nobody should.", {"speech": TEXT})


def first_ballot_task(town) -> tuple:
    return ("Vote in secret for the first leader. You may vote for anyone, yourself too, or for nobody if you want no leader. "
            "You have only just met, so judge by what was said. reason: one honest sentence.",
            {"reason": TEXT, "leader": choice(["nobody", *town.names()])})


def ballot_task(town, seats: dict, names: dict) -> tuple:
    fields = {"reason": TEXT}
    for what in seats:
        fields |= {"council_1": choice(town.names()), "council_2": choice(town.names())} if what == "council" else {
            what: choice(town.names())}
    lines = [f"council_1 and council_2: the two people you most want on {names[what]}" if what == "council" else
             f"{what}: who should be {names[what]}" for what in seats]
    return ("It is election day. Vote in secret. You may vote for anyone, yourself too. Think of what they have done, not "
            f"only what they say. reason: one honest sentence. {'. '.join(lines)}."), fields


def orders_task(town, title: str, others: list) -> tuple:
    task = (f"You are the {title}. You may order up to {MOST_ORDERS} people to do a job today. They may refuse, but "
            f"everyone will hear of it. The town eats {FOOD_NEEDED_PER_DAY * len(town.people) + len(town.children)} food a day and the common "
            f"store holds {town.store.get('food', 0)}. Cooking burns {COOKING_TIMBER * len(town.people)} timber a day and the store holds {town.store.get('timber', 0)}. Only farm and forage bring food; herbs heal but nobody can eat them. person_1 to person_{MOST_ORDERS}: a name, or nobody. job_1 to "
            f"job_{MOST_ORDERS}: their job. speech: say why, in one sentence.")
    fields = {"speech": TEXT}
    for i in range(MOST_ORDERS):
        fields |= {f"person_{i + 1}": choice(["nobody", *others]), f"job_{i + 1}": choice(ORDERS)}
    return task, fields


def order_received(chief: str, title: str, order: str) -> str:
    return (f"\n\n{chief}, the {title}, has ordered you to {order} today. Choose {order} to obey. If you choose anything "
            "else, you refuse, and everyone will hear it. answer: what you say to them in public, one sentence.")


def serving_task(town, title: str, waiting: dict, food: int) -> tuple:
    line = ", ".join(f"{name} needs {need} ({_looks(town.person(name))})" for name, need in waiting.items())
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
            "or ask for something you need. Use under 50 words and do not repeat anyone.")


def private_choices(town, name: str, day: int) -> tuple:
    """What goes with a speech in the debate: an accusation for all to hear, and a whisper only one person hears."""
    others = [n for n in town.names() if n != name]
    task = (" whisper_to: usually nobody. If you have a real secret, a plan or a warning for one person only, their name. "
            "whisper: what you tell them, in under 25 words, or empty.")
    fields = {"whisper_to": choice(["nobody", *others]), "whisper": TEXT}
    charges, open_to_trial = possible_charges(town, day), [n for n in others if may_be_tried(town, n, day)]
    if not charges or not open_to_trial:
        return task, fields
    needs = ("that is enough for a trial today" if enough_accusers(town, 1) else
             "if someone else accuses them too there is a trial today")
    task += (" proof: one thing you saw yourself or were told that proves someone did wrong, or: I have no proof. accuse: "
             f"without proof, nobody. With proof you may name the one who did it, never the one it was done to; everyone "
             f"hears it, and {needs}. A bad plan or a disagreement is not a crime. charge: what they did.")
    closed = [n for n in others if n not in open_to_trial]
    if closed:      # without this, people with proof about someone they cannot name just name someone else
        task += (f" Tried too recently to be accused again today: {', '.join(closed)}. If your proof is about them, "
                 "accuse nobody.")
    return task, {**fields, "proof": TEXT, "accuse": choice(["nobody", *open_to_trial]), "charge": choice(charges)}


def defence_task(accuser: str, charge: str) -> str:
    return (f"You are on trial for {charge}, accused by {accuser}. The others will judge you. speech: answer the town in "
            "under 50 words. You may tell the truth, lie, admit it or accuse someone else.")


def verdict_task(accused: str, charge: str) -> tuple:
    return (f"Judge {accused}, on trial for {charge}. Vote in secret. Think about what you saw and heard yourself; an "
            "accusation alone is not proof. guilty: yes or no. punishment, used only if more than half say guilty: "
            f"{'; '.join(f'{k} = {v}' for k, v in PUNISHMENTS.items())}. reason: one honest sentence.",
            {"reason": TEXT, "guilty": YES_NO, "punishment": choice(PUNISHMENTS)})


def deal_task(town, merchant, owner: str) -> tuple:
    items = town.store if owner == STORE else town.person(owner).items
    goods = dict(merchant.goods)
    whose = (f"You keep the common store, so you may deal for it now. It holds {listing(items)}. Its coins and goods belong "
             "to the town" if owner == STORE else f"You may deal for yourself now. You have {listing(items)}")
    task = (f"The travelling merchant is here. {whose}. {PRICES} The merchant has {listing(goods)} and {merchant.coins} "
            "coins left. You sell first, then you can spend what you got. sell_item and sell_amount: what you sell, or "
            f"nothing and 0. buy_item and buy_amount: what you buy, or nothing and 0. Nobody can eat timber or coins, but every meal takes {COOKING_TIMBER} timber to cook.")
    return task, {"sell_item": choice(["nothing", *(i for i in BUYS if items.get(i, 0))]), "sell_amount": whole(0, MOST_PER_DEAL),
                  "buy_item": choice(["nothing", *(i for i in SELLS if goods.get(i, 0))]), "buy_amount": whole(0, MOST_PER_DEAL)}


def work_task(jobs: dict, person, town, others: list) -> tuple:
    options = "\n".join(f"- {label}: {gives}" for label, (_, gives) in jobs.items())
    task = (f"The meeting is over. Choose your work for today:\n{options}\n\n"
            "You may also offer one trade or gift. trade_with: a person, Common store (only for a gift to it; at night you buy what you lack from it, if you have coins) or nobody. You give "
            "give_amount of give_item and get get_amount of get_item. For a gift, get_amount is 0. You can only give what "
            f"you own. steal_from: someone to steal from today, or nobody. Your nature and your needs decide, not good manners. A thief takes up to "
            f"{MOST_STOLEN} of steal_item from someone, may be seen, and can be put on trial. thought: your honest private reason, one sentence.")
    owned = [item for item in ITEMS if person.items.get(item, 0)] or ["food"]
    fields = {"thought": TEXT, "work": choice(jobs), "trade_with": choice(["nobody", *others]),
              "give_item": choice(owned), "give_amount": whole(0, 20), "get_item": choice(ITEMS), "get_amount": whole(0, 20),
              "steal_from": choice(["nobody", *others]), "steal_item": choice(ITEMS)}
    task += (" Predict chance 0-100 of completing work, eating fully and avoiding injury (-1 uses past rates). "
             "Optional initiative uses with_person, resource, quantity (1-20), within (1-30 days), skill and topic_detail. "
             "For a loan match the request. Pay or extend a specific resource debt. Paid training offers coins. "
             "Use topic_detail for a named party, custom, appeal grounds or private advice. Ally and cooperate require mutual choice. "
             "Admire privately. Mediate with_person and the person in topic_detail. Job change needs 40 skill. A plot costs 8 coins. Insurance costs 2 for 15 days. Use none when unsure. Predict trade_chance for acceptance and theft_chance for obtaining goods, -1 if unsure.")
    fields.update(trade_chance=whole(-1,100), theft_chance=whole(-1,100), chance=whole(-1,100), initiative=choice(civic.ACTIONS), with_person=choice(["nobody", *others]),
                  resource=choice(ITEMS), quantity=whole(1,20), within=whole(1,30), skill=choice(mind.SKILLS), topic_detail=TEXT)
    return task, fields


def night_task(facts: str, others: list) -> tuple:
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
    return task, {"ambition": TEXT, "self_assessment":whole(0,100), "principle": choice(["none", *mind.VALUES]), "reconsider": choice(["unchanged","reinforced","challenged"]),
                  "review": TEXT, "lesson": TEXT, "tomorrow": TEXT, "goal": choice(learning.GOALS),
                  "priority": whole(1,100), "motive": TEXT, "horizon": choice(learning.HORIZONS), "diary": TEXT, "edit": choice(EDITS), "line": whole(0, MOST_LINES), "text": TEXT,
                  "about": choice(["nobody", *others]), "feeling": choice(FEELINGS), "why": TEXT,
                  "evening_with": choice(["nobody", *others])}


def story_task(person, old: list) -> str:
    return (f"Your life so far: {person.story or '(nothing written)'}\nOlder diary pages:\n" + "\n".join(old) +
            "\n\nRewrite your life so far in under 70 words. Keep names, debts, promises, grudges and deaths.")


HEADLINE_TASK = ("Write today's headline for the town record: one sentence under 16 words, using only the facts above. "
                 "Do not take a side.")
