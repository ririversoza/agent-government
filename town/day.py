"""One day in the town: morning news, warnings, a meeting, work and trade, then night."""
import re
from dataclasses import asdict, replace

from town import abroad, strategy, consequences, civic, delegates, environment, evenings, learning, mind, dealings, offices, prompts as p
from town.agents_file import edit_lines
from town.brain import BadReply
from town.danger import find_dangers
from town.government import CHANGE, KEEP, holder, in_power, may_rally, with_offices
from town.market import food_count
from town.pledges import work_owed_by
from town.people import call_newcomers, welcome_newcomers
from town.stories import has_no_proof, proof_fits, talks_past
from town import day_off, fires, hire, night_market, projects, realm, royal_pay, royals, shop, sickness, sudden, supper, taxes
from town.weather import WEATHER, day_luck, plan_weather, season_of, weather_for
from town.work import PRODUCT, REST, do_work, live_night, possible_work, trade
from town.world import STORE, count_approvals, is_day_off, is_market_night, leading_plans, make_law, runoff_winner, shorten

CLERK, BOARD, TOWN = "Clerk", "Notice board", "Town"
DIARY_PAGES, PAGES_TO_FOLD = 10, 5
TOPICS_REMEMBERED = 5
LONGEST_SPEECH = 700
DEATH_WORDS = re.compile(
    r"\b(kill(s|ed|ing)?|die[sd]?|dead|deaths?|deadly|perish(es|ed)?"
    r"|(starvation|hunger|famine|winter|cold|frost|storm|flood|plagues?|fevers?|sickness)( (is|has|have|had|still|also|finally|then|soon|nearly))* claim(s|ed|ing)?"
    r"|claimed by ((the|a|an) )?(starvation|hunger|famine|winter|cold|frost|storm|flood|plagues?|fevers?|sickness))\b", re.IGNORECASE)
MOST_HEARD, MOST_PROMPT = 12_000, 24_000     # characters of today's talk, and of everything, so it always fits the model
NEVER_CUT = ("notice", "weather", "arrival", "illness", "warning", "law", "food_count", "needs", "day_off", "merchant", "verdict", "stall", "built", "appeal", "guests", "threat", "peace", "sudden")     # on a long day these are kept and old talk is dropped


def words(text: str) -> str:
    """Clean up something the model wrote. One line only, so nobody can fake a line from the board or the clerk."""
    return shorten(" ".join(text.split()), LONGEST_SPEECH)


