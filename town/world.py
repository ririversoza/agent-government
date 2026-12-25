"""What the town is: its people, its things, its law, and how votes are counted.

Everything here is frozen data. Changes return a new copy, so a day can be thrown away and replayed.
"""
from collections import Counter
from dataclasses import asdict, dataclass, field, fields, replace
from random import Random

ITEMS = ("food", "timber", "herbs", "tools", "coins")
FULL_HEALTH = 10
FOOD_NEEDED_PER_DAY = 2
COOKING_TIMBER = 2           # burned to cook one adult's meal; without it they cannot eat
MAX_SHARE = 3
MAX_TAX = 2             # coins from one day's wage
UNTAXED = 4             # everyone keeps this many coins first: the price of a supper and its fuel
MAX_FIELDS = 3
SMALLEST_TOWN = 3
MOST_PEOPLE = 40             # a limit of the model, not of the town: more would not fit in one prompt
WAGE, STORE_PRICE = 2, 1     # coins for a day of work, and for one food or timber from the common store
ARRIVE_AGED = (20, 45)
DAYS_PER_YEAR = 10          # of life: people grow a year older every 10 days (page/app.js has it too)
ADULT = 18                  # in years of life
STORE = "Common store"
ELECTION_EVERY = 30         # days 30, 60, 90... fixed, so nobody in power can put one off
DAY_OFF_EVERY = 7           # days 7, 14, 21...
MOST_STAKE = 10         # coins each in one game of dice, so that a single roll ruins nobody
MARKET_EVERY = 3            # evenings 3, 6, 9...
POSTS = {                   # besides the elected leader, whom no law can name or remove
    "storekeeper": "decide who may buy food first when the common store is short, and trade for it with the merchant",
    "secretary": "write the official town record that everyone reads",
}
MAJORITY = "To change the law, more than half of the town must say yes."
STORE_RULES = {
    "anyone": "anyone may buy from the common store",
    "givers": "only people who have given to the common store may buy from it",
}


@dataclass(frozen=True)
class Person:
    name: str
    job: str
    instructions: tuple      # the lines of this person's own AGENTS.md
    items: dict
    start_items: dict = field(default_factory=dict)
    health: int = FULL_HEALTH
    shelter: bool = False
    given: int = 0
    arrived: int = 0
    diary: tuple = ()
    story: str = ""
    start_age: int = 25      # how old they were on the day they arrived
    partner: str = ""        # who they share a home with
    ties: dict = field(default_factory=dict)     # {name: (feeling from -5 to 5, why)}
    notes: tuple = ()        # whispers and other things only this person knows
    thefts: int = 0          # the truth, for the page. No agent is told
    ill: str = ""            # fever or plague; see sickness.py
    ill_nights: int = 0      # how many more nights it lasts
    plague_safe_until: int = 0

    def age(self, day: int) -> int:
        return self.start_age + (day - self.arrived) // DAYS_PER_YEAR


@dataclass(frozen=True)
class Child:
    name: str
    born: int
    parents: tuple
    job: str                 # what they will do when they grow up

    def age(self, day: int) -> int:
        return (day - self.born) // DAYS_PER_YEAR


@dataclass(frozen=True)
class Law:
    author: str
    title: str
    leader: str | None = None        # elected, and kept when the law changes. Never part of a plan
    food_share: int = 0
    timber_share: int = 0
    tax: int = 1                    # coins of each day's wage. Even a town without laws has this one
    store_for: str = "anyone"
    rule: str = ""
    day: int = 0
    posts: dict = field(default_factory=dict)    # {"secretary": (name, title the agents gave it), ...}

    def terms(self) -> tuple:
        """What the law does, ignoring its name and author."""
        return (self.food_share, self.timber_share, self.tax, self.store_for, self.rule,
                {post: held[0] for post, held in self.posts.items()})

    def describe(self, alive: list, how: str | None = None) -> str:
        """The law in words. `alive` names the living, so nobody dead is said to hold a post. `how` says who can change it, if that is not everyone."""
        held = [f"{name} is {title} and may {what.removeprefix('may ')}" if name in alive else f"The post of {title} is empty"
                for post, what in POSTS.items() if post in self.posts for name, title in [self.posts[post]]]
        offices = f" {'. '.join(held)}." if held else ""
        extra = f' Promise: "{self.rule}"' if self.rule else ""
        share = (f"Each person gives up to {self.food_share} food and {self.timber_share} timber a day to the common store, but only from what they have left after setting aside tonight's supper and its timber."
                 if self.food_share or self.timber_share else "Nobody has to give food or timber.")
        return (f"{how or MAJORITY} {share} The tax is {self.tax} of the {WAGE} coins from a day's work, but it never leaves anyone with fewer than {UNTAXED} coins. {STORE_RULES[self.store_for].capitalize()}.{offices}{extra}")


