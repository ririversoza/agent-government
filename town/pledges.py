"""What people have promised each other, in words. The contracts themselves live in the town's society."""
from town.world import FULL_HEALTH

JOBS = {"shelter": "build a shelter for {}", "heal": "heal {}"}       # work that can be put in a contract
OPEN = ("open", "late")
RECORDS_SHOWN = 6


def owed(contract: dict) -> str:
    """What a contract still asks for. Contracts for work carry what the worker is paid."""
    if contract["item"] not in JOBS and not contract["left"]:
        return f"{contract['amount']} {contract['item']}, all given"
    if contract["item"] not in JOBS:
        return f"{contract['left']} {contract['item']} remaining"
    job = {"shelter": "a shelter to build", "heal": "healing"}[contract["item"]]
    return job + "".join(f", for {n} {item}" for item, n in contract["pay"].items())


def work_owed_by(town, worker: str) -> list:
    return [c for c in (town.society or {}).get("contracts", []) if c["by"] == worker and c["item"] in JOBS and c["status"] in OPEN]


def is_needed(town, customer: str, job: str) -> bool:
    """Is there still something to do? A shelter for someone without one, or healing for someone unwell."""
    person = town.person(customer)
    return not person.shelter if job == "shelter" else bool(person.ill or person.health < FULL_HEALTH)


def on_record(town, one: str, other: str) -> str:
    """The written contracts between two people, for a jury. Promises made only in talk are not among them."""
    between = [f"{c['by']} to {c['to']}: {owed(c)} by day {c['due']}, {c['status']}" for c in town.society.get("contracts", []) if {c["by"], c["to"]} == {one, other}]
    return f"Written contracts between {one} and {other}: {'; '.join(between[-RECORDS_SHOWN:]) or 'none'}. A spoken promise is not listed there. "
