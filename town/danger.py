"""Who could die soon. Works it out by playing the next two days with nobody working or helping."""
from dataclasses import dataclass, replace

from town import fires
from town.government import holder
from town.sickness import ILLNESSES
from town.work import USES_TIMBER, live_day
from town.world import COOKING_TIMBER, FOOD_NEEDED_PER_DAY, FULL_HEALTH, Town

DAYS_AHEAD = 2
PLENTY = 99                  # coins: others may earn or get enough today to buy the store empty


@dataclass(frozen=True)
class Danger:
    name: str
    health: int
    today: bool
    hunger: bool
    weather: str | None
    illness: str | None = None
    needs_timber: bool = False

    def text(self) -> str:
        why = [*(["no timber to cook with" if self.needs_timber else "not enough food"] if self.hunger else []),
               *([f"the {self.weather}"] if self.weather else []), *([ILLNESSES[self.illness].called] if self.illness else [])]
        helps = [*([f"{FOOD_NEEDED_PER_DAY} food and {COOKING_TIMBER} timber to cook it each day, or a place at someone's fire, or coins to buy them"] if self.hunger else []),
                 *({"storm": ["a shelter"], "frost": [] if self.hunger else ["1 timber to burn"]}.get(self.weather, [])), "a doctor, or anyone with a herb" if self.illness else "healing"]
        when = "TODAY" if self.today else "by tomorrow"
        return (f"{self.name} could die {when} if nothing changes. Health {self.health} of {FULL_HEALTH}. "
                f"Cause: {' and '.join(why) or 'weakness'}. What would help: {', '.join(helps)}.")


def _forecast(town: Town, weather: str, name: str, first: tuple = (), works: dict | None = None) -> list:
    dangers, hungry, uncooked, hurt, ill, future = [], set(), set(), set(), {}, town
    for ahead in range(DAYS_AHEAD):
        future, reports, _ = live_day(_others_take_the_wood(future, name), weather, works or {} if ahead == 0 else {}, lambda: 1.0, first)
        for report in reports:
            if report.hunger_harm:
                hungry.add(report.name)
            if report.uncooked:
                uncooked.add(report.name)
            if report.illness:
                ill[report.name] = report.illness
            if report.weather_harm:
                hurt.add(report.name)
            if report.died:
                dangers.append(Danger(report.name, town.person(report.name).health, ahead == 0,
                                      report.name in hungry, weather if report.name in hurt else None,
                                      ill.get(report.name), report.name in uncooked))
    return dangers


def _others_take_the_wood(town: Town, name: str) -> Town:
    """Tonight everyone else has just enough timber to cook, so they compete for food, and they took it from the store."""
    mates = fires.around(town, name)        # the timber they really have is what this person's supper depends on
    others = tuple(p if p.name in mates else replace(p, items={**p.items, "timber": COOKING_TIMBER}) for p in town.people)
    left = max(0, town.store.get("timber", 0) - COOKING_TIMBER * sum(name not in cooks for cooks in fires.every_fire(town)))
    return replace(town, people=others, store={**town.store, "timber": left})


def _worst_case(town: Town, name: str, spared: tuple) -> Town:
    """The town if everyone else's choices today go badly for this person. Whoever is `spared` keeps only the coins they really have."""
    people = tuple(p if p.name in spared else replace(
        p, given=max(p.given, 1),       # one gift, or the law's share, gives them a right to the store
        items={**p.items, "coins": p.items.get("coins", 0) + PLENTY}) for p in town.people)
    return replace(town, people=people)


def find_dangers(town: Town, weather: str, works: dict | None = None) -> list:
    """Uses only today's weather. Tomorrow's may be the clerk's secret, so it must not shape a public warning.

    Each person is judged by the worst that others could do to them. A storekeeper may serve anyone last, so with one
    in charge each person is judged as if they were last in line. Those who share a fire may outbid each other for food, or
    lack the coins to buy its timber, so both are tried. `works` is what people have chosen so far today: a job
    that uses up someone's own timber can leave them unable to cook. What a job might earn never hides a danger."""
    keeper, found = holder(town, "storekeeper") is not None, []
    for name in town.names():
        first = tuple(n for n in town.names() if n != name) if keeper else ()
        uses = {n: works[n] for n in fires.around(town, name) if works and n in works and works[n].kind in USES_TIMBER}
        plans = [{}, uses] if uses else [{}]
        dangers = [danger for plan in plans for spared in dict.fromkeys([(name,), fires.around(town, name)])
                   for danger in _forecast(_worst_case(town, name, spared), weather, name, first, plan)
                   if danger.name == name]
        found += sorted(dangers, key=lambda d: not d.today)[:1]
    return found
