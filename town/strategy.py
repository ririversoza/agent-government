"""Contextual work advice. The model can take the recommendation or choose another job."""

from town import abroad, fires, supper
from town.projects import FUEL_DAYS
from town.pledges import work_owed_by
from town.weather import season_of
from town.work import makes
from town.world import COOKING_TIMBER, FOOD_NEEDED_PER_DAY, is_day_off



def _store_is_low(town) -> bool:
    """Only a town that asks people for timber is trying to keep some in its store."""
    return town.law.timber_share > 0 and town.store.get("timber", 0) < FUEL_DAYS * COOKING_TIMBER * len(fires.every_fire(town))


def advice(town, person, jobs):
    m = town.society["minds"][person.name]
    e, traits = m["emotions"], m["traits"]
    reserve = m["reserve"] + 2 * (season_of(town.day) in ("autumn", "winter")) + FOOD_NEEDED_PER_DAY * is_day_off(town.day + 1)
    food = person.items.get("food", 0)
    timber = fires.fuel(town, person.name)
    hungry = food < reserve
    has_food = food >= FOOD_NEEDED_PER_DAY or min(town.store.get("food", 0), person.items.get("coins", 0)) >= FOOD_NEEDED_PER_DAY
    options = []
    agreed = {(c["item"], c["to"]) for c in work_owed_by(town, person.name)}
    for label, (work, _) in jobs.items():
        key = label + " in " + town.weather
        stat = m["strategies"].get(key, {})
        observed = stat.get("attempts", 0)
        confidence = (1 + stat.get("wins", 0)) / (2 + observed)
        score = (24 + (100 - traits["risk"]) / 5) * (confidence - 0.5) + m["skills"].get(work.kind, 0) / 16
        reason = "prior outcomes"
        if work.kind in ("farm", "forage"):
            output = makes(person, work.kind, town, town.weather)
            score += output * (6 if hungry else 1)
            if hungry and output:
                score += 20 + e["fear"] / 8
            reason = "food reserve"
        if work.kind == "cut timber" and (timber < COOKING_TIMBER * 2 or _store_is_low(town)):
            score += (35 if town.weather == "frost" else 12) if timber < COOKING_TIMBER * 2 else 0
            if timber < COOKING_TIMBER:
                score += makes(person, work.kind, town, town.weather) * 6 + 30 if has_food else 0
            if _store_is_low(town) and has_food:
                score += makes(person, work.kind, town, town.weather) * 6
            reason = "fuel to cook with"
        if work.kind == "shelter" and work.target == person.name:
            score += 40 if town.weather == "storm" else 6
            reason = "protection"
        if work.kind == "heal":
            patient = town.person(work.target)
            b = m["bonds"].get(work.target, {})
            score += (10 - patient.health + (6 if patient.ill else 0)) * (
                4
                if work.target == person.name
                else (traits["empathy"] + b.get("affection", 0) - b.get("resentment", 0)) / 35
            )
            reason = "health"
        if (work.kind, work.target) in agreed and has_food:
            score += 40
            reason = "a contract to keep"
        if work.kind == abroad.DEFEND:
            score += 10 + (traits["courage"] + traits["loyalty"]) / 6 if person.health > abroad.HARM_BEATEN + 2 else -40
            reason = "the town is in danger tonight" if person.health > abroad.HARM_BEATEN + 2 else "too weak to fight"
        if work.kind == "rest":
            score += (100 - m["needs"]["energy"]) / 6 + e["stress"] / 8 - 10
            reason = "fatigue"
        if work.kind.startswith("restore "):
            score += (45 - town.society["resources"][work.kind.split()[1]]) / 3
            reason = "depletion"
        if work.kind.startswith("build ") and not hungry and timber >= COOKING_TIMBER * 2 and not supper.shortage(town, person.name):
            score += 14 + 8 * (work.kind.split()[1] in town.society.get("sites", {}))
            reason = "you have enough for now, and a town building helps everyone"
        if not observed and not hungry:
            score += traits["curiosity"] / 30
        options.append((score, label, reason, round(confidence * 100), observed))
    _, label, reason, chance, n = max(options)
    return label, f"{reason}, estimated {chance}% safe completion from {n} prior attempts with smoothing"


def risk(m, day, action, chance, outcome, target):
    from town.learning import learn, record

    key = action + " · " + target
    prior = m["strategies"].get(key, {})
    estimate = round(100 * (1 + prior.get("wins", 0)) / (2 + prior.get("attempts", 0)))
    prediction = chance if chance >= 0 else estimate
    learn(m, day, key, outcome)
    return record(
        m,
        day,
        action,
        "succeeded" if outcome else "failed",
        target=target,
        success=outcome,
        forecast=dict(chance=prediction, reason="prior estimate " + str(estimate) + "%"),
        error=abs(prediction - 100 * int(outcome)),
    )