class Day:
    """Runs one day. `ask` talks to the model, `record` saves events. Call `live()` once."""

    def __init__(self, town, record, ask):
        self.day = town.day + 1
        self.town, self.record, self.ask = mind.prepare(town), record, ask
        self.heard = ()          # what everyone in the square has seen or heard today
        self.vital = frozenset()     # where in `heard` the news that must reach everyone is
        self.changes = []        # facts for the clerk's headline
        self.morning = True
        self.listening = True    # nobody reads the board at night, so late news waits for the morning
        self.warned = set()
        self.new_weather = False         # has a sudden event changed today's weather already?
        self.plague_called = False       # by a sudden event
        self.games = []         # both players of every game of dice today
        self.royal_pay = {}      # what the king or queen promised each person who does the job they were given
        self.paid_by = ""        # the ruler who promised it
        self.set_aside = 0       # for how many people it is kept
        self.obeyed = ()         # who chose to do the job they were ordered to
        self.ballot_chain = None
        self.stage = supper.BEFORE       # how far the day is, for what someone can still do about supper
        self.plans = ()          # the laws proposed today
        self.works = {}          # {name: the job they have chosen today}
        self.night_facts = ""
        self.died = []           # [(person, day, cause)], so their AGENTS.md can be kept

    clean = staticmethod(words)

    def no_invented_deaths(self, field, deaths_are_real):
        def check(reply):
            if not deaths_are_real and DEATH_WORDS.search(reply[field]):
                raise ValueError("nobody has died, so do not say so")
            return reply
        return check

    # --- talking and listening -------------------------------------------------------------------------

    def _public(self, kind, speaker, text, data=None):
        consequences.public(self, kind, speaker, text, data)
        mind.observe(self.town, self.day, kind, speaker, text, data)
        self.record.event(self.day, kind, speaker, text, data)
        if kind in NEVER_CUT:
            self.vital |= {len(self.heard)}
        self.heard = (*self.heard, f"{speaker}: {text}")

    def _so_far(self, room: int = MOST_HEARD) -> str:
        """Today's talk in order. If it is too long, whole lines are dropped, oldest talk first."""
        newest_first = range(len(self.heard) - 1, -1, -1)
        kept = set()
        for i in sorted(newest_first, key=lambda i: i not in self.vital):
            room -= len(self.heard[i]) + 1
            if room < 0:
                break
            kept.add(i)
        return "\n".join(line for i, line in enumerate(self.heard) if i in kept)

    def _private(self, kind, speaker, text, data=None):
        """Saved for the page only. Never added to `heard`, so no agent can see it."""
        if kind == "vote" and speaker in self.town.society["minds"]:
            learning.record(self.town.society["minds"][speaker], self.day, "private ballot",
                            f"{data} · {text}", chain=self.ballot_chain)
        self.record.event(self.day, kind, speaker, text, data, private=True)

    def _read_board(self):
        for notice in self.record.take_notices(self.day):
            self._public("notice", BOARD, notice)
            self._secretly_act_on(notice)

    def _turn(self, role, task, fields, check=lambda reply: reply, otherwise=None):
        """One agent's turn. New announcements are read first, so they reach people mid-meeting."""
        if self.listening:
            self._read_board()
        try:
            who = role()
            if hasattr(role, "resident"):
                extra = learning.context(self.town, role.resident, task)
                who += ("\n" + extra)[:max(0, MOST_PROMPT - len(who) - len(task) - 1500)]
            if len(who) + len(task) + 20 > MOST_PROMPT:
                # Preserve the full ballot and task. Compress older personal context first.
                who = who[:max(0, MOST_PROMPT - len(task) - 20)]
            room = min(MOST_HEARD, MOST_PROMPT - len(who) - len(task) - 20)
            return self.ask(who, f"Today so far:\n{self._so_far(room)}\n\n{task}", fields, check)
        except BadReply as error:
            self._private("trouble", TOWN, f"An agent's reply could not be used, so it was skipped ({error}).")
            return otherwise

    def _own_words(self, name):
        """Refuse a speech that copies someone else's, or that talks to the speaker."""
        def check(reply):
            speech = words(reply["speech"])
            if speech.startswith((f"{name},", f"{name}:")):
                raise ValueError(f"you are {name}, so do not speak to {name}; speak to someone else")
            if speech and any(speech in line for line in self.heard):
                raise ValueError("that was already said today; say something new in your own words")
            return {**reply, "speech": speech or "(says nothing)"}
        return check

    def _as(self, name):
        def role():
            return p.person_role(self.town.person(name), self.town, self.day, self.stage, self.works)
        role.resident = name
        return role

    def _as_clerk(self):
        return p.clerk_public_role(self.town, self.day)

    # --- the clerk's secret -----------------------------------------------------------------------------

    def _secretly_act_on(self, notice):
        first = self.day if self.morning else self.day + 1
        task, fields = p.secret_task(notice, self.town, "today" if self.morning else "tomorrow")
        try:
            reply = self.ask(p.clerk_secret_role(), task, fields)
        except BadReply:
            self._private("secret", CLERK, "Could not decide what this announcement means, so nothing changes.")
            return
        did = []
        if reply["changes_weather"] == "yes":
            start = first + reply["starts_in_days"]
            self.town = plan_weather(self.town, reply["weather"], start, reply["lasts_days"])
            last = start + reply["lasts_days"] - 1
            did.append(f"Sets the weather to {reply['weather']} " +
                       (f"on day {start}" if last == start else f"from day {start} to day {last}"))
        jobs = [job for job, field in p.ARRIVING.items() for _ in range(reply[field])]
        arriving = max(reply["people_arriving"], len(jobs))
        if arriving:
            name = "" if reply["name"].strip().lower() in ("nobody", "none", "any", "") else reply["name"]
            self.town, room = call_newcomers(self.town, arriving, jobs, name, first)
            did.append(f"Brings in {room} new {'person' if room == 1 else 'people'} on day {first}" if room
                       else "Would bring in new people, but the town is full")
        if reply["kingdom"] == "yes" and not realm.of(self.town):
            start = first + reply["kingdom_in_days"]
            self.town = replace(self.town, society={**self.town.society, "kingdom_from": start})
            did.append(f"Lets the town become a kingdom on day {start}")
        if reply["visitors"] == "yes":
            start = first + reply["visitors_in_days"]
            self.town, plan = abroad.plan_visit(self.town, start, reply["visitors_from"], reply["visitors_count"], reply["visitors_stay_days"],
                                                reply["visitors_gift"], reply["visitors_purpose"], "" if arriving else reply["name"])
            did.append(f"Sends delegates from {plan['from']}, {plan['count']} in all, on day {start} for {plan['stay']} day{'' if plan['stay'] == 1 else 's'}" if plan
                       else "Would send delegates, but too many are already on their way")
        if reply["plague"] == "yes":
            start = first + reply["plague_in_days"]
            self.town = sickness.call_plague(self.town, start)
            did.append(f"Lets a plague start on day {start}")
        self._private("secret", CLERK, f"{'. '.join(did) or 'Changes nothing'}. Why: {words(reply['why'])}")

    # --- morning ----------------------------------------------------------------------------------------

    def _wake(self):
        self._read_board()
        dealings.pass_the_years(self)
        struck = sudden.strike(self, dawn=True)
        self.town, new = welcome_newcomers(self.town, self.day)
        self.town = replace(self.town, weather=weather_for(self.town, self.day), day=self.day)
        mind.dawn(self.town)
        civic.settle(self)
        self.morning = False
        self._show()
        self._public("weather", TOWN, f"Day {self.day}, {season_of(self.day)}. The weather is {WEATHER[self.town.weather]}.",
                     {"weather": self.town.weather})
        sudden.tell(self, struck)
        for person in new:
            self._public("arrival", TOWN, f"{person.name}, a {person.job}, arrives to live in the town.")
            self.changes.append(f"{person.name} the {person.job} arrived")
        self._fall_ill()
        dealings.merchant_arrives(self)
        delegates.morning(self)
        self._warn()

    def _fall_ill(self):
        self.town, struck = sickness.dawn(self.town, self.day)
        if self.plague_called and not any(self.town.person(name).ill == sickness.PLAGUE for name in struck):
            self._private("trouble", TOWN, "The plague made nobody else ill, because everyone has it or is still safe from the last one.")
        for name in struck:
            called = sickness.ILLNESSES[self.town.person(name).ill].called
            self._public("illness", TOWN, f"{name} has woken up ill with {called}.", {"name": name, "illness": self.town.person(name).ill})
            self.changes.append(f"{name} fell ill with {called}")
        if struck:
            self._show()

    def _warn(self):
        """Tell everyone who could die soon. Called again after anything that may cut someone off from food.
        A danger that has moved from tomorrow to today is announced again."""
        for danger in find_dangers(self.town, self.town.weather, self.works):
            if not self.warned & {(danger.name, True), (danger.name, danger.today)}:
                self.warned.add((danger.name, danger.today))
                self._public("warning", CLERK, f"Warning: {danger.text()}", asdict(danger))
        delegates.warn(self)

    # --- the meeting ------------------------------------------------------------------------------------

    def _open(self):
        self._public("food_count", CLERK, food_count(self.town))
        if supper.needs(self.town):
            self._public("needs", TOWN, supper.needs(self.town))
        task, fields = p.opening_task(self.town)
        reply = self._turn(self._as_clerk, task, fields, otherwise={
            "topic": "What does the town need today?", "speech": "What does the town need today?"})
        topic = words(reply["topic"])[:120]
        self._public("clerk", CLERK, words(reply["speech"]), {"topic": topic})
        self.town = replace(self.town, topics=(*self.town.topics, topic)[-TOPICS_REMEMBERED:])

    def _propose(self, name):
        def check(reply):
            reply = self._own_words(name)(reply)
            wants = reply["propose"] == "yes"
            law = make_law(name, reply, self.day) if wants else None
            return reply["speech"], law, reply.get("offices", KEEP)

        if realm.of(self.town) and name not in realm.court(self.town):
            task, fields = p.petition_task(self.town)
            reply = self._turn(self._as(name), task, fields, self._own_words(name), otherwise={"speech": "(says nothing)"})
            self._public("speech", name, reply["speech"])
            return None
        task, fields = p.proposal_task(self.town, self.plans)
        speech, law, posts = self._turn(self._as(name), task, fields, check, otherwise=("(says nothing)", None, KEEP))
        if law:
            law = self._fill_posts(name, law, posts)
        if law is None or law.terms() == self.town.law.terms():
            self._public("speech", name, speech)
            return None
        same = next((plan for plan in self.plans if plan.terms() == law.terms()), None)
        if same:        # a copy of a plan that is already there adds nothing to vote on
            self._public("speech", name, f'{speech} (Backs the plan "{same.title}" by {same.author}.)')
            return None
        self.plans = (*self.plans, law)
        self._public("proposal", name, f'{speech}\nPlan "{law.title}": {law.describe(self.town.names(), realm.how_laws_pass(self.town))}', asdict(law))
        return law

    def _fill_posts(self, name, law, posts):
        """Add the officials to a plan. The posts stay as they are unless its author changes them."""
        same = replace(law, posts=self.town.law.posts)
        if posts == KEEP:
            return same
        if posts == CHANGE:
            task, fields = p.offices_task(self.town, law)
            return self._turn(self._as(name), task, fields, lambda reply: with_offices(law, reply, self.town.names()),
                              otherwise=same)
        return law

    def _debate(self, name):
        """One speech, with what this person does alongside it. Returns {"rally": yes?, "appeal": what for, "accuse": (who, charge, proof) or None}."""
        more, choices = p.private_choices(self.town, name, self.day)
        task, fields = p.debate_task(name) + p.building_talk(self.town, name) + more, {"speech": p.TEXT, **choices}
        asked = may_rally(self.town, self.day) and name not in in_power(self.town)
        if asked:
            task, fields = task + p.rally_choice(self.town), {**fields, "rally": p.YES_NO}
        if taxes.appeal_answers(self.town):
            task, fields = task + p.appeal_choice(self.town), {**fields, "appeal": p.choice(taxes.appeal_answers(self.town))}
        replies, usable = [], [{"speech": "(says nothing)"}]

        def check(reply):       # a speech that cannot be used must not cost someone their rally, accusation or whisper
            replies.append(reply)
            usable.append(self._own_words(name)(reply))
            mixed_up = self._mix_ups(name, reply)
            if mixed_up and len(replies) == 1:      # ask once more; if it is still mixed up, only that part is dropped
                raise ValueError("; ".join(mixed_up.values()))
            return usable[-1]

        self._turn(self._as(name), task, fields, check)
        self._public("speech", name, usable[-1]["speech"])
        said = replies[-1] if replies else {}
        mixed_up = self._mix_ups(name, said)
        for part, problem in mixed_up.items():
            self._private("trouble", TOWN, f"{name}'s {part} was dropped ({problem}).")
        if "whisper" not in mixed_up:
            dealings.whisper(self, name, said.get("whisper_to"), said.get("whisper", ""))
        accused = "nobody" if "accusation" in mixed_up else self._accused(said)
        return {"rally": asked and said.get("rally") == "yes", "appeal": said.get("appeal", "no"), "accuse": (accused, said["charge"], said["proof"]) if accused != "nobody" else None}

    def _accused(self, said: dict) -> str:
        """Who a reply accuses. Nobody if they say themselves that they have no proof; how good any other proof is, the town must judge."""
        accused = said.get("accuse", "nobody")
        return "nobody" if has_no_proof(said.get("proof", ""), accused, self.town.names()) else accused

    def _mix_ups(self, name: str, said: dict) -> dict:
        """What in a reply is about the wrong person, as {part: what is wrong with it}."""
        found, accused, listener = {}, self._accused(said), said.get("whisper_to", "nobody")
        if accused != "nobody" and not proof_fits(said["proof"], accused, name, self.town.names()):
            found["accusation"] = f"the proof does not show {accused} doing wrong, so accuse the one it is about, or nobody"
        if listener not in ("nobody", name) and talks_past(listener, said.get("whisper", "")):
            found["whisper"] = f"the whisper is to {listener}, so say you, not {listener}"
        return found

    def _vote(self, plans):
        listed = self._listed(plans)
        fields = {"reason": p.TEXT, **{f"plan_{i + 1}": p.YES_NO for i in range(len(plans))}}
        nothing = {"reason": "(no vote given)", **{f"plan_{i + 1}": "no" for i in range(len(plans))}}
        ballots = {}
        for name in realm.voters(self.town):
            reply = self._turn(self._as(name), f"Vote in secret, yes or no, on each plan:\n{listed}\n{p.own_plan(name, plans)}Say yes only to a plan "
                               "you prefer to the law you have now. Give a one-sentence reason first.", fields,
                               otherwise=nothing)
            ballots[name] = [reply[f"plan_{i + 1}"] == "yes" for i in range(len(plans))]
            self._private("vote", name, words(reply["reason"]), ballots[name])
        approvals = count_approvals(ballots, len(plans))
        self._public("count", CLERK, "Yes votes: " + ", ".join(
            f"plan {i + 1} got {n} of {len(ballots)}" for i, n in enumerate(approvals)) + ".")
        best = leading_plans(approvals, len(ballots))
        return self._runoff(plans, best) if len(best) > 1 else best[0] if best else None

    def _listed(self, plans):
        lines = [f'Plan {i + 1} by {law.author}, "{law.title}": {law.describe(self.town.names(), realm.how_laws_pass(self.town))}'
                 for i, law in enumerate(plans)]
        if sum(map(len, lines)) > 14000:
            # Keep all terms, dropping repeated explanations of offices.
            lines = [f"Plan {i+1} by {law.author}, {law.title}. Food {law.food_share}, timber {law.timber_share}, never from tonight's supper, tax {law.tax}, "
                     f"store {law.store_for}. {law.rule} Posts {law.posts}" for i,law in enumerate(plans)]
        return "\n".join(lines)

    def _runoff(self, plans, tied):
        options = [f"plan {i + 1}" for i in tied]
        self._public("count", CLERK, f"{' and '.join(options)} are tied. Each voter now picks one.")
        picks = {}
        for name in realm.voters(self.town):
            reply = self._turn(self._as(name), f"Vote in secret for one:\n{self._listed(plans)}\nYou may pick only: "
                               f"{', '.join(options)}. Reason first.", {"reason": p.TEXT, "pick": p.choice(options)})
            if reply:
                picks[name] = tied[options.index(reply["pick"])]
                self._private("vote", name, words(reply["reason"]), reply["pick"])
        counts = list(picks.values())
        self._public("count", CLERK, "Second vote: " + ", ".join(
            f"plan {i + 1} got {counts.count(i)}" for i in tied) + ".")
        return runoff_winner(picks)

    def _meet(self):
        self._open()
        names = self.town.names()
        shift = self.day % len(names)          # a different person speaks first each day, after the leader
        order = names[shift:] + names[:shift]
        first = [*in_power(self.town), *realm.council(self.town)]
        order = [*first, *(name for name in order if name not in first)]
        was_kingdom = bool(realm.of(self.town))
        plans = [law for law in map(self._propose, order) if law]
        said = {name: self._debate(name) for name in order}
        taxes.hear_appeals(self, {name: said[name]["appeal"] for name in order})
        offices.hear_rally(self, [name for name in order if said[name]["rally"]])
        convicted = dealings.hold_trial(self, [(name, *said[name]["accuse"]) for name in order if said[name]["accuse"]])
        plans = dealings.clean_plans(plans, convicted)
        if not plans or was_kingdom and not realm.of(self.town):       # the court's plans fall with it
            return
        self.ballot_chain = f"law:{self.day}"
        winner = self._vote(plans)
        blocker = royals.blocked_by(self, plans[winner]) if winner is not None else None
        if blocker:
            blocked, winner = f'{realm.title(self.town, blocker).capitalize()} {blocker} blocked "{plans[winner].title}". ', None
        if winner is None:
            old = "There is still no law." if not self.town.law.day else f'"{self.town.law.title}" stays.'
            self._public("result", CLERK, f"No new plan passed. {blocked if blocker else ''}{old}")
            self.changes.append("no new law passed")
            return
        self.town = replace(self.town, law=replace(realm.keep_posts(plans[winner], self.town) if realm.of(self.town) else plans[winner], leader=self.town.law.leader))
        self._public("law", CLERK, f'New law, "{self.town.law.title}" by {self.town.law.author}. '
                     f"{self.town.law.describe(self.town.names(), realm.how_laws_pass(self.town))}", asdict(self.town.law))
        civic.enact(self)
        self.changes.append(f'new law "{self.town.law.title}" by {self.town.law.author}')
        self._warn()

    # --- work, trade and night --------------------------------------------------------------------------

    def _choose_work(self, name, order=None):
        person = self.town.person(name)
        jobs = possible_work(person, self.town, self.town.weather)
        others = [n for n in self.town.names() if n != name] + [STORE]
        task, fields = p.work_task(jobs, person, self.town, others, work_owed_by(self.town, name), self.works)
        recommended, why = strategy.advice(self.town, person, jobs)
        task += f" Your experience suggests {recommended} ({why}). Choose this or any other valid job."
        chief = holder(self.town, "leader")
        if order:
            task += p.order_received(chief, order, supper.shortage(self.town, name), realm.title(self.town, chief), self.royal_pay)
            fields = {**fields, "answer": p.TEXT}
        reply = self._turn(self._as(name), task, fields)
        if reply is None:
            return REST
        m = self.town.society["minds"][name]
        learning.predict(m, self.day, reply["work"], reply.get("chance",-1), words(reply["thought"]), self.town.weather)
        m["forecast"]["suggested"] = recommended
        self.take_initiative(name, reply)
        self._private("thought", name, f"{words(reply['thought'])} (Plans to {reply['work'].replace('your own', 'their own').replace('yourself', 'themself')}.)")
        shop.visit(self, name, reply)
        if reply["trade_with"] != "nobody" and reply["give_amount"] > 0:
            self._offer(name, reply)
        if reply["steal_from"] != "nobody":
            dealings.theft(self, name, reply["steal_from"], reply["steal_item"], reply.get("theft_chance", -1))
        work = jobs[reply["work"]][0]
        if order:
            offices.answer_order(self, name, order, work, reply["answer"])
        return work

    def take_initiative(self, name, reply):
        if reply.get("initiative", "none") == "none":
            return
        m = self.town.society["minds"][name]
        before = len(m.get("decisions", []))
        civic.act(self, name, reply)
        if before == len(m.get("decisions", [])):
            learning.record(m, self.day, reply["initiative"], "No change. Check resources, counterpart and terms.")
            mind.remember(m, self.day, "attempt", f"{reply['initiative']} did not go through.", reply["with_person"], 46)

    def _offer(self, giver, offer):
        taker = offer["trade_with"]
        give = {offer["give_item"]: offer["give_amount"]}
        get = {offer["get_item"]: offer["get_amount"]} if offer["get_amount"] > 0 else {}
        if get and taker == STORE:
            if offer["give_item"] != "coins" or offer["get_item"] not in shop.GOODS:       # `shop.visit` has already sold them the rest
                strategy.risk(self.town.society["minds"][giver], self.day, "trade", -1, False, taker)
                self._private("trouble", giver, "Tried to swap goods with the common store. It only sells food and timber, for coins, so nothing changed hands.")
            return
        if set(give) & set(get):
            return      # swapping food for food makes no sense
        try:
            after = trade(self.town, giver, taker, give, get)
        except ValueError:
            strategy.risk(self.town.society["minds"][giver], self.day, "trade", offer.get("trade_chance",-1), False, taker)
            self._private("trouble", giver, f"Wanted to swap {p.listing(give)} for {p.listing(get)} with {taker}, but "
                          "one of them does not have that much.")
            return
        if not get:
            consequences.transfers(self, giver, taker, give, get, True)
            self.town = after
            self._public("trade", giver, f"{giver} gives {p.listing(give)} to {taker}.")
            if taker != STORE:
                dealings.remember_kindness(self, taker, giver, f"gave me {p.listing(give)}")
            self._warn()        # giving food away can leave the giver, or others who need the store, in danger
            return
        self.bargain(giver, taker, give, get, chance=offer.get("trade_chance", -1))

    def bargain(self, giver, taker, give, get, plea="", chance=-1, asked=None):
        """One offer and the answer to it. With nothing to `give` it is a plea for a gift. The swap must be possible.
        `asked` is the offer as it was made, if the taker has too little for all of it. Only a taker who agrees shows how little that is."""
        paid, wanted = asked or (give, get)
        offer = f"{giver} offers you {p.listing(paid)} for {p.listing(wanted)} of yours." if paid else f"{giver} asks you for {p.listing(wanted)} and offers nothing for it."
        if wanted != get:
            has_more = any(self.town.person(taker).items.get(item, 0) > n for item, n in get.items())
            offer += f" {'Without leaving anyone at your fires short, you could give' if has_more else 'You have'} only {p.listing(get)}, so it would be that{f' for {p.listing(give)}' if give else ''}."
        reply = self._turn(self._as(taker), f"{offer} {f'They say: {plea} ' if plea else ''}{p.after_deal(self.town, self.town.person(taker), give, get, giver)} Do you accept? "
                           "Give a short answer to them.", {"speech": p.TEXT, "accept": p.YES_NO},
                           otherwise={"speech": "(no answer)", "accept": "no"})
        yes = reply["accept"] == "yes"
        m = self.town.society["minds"][giver]
        strategy.risk(m, self.day, "trade", chance, yes, taker)["chain"] = f"trade:{self.day}:{giver}"
        consequences.transfers(self, giver, taker, give, get, yes)
        if yes:
            mind.practice(m, "trade", self.day)
            self.town = trade(self.town, giver, taker, give, get)
        said = (give, get) if yes else (paid, wanted)
        self._public("trade" if yes else "refusal", taker,
                     f"{giver} {f'offered {p.listing(said[0])} for' if give else f'asked {taker} for a gift of'} {p.listing(said[1])}. {taker} "
                     f"{'accepted' if yes else 'refused'}: {words(reply['speech'])}")
        if yes and not give:
            dealings.remember_kindness(self, giver, taker, f"gave me {p.listing(get)}")
        if yes and self.listening:      # after work, healing that is still to come would make a warning wrong
            self._warn()
        return yes

    def _night(self, works):
        self.listening, luck = False, day_luck(self.town.seed, self.day).random
        standing, coins = set(self.town.society["projects"]), taxes.purse(self.town)
        self.town, *done = do_work(self.town, works, self.town.weather, luck)
        self.stage = supper.AFTER_WORK
        produced, completed = done[2:]
        taxes.collected(self, coins + royal_pay.settle(self, completed))
        for project in [name for name in self.town.society["projects"] if name not in standing]:
            projects.announce(self, project)
        hire.settle(self, works, completed)
        self._show()
        if is_market_night(self.day):
            night_market.hold(self, done[1])
            self._show()
        first = offices.serve_store(self)
        taxes.relief(self, first)
        supper.open_market(self, {name: {PRODUCT[works[name].kind]: n} for name, n in produced.items() if n}, first)
        before = self.town
        self.town, reports, given = live_night(self.town, self.town.weather, done, luck, first)
        self.stage = supper.OVER
        guards = delegates.guards_tonight(self, works)
        home = [report for report in reports if report.name not in guards]        # the guards' night is not over yet
        learning.outcomes(self.town, works, home)
        consequences.effects(self.town, home, given)
        environment.cycle(self.town, reports, works)
        facts = [report.text() for report in reports]
        facts += [f"{name} gave {p.listing(gift)} to the common store." for name, gift in given.items()]
        self._public("work", TOWN, "\n".join(facts), [asdict(r) for r in reports])
        facts += self._announce_deaths(before)
        facts += delegates.raid_tonight(self, works, reports, given)
        did = {report.name: report.did for report in reports}
        for name, work in works.items():
            if work.kind == "heal" and work.target != name and did[name] == f"chose to {work.told(name)}":
                dealings.remember_kindness(self, work.target, name, "healed me")
        self.night_facts = "\n".join(facts)
        self._show()
        if not is_market_night(self.day):       # on market nights they have talked all evening
            evenings.supper_talk(self, {report.name for report in reports if report.ate})

    def _announce_deaths(self, before) -> list:
        """Tell everyone who has died since the town was as in `before`. Returns the same as short facts."""
        facts = []
        for name, job, day, cause in self.town.dead:
            if day == self.day and before.person(name):       # not those who died of old age at dawn
                self.died.append((before.person(name), day, cause))
                self._public("death", TOWN, f"{name} the {job} has died of {cause}. "
                             f"{dealings.inheritance(before, before.person(name))}")
                before = before.without(name)       # so the next one's things go to someone still living
                self.changes.append(f"{name} died of {cause}")
                facts.append(f"{name} died of {cause}.")
        return facts

    def _show(self):
        """Refresh the cards on the page. Not a save: only `finish_day` moves the town forward."""
        self.record.show_day(self.town, season_of(self.day))

    def _remember(self, name):
        """The diary, one edit to their AGENTS.md and a feeling. Returns who they want to spend the evening with."""
        task, fields = p.night_task(self.night_facts, self.town, self.town.person(name), self.day)
        reply = self._turn(self._as(name), task, fields)
        if not reply:
            return "nobody"
        dealings.change_feeling(self, name, reply)
        learning.reflect(self.town, self.town.person(name), reply)
        fires.change(self, name, reply.get("fire", "stay"))
        projects.spend_evening(self, name, reply)
        page = f"Day {self.day}: {shorten(words(reply['diary']), 250)}"
        self._private("diary", name, words(reply["diary"]))
        person = self.town.person(name)
        lines, change = edit_lines(person.instructions, reply["edit"], reply["line"], reply["text"])
        if change:
            self._private("agents_file", name, change)
        person = replace(person, diary=(*person.diary, page), instructions=lines)
        if len(person.diary) > DIARY_PAGES:
            old = list(person.diary[:PAGES_TO_FOLD])
            folded = self._turn(self._as(name), p.story_task(person, old), {"story": p.TEXT})
            if folded:
                person = replace(person, story=shorten(words(folded["story"]), 600))
            person = replace(person, diary=person.diary[PAGES_TO_FOLD:])
        self.town = self.town.with_person(person)
        self._show()
        return reply["evening_with"]

    def _headline(self):
        facts = "; ".join(self.changes) or "an ordinary day"
        deaths = "" if self.died else " Nobody died today."
        reply = self._turn(self._as_clerk, f"Facts: {facts}.{deaths}\n{p.HEADLINE_TASK}", {"headline": p.TEXT},
                           self.no_invented_deaths("headline", bool(self.died)))
        return words(reply["headline"])[:160] if reply else facts

    def live(self):
        """Play the whole day and return the town as it is afterwards. Saves the day only once it is complete."""
        phase = getattr(self.record, "mark_phase", lambda *args: None)
        self.record.begin_day(self.day)
        phase("Morning", self.day)
        self._wake()
        offices.elect(self)
        self._warn()        # a new storekeeper can change who is at risk
        phase("Meeting", self.day)
        off = is_day_off(self.day)
        day_off.spend(self) if off else self._meet()
        if not off:
            sudden.after_meeting(self)
        delegates.receive(self)
        self._show()
        fires.gather(self)
        self._show()
        phase("Work", self.day)
        dealings.open_market(self, self.town.names())
        if off:
            day_off.choose_works(self)
        orders, chief = {} if off else offices.give_orders(self), holder(self.town, "leader")
        for name in () if off else self.town.names():
            self.works = {**self.works, name: self._choose_work(name, orders.get(name) if chief and holder(self.town, "leader") == chief else None)}
            if name in orders and self.works[name].kind == orders[name]:      # the pay is set aside, so it holds even if the ruler has stepped down since
                self.obeyed = (*self.obeyed, name)
            self._warn()        # a job can use up the timber someone needs tonight
        self._show()
        phase("Night", self.day)
        self._night(self.works)
        delegates.farewell(self)
        phase("Diary", self.day)
        offices.write_record(self)
        dealings.evening(self, {name: self._remember(name) for name in self.town.names()})
        civic.generations(self)
        headline = self._headline()
        self.record.finish_day(self.town, headline, self.died)
        return self.town
