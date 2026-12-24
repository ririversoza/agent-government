"""Contextual work advice. The model can take the recommendation or choose another job."""

from town.weather import season_of
from town.work import makes


def advice(town, person, jobs):
    m = town.society["minds"][person.name]
    e, traits = m["emotions"], m["traits"]
    reserve = m["reserve"] + 2 * (season_of(town.day) in ("autumn", "winter"))
    food = person.items.get("food", 0)
    timber = person.items.get("timber", 0)
    hungry = food < reserve
    options = []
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
        if work.kind == "cut timber" and timber < 2:
            score += 35 if town.weather == "frost" else 6
            reason = "fuel"
        if work.kind == "shelter" and work.target == person.name:
            score += 40 if town.weather == "storm" else 6
            reason = "protection"
        if work.kind == "heal":
            patient = town.person(work.target)
            b = m["bonds"].get(work.target, {})
            score += (10 - patient.health) * (
                4
                if work.target == person.name
                else (traits["empathy"] + b.get("affection", 0) - b.get("resentment", 0)) / 35
            )
            reason = "health"
        if work.kind == "rest":
            score += (100 - m["needs"]["energy"]) / 6 + e["stress"] / 8 - 10
            reason = "fatigue"
        if work.kind.startswith("restore "):
            score += (45 - town.society["resources"][work.kind.split()[1]]) / 3
            reason = "depletion"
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
