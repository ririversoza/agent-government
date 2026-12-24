"""Contracts for work: one person agrees to build a shelter for another, or to heal them, by a certain day."""
from town import civic, prompts as p
from town.pledges import JOBS, OPEN, is_needed
from town.work import trade
from town.world import is_day_off, listing

DAYS_TO_PAY = 3


def is_open(town, worker: str, customer: str, job: str) -> bool:
    """Can this still be agreed? Not if there is nothing to do, or it is already promised."""
    return is_needed(town, customer, job) and not any((c["by"], c["to"], c["item"]) == (worker, customer, job) and c["status"] in OPEN
                                                      for c in town.society["contracts"])


def _due(today: int, days: int) -> int:
    """The last day for the work. Nobody has to work on a day off, so it is never one of those."""
    return today + days + is_day_off(today + days)


def _agree(day, worker: str, customer: str, job: str, due: int, pay: dict) -> bool:
    contracts = day.town.society["contracts"]
    contract = dict(id=f"{day.day}.{len(contracts) + 1}", by=worker, to=customer, item=job, left=1, amount=1, day=day.day,
                    due=due, status="open", origin="work", pay=pay)
    contracts.append(contract)
    civic.announce(day, contract, "Promised")
    return True


def agree(day, worker: str, customer: str, job: str, days: int, pay: dict) -> bool:
    """A contract that both sides have already said yes to."""
    return is_open(day.town, worker, customer, job) and _agree(day, worker, customer, job, _due(day.day, days), pay)


def promise(day, worker: str, customer: str, job: str, days: int) -> bool:
    return agree(day, worker, customer, job, days, {})


def hire(day, customer: str, worker: str, job: str, days: int, pay: dict) -> bool:
    """The worker answers at once, so nobody is bound by a contract they did not accept."""
    if not is_open(day.town, worker, customer, job):
        return False
    due = _due(day.day, days)
    said = ask(day, worker, f"{customer} offers you a contract: {JOBS[job].format(customer)} by day {due}, for {listing(pay)} when it is done. "
                              "Everyone will hear if you do not keep it.")
    if said:
        day._public("refusal", worker, f"{customer} offered {listing(pay)} for a contract to {JOBS[job].format(customer)}. {worker} refused: {said}")
        return False
    return _agree(day, worker, customer, job, due, pay)


def sell(day, worker: str, customer: str, job: str, days: int, price: dict) -> bool:
    """The other way round: a doctor or anyone else offers their work for a price, and the customer answers at once."""
    if not is_open(day.town, worker, customer, job):
        return False
    due = _due(day.day, days)
    said = ask(day, customer, f"{worker} offers to {JOBS[job].format('you')} by day {due}, and you would pay {listing(price)} when it is done. "
                                "Whatever you cannot pay then, you will owe.")
    if said:
        day._public("refusal", customer, f"{worker} offered to {JOBS[job].format(customer)} for {listing(price)}. {customer} refused: {said}")
        return False
    return _agree(day, worker, customer, job, due, price)


def ask(day, name: str, offer: str) -> str:
    """Put an offer to someone. Returns "" if they accept, or what they say as they refuse."""
    reply = day._turn(day._as(name), f"{offer} Do you accept? Give a short answer to them.",
                      {"speech": p.TEXT, "accept": p.YES_NO}, otherwise={"speech": "", "accept": "no"})
    return "" if reply["accept"] == "yes" else day.clean(reply["speech"]) or "(no answer)"


def settle(day, works: dict, completed: set):
    """After the day's work: whoever did what they agreed to is paid."""
    for c in [c for c in day.town.society["contracts"] if c["item"] in JOBS and c["status"] in OPEN]:
        if not (day.town.person(c["by"]) and day.town.person(c["to"])):
            continue        # banished today; the contract is closed at dawn
        work = works.get(c["by"])
        if work and c["by"] in completed and (work.kind, work.target) == (c["item"], c["to"]):
            c.update(status="paid", left=0)
            civic.announce(day, c, "Done")
            _pay(day, c)
        elif not is_needed(day.town, c["to"], c["item"]):
            c["status"] = "closed"
            civic.announce(day, c, "No longer needed")


def _pay(day, c: dict):
    for item, price in c["pay"].items():
        paid = min(price, day.town.person(c["to"]).items.get(item, 0))
        if paid:
            day.town = trade(day.town, c["to"], c["by"], {item: paid}, {})
            day._public("trade", c["to"], f"{c['to']} pays {c['by']} {listing({item: paid})} for the work.")
        if paid < price:
            _owe(day, c, item, price - paid)


def _owe(day, c: dict, item: str, amount: int):
    """The customer could not pay in full. What is left joins what they already owe the worker, or becomes a new debt."""
    debt = next((d for d in day.town.society["contracts"] if (d["by"], d["to"], d["item"]) == (c["to"], c["by"], item) and d["status"] in OPEN), None)
    if debt:
        debt.update(left=debt["left"] + amount, amount=debt["amount"] + amount)
        civic.announce(day, debt, "More owed for work")
    else:
        civic.promise(day, c["to"], c["by"], item, amount, DAYS_TO_PAY, f"work {c['id']}")