NO_LAW = Law("nobody", "No law yet")


@dataclass(frozen=True)
class Town:
    people: tuple
    store: dict = field(default_factory=lambda: dict.fromkeys(ITEMS, 0))
    day: int = 0
    law: Law = NO_LAW
    fields: int = 0
    weather: str = "clear"
    planned: tuple = ()      # ((day, weather), ...) chosen by the clerk. Townspeople must never be told.
    coming: tuple = ()       # ((day, job, name), ...) newcomers called by the clerk. Also secret.
    plagues: tuple = ()      # days a plague will strike, called by the clerk. Also secret.
    last_plague: int = 0     # the day one last began
    dead: tuple = ()         # ((name, job, day, cause), ...)
    topics: tuple = ()
    newcomers: int = 0
    chronicle: str = ""      # the official town record, in the secretary's words
    chronicle_by: str = ""
    chronicle_day: int = 0
    kept_on: int = 0         # the last day the town voted to keep the leader
    food_made: int | None = None     # by yesterday's work, if known
    children: tuple = ()
    lineage: dict = field(default_factory=dict)      # {name: their parents}, kept for ever
    evenings: dict = field(default_factory=dict)     # {"A|B": evenings they chose each other}
    gone: tuple = ()         # ((name, day), ...) banished
    tried: dict = field(default_factory=dict)        # {name: day of their last trial}
    last_theft: int | None = None    # the day something last went missing
    voted_on: int = 0        # the last election day that is over
    seed: int = 1
    society: dict = field(default_factory=dict)  # private day copy, committed with the town

    def names(self) -> list:
        return [p.name for p in self.people]

    def person(self, name):
        return next((p for p in self.people if p.name == name), None)

    def without(self, name: str) -> "Town":
        return replace(self, people=tuple(p for p in self.people if p.name != name))

    def with_person(self, changed):
        return replace(self, people=tuple(changed if p.name == changed.name else p for p in self.people))


def add_items(items: dict, extra: dict) -> dict:
    total = {k: items.get(k, 0) + extra.get(k, 0) for k in {**items, **extra}}
    if min(total.values(), default=0) < 0:
        raise ValueError(f"nobody can own less than nothing: {total}")
    return total


def is_day_off(day: int) -> bool:
    return day % DAY_OFF_EVERY == 0


def is_market_night(day: int) -> bool:
    return day % MARKET_EVERY == 0


def listing(items: dict) -> str:
    return ", ".join(in_coins(n) if item == "coins" else f"{n} {item}" for item, n in items.items() if n) or "nothing"


def in_coins(n: int) -> str:
    return "1 coin" if n == 1 else f"{n} coins"


def heir(town: Town, person: Person) -> str:
    """Who gets a dead person's things: whoever shares their home, then their grown children, then everyone."""
    family = [person.partner, *(p.name for p in town.people if person.name in town.lineage.get(p.name, ()))]
    return next((name for name in family if name != person.name and name in town.names()), STORE)


def bury(town: Town, person: Person, cause: str) -> Town:
    person = town.person(person.name) or person      # as they are now: they may just have inherited from someone else
    town = replace(town, people=tuple(p for p in town.people if p.name != person.name),
                   dead=(*town.dead, (person.name, person.job, town.day, cause)))
    to = heir(town, person)
    if to == STORE:
        return replace(town, store=add_items(town.store, person.items))
    other = town.person(to)
    return town.with_person(replace(other, items=add_items(other.items, person.items)))


def age_on_arrival(seed: int, name: str) -> int:
    """Spread out, and always the same for the same person, so an old town file loads the same way every time."""
    return Random(f"{seed}-{name}-age").randint(*ARRIVE_AGED)


def tidy(text) -> str:
    """One line, with no double quotes, so nothing an agent wrote can end its own quotation and pass for a fact."""
    return " ".join(str(text).replace('"', "'").split())


