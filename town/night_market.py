"""The night market: every few evenings, after work and before supper, people put out stalls, browse, haggle and talk."""
from dataclasses import dataclass, replace

from town import consequences, day_off, hire, mind, prompts as p, supper
from town.pledges import is_needed
from town.work import shelter_cost, trade
from town.world import listing

TREATMENT, SHELTER, NOTHING = "a treatment", "a shelter", "nothing"
JOB_SOLD = {TREATMENT: "heal", SHELTER: "shelter"}         # sold as a contract: the work comes later, and so does the pay
DAYS_FOR = {TREATMENT: 1, SHELTER: 3}
ROUNDS = 2              # how many stalls each person can visit
CHAT, BUY, HAGGLE = "chat", "buy", "haggle"
TALKED = "Talked at the night market with"
CLERK, NOBODY = "Clerk", "nobody"


@dataclass(frozen=True)
class Stall:
    seller: str
    goods: str          # an item, or a job from JOB_SOLD
    amount: int         # how much one buyer gets for one price
    price: int
    price_in: str
    left: int           # how many times it can still be sold

    def lot(self) -> str:
        return self.goods if self.goods in JOB_SOLD else listing({self.goods: self.amount})

    def text(self) -> str:
        return f"{self.lot()} for {listing({self.price_in: self.price})}"


def hold(day):
    """The whole evening. Everything between the two announcements belongs to the market."""
    day._public("night_market", CLERK, "The lanterns are lit and the night market is open. Anyone may put out a stall, browse, haggle or just talk.", {"open": True})
    names = day.town.names()
    shift = day.day // p.MARKET_EVERY % len(names)          # not always the same person first
    order = names[shift:] + names[:shift]
    stalls = {stall.seller: stall for stall in (_set_up(day, name) for name in order) if stall}
    went_home, sales = set(), 0
    for _ in range(ROUNDS):
        for name in sorted(order, key=lambda n: not supper.shortage(day.town, n)):       # whoever still needs supper goes first
            if name in went_home:
                continue
            bought = _browse(day, name, stalls)
            if bought is None:
                went_home.add(name)
            sales += bool(bought)
    day._public("night_market", CLERK, f"The night market closes after {sales or 'no'} sale{'' if sales == 1 else 's'}.", {"open": False, "sales": sales})
    day.changes.append(f"a night market with {len(stalls)} stall{'' if len(stalls) == 1 else 's'} and {sales or 'no'} sale{'' if sales == 1 else 's'}")


# --- stalls -------------------------------------------------------------------------------------------

def _can_sell(town, name: str) -> list:
    """What someone could put on a stall. Work is only listed if they can do it and somebody else needs it."""
    person, others = town.person(name), [n for n in town.names() if n != name]
    items = [item for item, n in person.items.items() if n > 0 and item != "coins"]
    able = {TREATMENT: person.items.get("herbs", 0) > 0,
            SHELTER: person.job == "builder" or person.items.get("timber", 0) >= shelter_cost(person)}
    return items + [work for work, job in JOB_SOLD.items() if able[work] and any(is_needed(town, n, job) for n in others)]


