"""Decision links. A named incident is evidence of a link, temporal proximity alone is not."""

from town.learning import record
from town.mind import practice, react, shift, standing


def public(day, kind, speaker, text, data):
    s = day.town.society
    minds = s["minds"]
    if kind in ("deal", "order", "defiance", "serving", "chronicle", "proposal") and speaker in minds:
        skill = {"deal": "trade", "defiance": "diplomacy", "proposal": "law"}.get(kind, "leadership")
        practice(minds[speaker], skill, day.day)
        record(minds[speaker], day.day, kind, text, chain=f"law:{day.day}" if kind == "proposal" else None)
        if kind == "defiance":
            for obs in minds.values():
                shift(standing(obs, speaker), courage=5)
    if kind in ("law", "result", "election", "recall", "rally"):
        category = {"result": "law", "rally": "recall"}.get(kind, kind)
        for p in day.town.people:
            m = minds[p.name]
            record(m, day.day, kind, text, chain=f"{category}:{day.day}")
            if kind == "election":
                elected = any(p.name in winners for winners in data.values())
                if elected:
                    react(m, day.day, "election", pride=22, hope=15)
                    shift(m["traits"], confidence=3, ambition=2)
                elif any(data.values()) and m["traits"]["ambition"] > 65:
                    shift(m["emotions"], envy=14, frustration=8)
    if kind == "accusation":
        accused, charge = data
        for name in (speaker, accused):
            record(minds[name], day.day, kind, text, chain=f"trial:{day.day}:{accused}")
    if kind == "verdict":
        accused, penalty = data
        chain = f"trial:{day.day}:{accused}"
        record(minds[accused], day.day, "judgment", text, chain=chain)
        s["cases"].append(
            dict(
                day=day.day,
                accused=accused,
                outcome=text,
                penalty=penalty,
                chain=chain,
                appeal="available" if penalty else "acquitted",
            )
        )
        s["cases"] = s["cases"][-50:]
        for p in day.town.people:
            if p.name != accused:
                practice(minds[p.name], "law", day.day)
                shift(standing(minds[p.name], accused), fairness=-4 if penalty else 3)


def transfers(day, giver, taker, give, get, accepted):
    minds = day.town.society["minds"]
    key = f"trade:{day.day}:{giver}"
    record(
        minds[giver],
        day.day,
        "offer" if get else "gift",
        "declined" if not accepted else "transferred to " + taker,
        target=taker,
        give=give,
        receive=get,
        chain=key,
    )
    if taker in minds:
        record(
            minds[taker],
            day.day,
            "trade" if get else "received gift",
            ("accepted" if accepted else "declined") + " from " + giver,
            target=giver,
            give=get,
            receive=give,
            chain=key,
        )
        if accepted:
            shift(standing(minds[taker], giver), reliability=4, credit=3)
    if accepted:
        for name, items in ((giver, give), (taker, get)):
            if name in minds and items.get("food", 0):
                minds[name].setdefault("food_transfers", []).append(key)


def effects(town, reports, given):
    s = town.society
    for r in reports:
        m = s["minds"][r.name]
        for key in m.pop("food_transfers", []):
            record(m, town.day, "meal after transfer", r.text(), chain=key, inferred=True)
        if given.get(r.name):
            record(m, town.day, "required share", str(given[r.name]), chain=f"law:{town.law.day}")
        if r.died:
            record(m, town.day, "death", r.text(), chain=f"work:{town.day}:{r.name}")
        if r.hunger_harm and m.get("reserve", 0):
            record(
                m,
                town.day,
                "revised food reserve",
                f"Now aim for {m['reserve']} food",
                chain=f"work:{town.day}:{r.name}",
            )
        if town.law.author in s["minds"] and given.get(r.name):
            author = s["minds"][town.law.author]
            record(
                author,
                town.day,
                "law collected",
                r.name + " contributed " + str(given[r.name]),
                chain=f"law:{town.law.day}",
            )


def appeal(day, name, grounds):
    cases = day.town.society["cases"]
    case = next((c for c in reversed(cases) if c["accused"] == name and c["appeal"] == "available"), None)
    jurors = [n for n in day.town.names() if n != name]
    if not case or not grounds or not jurors:
        return
    day._public("trial", name, f'{name} appeals the decision of day {case["day"]}, saying "{grounds}"')
    day.ballot_chain = case["chain"]
    votes = 0
    for juror in jurors:
        reply = day._turn(
            day._as(juror),
            f'Prior judgment: {case["outcome"]} {name} says "{grounds}". '
            "Based on what you know, overturn this conviction? Give a short reason.",
            {"overturn": {"type": "string", "enum": ["yes", "no"]}, "reason": {"type": "string"}},
        )
        if reply:
            votes += reply["overturn"] == "yes"
            day._private("vote", juror, day.clean(reply["reason"]), "appeal " + reply["overturn"])
    won = votes * 2 > len(jurors)
    case["appeal"] = "overturned" if won else "upheld"
    msg = f"Judgment of day {case['day']} against {name} {case['appeal']}. {votes} of {len(jurors)} voted to overturn."
    day._public("ruling", "Clerk", msg)
    minds = day.town.society["minds"]
    for juror in jurors:
        if won:
            shift(standing(minds[juror], name), crime=-12, popularity=10, reliability=5, fairness=4)
    react(minds[name], day.day, "appeal", **({"relief": 40, "shame": -30} if won else {"frustration": 20}))
    record(minds[name], day.day, "appeal", msg, chain=case["chain"])