def shorten(text: str, longest: int) -> str:
    """Never more than `longest` characters, and never cut off in the middle of a sentence if one ends in the second half."""
    if len(text) <= longest:
        return text
    kept = text[:longest]
    ends = [i for i, c in enumerate(kept) if c in ".!?" and (text[i + 1] in " \"'”’" if i + 1 < len(text) else True)]
    if ends and ends[-1] >= longest // 2:
        return kept[:ends[-1] + 1]
    return kept[:longest - 1].rsplit(" ", 1)[0].rstrip(" ,;:") + "…"


def make_law(author: str, reply: dict, day: int) -> Law:
    """Turn an agent's proposal into a law, or raise ValueError saying what is wrong."""
    title, rule = (tidy(reply.get(key, "")) for key in ("title", "rule"))
    store_for = reply.get("store_for")
    if not title:
        raise ValueError("the plan needs a title")
    if store_for not in STORE_RULES:
        raise ValueError("store_for is not one of the choices")
    for key in ("food_share", "timber_share"):
        if type(reply.get(key)) is not int or not 0 <= reply[key] <= MAX_SHARE:
            raise ValueError(f"{key} must be a whole number from 0 to {MAX_SHARE}")
    tax = reply.get("tax", 1)
    if type(tax) is not int or not 0 <= tax <= MAX_TAX:
        raise ValueError(f"tax must be a whole number from 0 to {MAX_TAX}")
    return Law(author, title[:60], tax=tax, food_share=reply["food_share"], timber_share=reply["timber_share"], store_for=store_for,
               rule="" if rule.lower() in ("none", "no", "") else rule[:200], day=day)


def count_approvals(ballots: dict, plan_count: int) -> list:
    for voter, answers in ballots.items():
        if len(answers) != plan_count:
            raise ValueError(f"{voter} did not vote on every plan")
    return [sum(1 for answers in ballots.values() if answers[i]) for i in range(plan_count)]


def leading_plans(approvals: list, voters: int) -> list:
    """Plans with enough yes votes that share the top score. Two or more means a tie."""
    needed = voters // 2 + 1
    top = max(approvals, default=0)
    return [i for i, yes in enumerate(approvals) if yes == top] if voters and top >= needed else []


def runoff_winner(picks: dict) -> int | None:
    if not picks:
        return None
    plan, votes = Counter(picks.values()).most_common(1)[0]
    return plan if votes * 2 > len(picks) else None


def town_to_dict(town: Town) -> dict:
    return asdict(town)


def _age_for_old_file(data: dict, person: dict) -> int:
    """Files from before people aged: everyone is a young adult on the day the file is first opened, not suddenly old."""
    return age_on_arrival(data.get("seed", 1), person["name"]) - (data.get("day", 0) - person.get("arrived", 0)) // DAYS_PER_YEAR


def _known(cls, data: dict) -> dict:
    names = {f.name for f in fields(cls)}
    return {k: v for k, v in data.items() if k in names}


OLD_JOBS = {"healer": "doctor"}      # jobs that have been renamed since some towns were saved


def with_new_jobs(data: dict) -> dict:
    """A saved town, or one saved day of it, with today's names for the jobs. What people said is left alone."""
    def new(job):
        return OLD_JOBS.get(job, job)
    lists = {key: [{**one, "job": new(one["job"])} for one in data[key]] for key in ("people", "children") if key in data}
    rows = {key: [[row[0], new(row[1]), *row[2:]] for row in data[key]] for key in ("dead", "coming") if key in data}
    return {**data, **lists, **rows}


def town_from_dict(data: dict) -> Town:
    data = with_new_jobs(data)
    people = tuple(Person(**{"start_age": _age_for_old_file(data, p), **_known(Person, p),
                       "diary": tuple(p.get("diary", ())),
                       "instructions": tuple(p["instructions"]), "notes": tuple(p.get("notes", ())),
                       "ties": {name: tuple(tie) for name, tie in p.get("ties", {}).items()}}) for p in data["people"])
    children = tuple(Child(**{**_known(Child, c), "parents": tuple(c["parents"])}) for c in data.get("children", ()))
    lineage = {name: tuple(parents) for name, parents in data.get("lineage", {}).items()}
    pairs = {key: tuple(tuple(x) if isinstance(x, list) else x for x in data.get(key, ()))
             for key in ("planned", "coming", "dead", "topics", "gone", "plagues")}
    law = _known(Law, data["law"])       # councils and other ways to decide are from older versions, and are dropped
    law = Law(**{**law, "posts": {post: tuple(held) for post, held in law.get("posts", {}).items() if post in POSTS}})
    return Town(**{**_known(Town, data), **pairs, "people": people, "law": law, "children": children,
                   "lineage": lineage})