def _set_up(day, name: str):
    """Ask one person for a stall. Returns it, or None if they only came to look."""
    goods = _can_sell(day.town, name)
    if not goods:
        return None
    task, fields = p.stall_task(day.town, day.town.person(name), goods, NOTHING)

    def check(reply):
        if reply["sell"] == reply["price_in"]:
            raise ValueError("the price must be in something other than what you sell")
        return reply if reply["sell"] == NOTHING else day._own_words(name)(reply)

    reply = day._turn(day._as(name), task, fields, check)
    if not reply or reply["sell"] == NOTHING:
        return None
    goods, owned = reply["sell"], day.town.person(name).items.get(reply["sell"], 0)
    amount = 1 if goods in JOB_SOLD else min(reply["amount"], owned)
    herbs = day.town.person(name).items.get("herbs", 0)
    left = min(reply["how_many"], {TREATMENT: herbs, SHELTER: 1}.get(goods, owned // amount))       # one job a day, so one shelter
    stall = Stall(name, goods, amount, reply["price"], reply["price_in"], left)
    day._public("stall", name, f"Sells {stall.text()}, {_times(left)}. {reply['speech']}",
                {"goods": stall.lot(), "price": listing({stall.price_in: stall.price}), "left": left})
    return stall


def _times(left: int) -> str:
    return "once" if left == 1 else f"up to {left} times"


# --- browsing -----------------------------------------------------------------------------------------

def _is_open(town, stall) -> bool:
    return stall.left > 0 and (stall.goods in JOB_SOLD or town.person(stall.seller).items.get(stall.goods, 0) >= stall.amount)


def _browse(day, name: str, stalls: dict):
    """One visit. Returns whether they bought something, or None if they went home."""
    person = day.town.person(name)
    others = [n for n in day.town.names() if n != name]
    on_sale = {n: stall for n, stall in stalls.items() if n != name and _is_open(day.town, stall)}
    task, fields = p.browse_task(day.town, person, {n: stall.text() for n, stall in on_sale.items()}, others, (CHAT, BUY, HAGGLE))

    def check(reply):
        if reply["visit"] == NOBODY:
            return reply
        reply = day._own_words(name)(reply)
        if reply["do"] != CHAT:
            _check_purchase(day.town, person, on_sale.get(reply["visit"]), reply)
        return reply

    reply = day._turn(day._as(name), task, fields, check)
    if not reply or reply["visit"] == NOBODY:
        return None
    seller = reply["visit"]
    if reply["do"] == CHAT:
        day_off.converse(day, name, seller, reply["speech"], TALKED)
        return False
    stall = on_sale[seller]
    sold = _haggle(day, name, stall, reply) if reply["do"] == HAGGLE and reply["offer"] < stall.price else _buy(day, name, stall, reply["speech"])
    if sold:
        stalls[seller] = replace(stall, left=stall.left - 1)
    return sold


def _check_purchase(town, person, stall, reply: dict):
    """Refuse what cannot happen, so that they get to choose again."""
    if not stall:
        raise ValueError(f"{reply['visit']} has nothing on sale now, so chat with them or visit someone else")
    price = min(reply["offer"], stall.price) if reply["do"] == HAGGLE else stall.price
    if stall.goods in JOB_SOLD:
        if not hire.is_open(town, stall.seller, person.name, JOB_SOLD[stall.goods]):
            raise ValueError(f"you do not need {stall.goods} from {stall.seller}, or it is already agreed")
    elif person.items.get(stall.price_in, 0) < price:
        raise ValueError(f"you do not have {listing({stall.price_in: price})}")
    if price < 1:
        raise ValueError("offer at least 1, or chat instead")


def _buy(day, buyer: str, stall: Stall, said: str) -> bool:
    """At the asking price the seller has already agreed."""
    pay = {stall.price_in: stall.price}
    if stall.goods in JOB_SOLD:
        day._public("speech", buyer, f"(to {stall.seller}) {said}")
        return _order_work(day, buyer, stall, pay)
    get = {stall.goods: stall.amount}
    consequences.transfers(day, buyer, stall.seller, pay, get, True)
    for name in (buyer, stall.seller):
        mind.practice(day.town.society["minds"][name], "trade", day.day)
    day.town = trade(day.town, buyer, stall.seller, pay, get)
    day._public("trade", buyer, f"{buyer} buys {listing(get)} from {stall.seller}'s stall for {listing(pay)}: {said}")
    return True


def _haggle(day, buyer: str, stall: Stall, reply: dict) -> bool:
    pay = {stall.price_in: reply["offer"]}
    if stall.goods not in JOB_SOLD:
        return day.bargain(buyer, stall.seller, pay, {stall.goods: stall.amount}, reply["speech"])
    job = JOB_SOLD[stall.goods]
    said = hire.ask(day, stall.seller, f"{buyer} wants you to {hire.JOBS[job].format('them')}, but offers {listing(pay)} instead of {listing({stall.price_in: stall.price})}. "
                                       f"They say: {reply['speech']}")
    if said:
        day._public("refusal", stall.seller, f"{buyer} offered {listing(pay)} for {stall.goods}. {stall.seller} refused: {said}")
        return False
    return _order_work(day, buyer, stall, pay)


def _order_work(day, buyer: str, stall: Stall, pay: dict) -> bool:
    return hire.agree(day, stall.seller, buyer, JOB_SOLD[stall.goods], DAYS_FOR[stall.goods], pay)
