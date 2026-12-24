"""Contracts for work: one person agrees to build a shelter for another, or to heal them, by a certain day."""
from town import civic, prompts as p
from town.pledges import JOBS, OPEN, is_needed
from town.work import trade
from town.world import listing

DAYS_TO_PAY = 3


def _agree(day, worker: str, customer: str, job: str, days: int, pay: dict) -> bool:
    contracts = day.town.society["contracts"]
    if not is_needed(day.town, customer, job) or any((c["by"], c["to"], c["item"]) == (worker, customer, job) and c["status"] in OPEN for c in contracts):
        return False
    contract = dict(id=f"{day.day}.{len(contracts) + 1}", by=worker, to=customer, item=job, left=1, amount=1, day=day.day,
                    due=day.day + days, status="open", origin="work", pay=pay)
    contracts.append(contract)
    civic.announce(day, contract, "Promised")
    return True


def promise(day, worker: str, customer: str, job: str, days: int) -> bool:
    return _agree(day, worker, customer, job, days, {})


def hire(day, customer: str, worker: str, job: str, days: int, pay: dict) -> bool:
    """The worker answers at once, so nobody is bound by a contract they did not accept."""
    if not is_needed(day.town, customer, job):
        return False
    asked = f"{customer} offers you a contract: {JOBS[job].format(customer)} by day {day.day + days}, for {listing(pay)} when it is done."
    reply = day._turn(day._as(worker), f"{asked} Everyone will hear if you do not keep it. Do you accept? Give a short answer to them.",
                      {"speech": p.TEXT, "accept": p.YES_NO}, otherwise={"speech": "(no answer)", "accept": "no"})
    if reply["accept"] != "yes":
        day._public("refusal", worker, f"{customer} offered {listing(pay)} for a contract to {JOBS[job].format(customer)}. {worker} refused: {day.clean(reply['speech'])}")
        return False
    return _agree(day, worker, customer, job, days, pay)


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
