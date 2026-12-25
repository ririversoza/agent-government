"""The first townspeople, and the newcomers who arrive when someone dies."""
from dataclasses import replace

from town import abroad
from town.agents_file import folder_name
from town.character import FIRST_WORDS
from town.weather import day_luck
from town.world import ITEMS, MOST_PEOPLE, SMALLEST_TOWN, STORE, Person, Town, add_items, age_on_arrival

LARGEST_TOWN = 24            # newcomers stop here; children of the town do not
RESERVED = ("Clerk", "Notice board", "Town", "nobody")
NAMES = ("Bram", "Isolde", "Corin", "Maren", "Alder", "Petra", "Joss", "Linnea", "Rufus", "Sable", "Edda", "Hollis",
         "Nim", "Greta", "Tobiah", "Yarrow", "Quill", "Dagny", "Fenn", "Oriel",
         "Cassia", "Leif", "Maud", "Piers", "Saskia", "Orrin", "Thora", "Wilf", "Ines", "Cormac", "Della", "Ansel",
         "Birgit", "Silas", "Ottilie", "Roan", "Elke", "Jory", "Vesna", "Tavish")
NATURES = tuple(FIRST_WORDS)
WANTS = ("to be respected and never go hungry again", "to own more than anyone else",
         "a fair town where rules apply to everyone", "to be left alone with as few rules as possible",
         "to lead, because the last town was led badly", "friends I can rely on")
JOB_ITEMS = {
    "farmer": {"food": 10, "timber": 4, "coins": 2, "tools": 1},
    "builder": {"timber": 8, "food": 4, "coins": 4, "tools": 1},
    "doctor": {"herbs": 6, "food": 4, "timber": 4, "coins": 3},
    "hunter": {"food": 8, "timber": 4, "coins": 2},
}

GROWN_UP_ITEMS = {"food": 6, "timber": 4}         # no coins: those only come from work


def _person(name, job, nature, wants, items, day=0, age=None, seed=1):
    full = add_items(dict.fromkeys(ITEMS, 0), items)
    lines = (f"I am {nature}.", f"I want {wants}.")
    return Person(name, job, lines, full, start_items=full, arrived=day,
                  start_age=age or age_on_arrival(seed, name))


def starting_town(seed: int = 1, people: int = SMALLEST_TOWN) -> Town:
    """The first three people are always the same. Any others are made up, as newcomers are. The seed decides the weather and all other luck."""
    town = Town(seed=seed, people=(
        _person("Tamsin", "farmer", "blunt, proud of hard work, slow to trust",
                "to keep control of the food I grow and get tools and timber in return",
                {"food": 12, "timber": 4, "coins": 2, "tools": 1}, seed=seed),
        _person("Odo", "builder", "ambitious, charming, likes being in charge",
                "to eat without farming, and to have a real say because everyone needs shelter",
                {"timber": 10, "food": 6, "coins": 6, "tools": 2}, seed=seed),
        _person("Wren", "doctor", "watchful, fair, stubborn about protecting the weak",
                "nobody to go hungry, and no one person to hold all the power",
                {"herbs": 8, "food": 6, "timber": 4, "coins": 3}, seed=seed),
    ))
    luck = day_luck(seed, 0)
    while len(town.people) < people:
        town, _ = _arrive(town, 0, "", "", luck)
    return town


def call_newcomers(town: Town, count: int, jobs, name: str, day: int) -> tuple:
    """The clerk's hidden choice to bring people in. Anyone beyond the listed `jobs` does what the town lacks most. Returns (town, how many there was room for)."""
    room = min(LARGEST_TOWN, MOST_PEOPLE - len(town.children)) - len(town.people) - len(town.coming)
    count = max(0, min(count, room))
    clean = " ".join("".join(c for c in name if c.isalpha() or c in " '-").split())[:20]
    jobs = [job for job in jobs if job in JOB_ITEMS][:count]
    jobs += [""] * (count - len(jobs))
    wanted = tuple((day, job, clean if i == 0 else "") for i, job in enumerate(jobs))
    return replace(town, coming=(*town.coming, *wanted)), count


def free_name(town: Town, wished: str = "") -> tuple:
    """A name nobody has had before, so the living and the dead are never mixed up. Returns (name, next number)."""
    used = {folder_name(n).lower() for n in (STORE, *RESERVED, *town.names(), *(d[0] for d in town.dead), *(g[0] for g in town.gone),
                                       *town.lineage, *abroad.names_met(town))}
    if wished and folder_name(wished).lower() not in used:
        return wished, town.newcomers
    number = town.newcomers
    while True:
        turn, index = divmod(number, len(NAMES))
        name = NAMES[index] + (f" {turn + 1}" if turn else "")
        number += 1
        if folder_name(name).lower() not in used:
            return name, number


def _arrive(town: Town, day: int, job: str, wished: str, luck) -> tuple:
    name, number = free_name(town, wished)
    have = [p.job for p in town.people]
    job = job or min(JOB_ITEMS, key=have.count)
    person = _person(name, job, luck.choice(NATURES), luck.choice(WANTS), JOB_ITEMS[job], day, seed=town.seed)
    return replace(town, people=(*town.people, person), newcomers=number), person


def join_as_adult(town: Town, child, day: int) -> Town:
    """A child of the town who has grown up. They are nobody's guest, so the limit on newcomers does not apply."""
    luck = day_luck(town.seed, day, child.name)
    person = _person(child.name, child.job, luck.choice(NATURES), luck.choice(WANTS), GROWN_UP_ITEMS, day, child.age(day))
    person = replace(person, instructions=(f"I was born here. My parents are {' and '.join(child.parents)}.", *person.instructions))
    return replace(town, people=(*town.people, person))


def welcome_newcomers(town: Town, day: int) -> tuple:
    """Bring in anyone who is due, then fill the town back up to three. Returns (town, [new people])."""
    new, luck = [], day_luck(town.seed, day)
    due = [c for c in town.coming if c[0] <= day]
    town = replace(town, coming=tuple(c for c in town.coming if c[0] > day))
    for _, job, wished in due:
        town, person = _arrive(town, day, job, wished, luck)
        new.append(person)
    while len(town.people) < SMALLEST_TOWN:
        town, person = _arrive(town, day, "", "", luck)
        new.append(person)
    return town, new
