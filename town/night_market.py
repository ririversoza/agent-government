"""The night market: every few evenings, after work and before supper, people put out stalls, browse, haggle and talk."""
from dataclasses import dataclass, replace

from town import consequences, day_off, dice, fires, hire, mind, prompts as p, supper
from town.pledges import work_owed_by
from town.work import shelter_cost, trade, would_go_hungry
from town.world import FULL_HEALTH, listing

TREATMENT, SHELTER, NOTHING = "a treatment", "a shelter", "nothing"
JOB_SOLD = {TREATMENT: "heal", SHELTER: "shelter"}         # sold as a contract: the work comes later, and so does the pay
DAYS_FOR = {TREATMENT: 1, SHELTER: 3}
ROUNDS = 2              # how many stalls each person can visit
CHAT, BUY, HAGGLE = "chat", "buy", "haggle"
MOST_CHATS = 2          # so that not everyone crowds around the same person all evening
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


def hold(day, healing: dict):
    """The whole evening. Everything between the two announcements belongs to the market. `healing` is the care people had today."""
    unwell = {q.name for q in day.town.people if q.ill or q.health + healing.get(q.name, 0) + 1 < FULL_HEALTH}      # a good night heals 1
    day._public("night_market", CLERK, "The lanterns are lit and the night market is open. Anyone may put out a stall, browse, haggle, play dice or just talk.", {"open": True})
    names = day.town.names()
    shift = day.day // p.MARKET_EVERY % len(names)          # not always the same person first
    order = names[shift:] + names[:shift]
    stalls = {stall.seller: stall for stall in (_set_up(day, name, unwell) for name in order) if stall}
    went_home, sales, chats = set(), 0, dict.fromkeys(names, 0)
    for _ in range(ROUNDS):
        for name in sorted(order, key=lambda n: not supper.shortage(day.town, n)):       # whoever still needs supper goes first
            if name in went_home:
                continue
            bought = _browse(day, name, stalls, unwell, chats)
            if bought is None:
                went_home.add(name)
            sales += bool(bought)
    day._public("night_market", CLERK, f"The night market closes after {sales or 'no'} sale{'' if sales == 1 else 's'}.", {"open": False, "sales": sales})
    day.changes.append(f"a night market with {len(stalls)} stall{'' if len(stalls) == 1 else 's'} and {sales or 'no'} sale{'' if sales == 1 else 's'}")


# --- stalls -------------------------------------------------------------------------------------------

def _wants(town, seller: str, customer: str, goods: str, unwell: set) -> bool:
    """Could this customer still use that work from this seller?"""
    return hire.is_open(town, seller, customer, JOB_SOLD[goods]) and (goods != TREATMENT or customer in unwell)


def _spoils_supper(town, name: str, give: dict, get: dict) -> bool:
    """Would this swap leave someone who has tonight's supper without it, or someone who shares their fire?"""
    person = town.person(name)
    after = {item: person.items.get(item, 0) - give.get(item, 0) + get.get(item, 0) for item in {*person.items, *give, *get}}
    later = town.with_person(replace(person, items=after))
    around = fires.around(town, name)
    if any(supper.shortage(later, n) and not supper.shortage(town, n) for n in around):
        return True
    mates = {*around} - {name}
    return bool(mates and mates & {*would_go_hungry(later)} - {*would_go_hungry(town)})     # a mate may have been about to buy their food


def _able(town, name: str, goods: str) -> bool:
    """Can they still do the work they sell? They need the herb or the timber, and one job a day leaves no room for two promises."""
    person = town.person(name)
    has_means = person.items.get("herbs", 0) > 0 if goods == TREATMENT else person.job == "builder" or person.items.get("timber", 0) >= shelter_cost(person)
    return has_means and not work_owed_by(town, name)


def _can_sell(town, name: str, unwell: set) -> list:
    """What someone could put on a stall. Work is only listed if they can do it and somebody else could use it."""
    others = [n for n in town.names() if n != name]
    items = [item for item, n in town.person(name).items.items() if n > 0 and item != "coins"]
    return items + [goods for goods in JOB_SOLD if _able(town, name, goods) and any(_wants(town, name, n, goods, unwell) for n in others)]


def _set_up(day, name: str, unwell: set):
    """Ask one person for a stall. Returns it, or None if they only came to look."""
    on_offer = _can_sell(day.town, name, unwell)
    if not on_offer:
        return None
    task, fields = p.stall_task(day.town, day.town.person(name), on_offer, NOTHING)

    def check(reply):
        goods, owned = reply["sell"], day.town.person(name).items.get(reply["sell"], 0)
        if goods == NOTHING:
            return reply
        if min(reply["amount"], reply["price"], reply["how_many"]) < 1:
            raise ValueError(f"amount, price and how_many must be at least 1 if you sell something; to sell nothing, choose {NOTHING}")
        if goods == reply["price_in"]:
            raise ValueError("the price must be in something other than what you sell")
        if goods not in JOB_SOLD and reply["amount"] * reply["how_many"] > owned:       # cutting it down for them would tell everyone what they own
            raise ValueError(f"amount times how_many is more than the {listing({goods: owned})} you have")
        n = reply["how_many"]
        if goods not in JOB_SOLD and _spoils_supper(day.town, name, {goods: reply["amount"] * n}, {reply["price_in"]: reply["price"] * n}):
            raise ValueError("selling that much would leave you, or someone who shares your fire, without food or cooking timber for supper tonight, so sell less or something else")
        return day._own_words(name)(reply)

    reply = day._turn(day._as(name), task, fields, check)
    if not reply or reply["sell"] == NOTHING:
        return None
    is_work = reply["sell"] in JOB_SOLD
    stall = Stall(name, reply["sell"], 1 if is_work else reply["amount"], reply["price"], reply["price_in"], 1 if is_work else reply["how_many"])
    day._public("stall", name, f"Sells {stall.text()}, {_times(stall.left)}. {reply['speech']}",
                {"goods": stall.lot(), "price": listing({stall.price_in: stall.price}), "left": stall.left, "speech": reply["speech"]})
    return stall


def _times(left: int) -> str:
    return "once" if left == 1 else f"up to {left} times"


# --- browsing -----------------------------------------------------------------------------------------

def _is_open(town, stall, customer: str, unwell: set) -> bool:
    """Is there still something on this stall that the customer could buy?"""
    if stall.left < 1 or stall.seller == customer:
        return False
    if stall.goods in JOB_SOLD:
        return _able(town, stall.seller, stall.goods) and _wants(town, stall.seller, customer, stall.goods, unwell)
    has_it = town.person(stall.seller).items.get(stall.goods, 0) >= stall.amount
    return has_it and not _spoils_supper(town, stall.seller, {stall.goods: stall.amount}, {stall.price_in: stall.price})


def _browse(day, name: str, stalls: dict, unwell: set, chats: dict):
    """One visit. Returns whether they bought something, or None if they went home."""
    person = day.town.person(name)
    on_sale = {n: stall for n, stall in stalls.items() if _is_open(day.town, stall, name, unwell)}
    to_visit = [n for n in day.town.names() if n != name and (n in on_sale or chats[n] < MOST_CHATS)]
    busy = [n for n in day.town.names() if n != name and n not in to_visit]
    if not to_visit:
        return None
    gamblers = [n for n in dice.players(day, name) if n in to_visit]
    most = dice.most_to_lose(day.town, name)
    task, fields = p.browse_task(day.town, person, {n: stall.text() for n, stall in on_sale.items()}, to_visit, busy, (CHAT, BUY, HAGGLE), gamblers, most)

    def check(reply):
        if reply["visit"] == NOBODY:
            return reply
        reply = day._own_words(name)(reply)
        if reply["do"] == dice.DICE:
            dice.check(day, name, reply["visit"], reply["stake"])
        elif reply["do"] != CHAT:
            _check_purchase(day.town, person, on_sale.get(reply["visit"]), reply)
        return reply

    reply = day._turn(day._as(name), task, fields, check)
    if not reply or reply["visit"] == NOBODY:
        return None
    seller = reply["visit"]
    if reply["do"] == CHAT:
        chats[seller] += 1
        day_off.converse(day, name, seller, reply["speech"], TALKED)
        return False
    if reply["do"] == dice.DICE:
        dice.play(day, name, seller, reply["stake"], reply["speech"])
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
    if stall.goods not in JOB_SOLD and person.items.get(stall.price_in, 0) < price:
        raise ValueError(f"you do not have {listing({stall.price_in: price})}")
    if price < 1:
        raise ValueError("offer at least 1, or chat instead")
    if stall.goods not in JOB_SOLD and _spoils_supper(town, person.name, {stall.price_in: price}, {stall.goods: stall.amount}):
        raise ValueError(f"you need your {stall.price_in} for your own supper tonight, so paying with it would leave you hungry")


def _buy(day, buyer: str, stall: Stall, said: str) -> bool:
    """At the asking price the seller has already agreed. What is said stays apart from the sale, which everyone remembers as a fact."""
    pay = {stall.price_in: stall.price}
    day._public("speech", buyer, f"(to {stall.seller}) {said}")
    if stall.goods in JOB_SOLD:
        return _order_work(day, buyer, stall, pay)
    get = {stall.goods: stall.amount}
    consequences.transfers(day, buyer, stall.seller, pay, get, True)
    for name in (buyer, stall.seller):
        mind.practice(day.town.society["minds"][name], "trade", day.day)
    day.town = trade(day.town, buyer, stall.seller, pay, get)
    day._public("trade", buyer, f"{buyer} buys {listing(get)} from {stall.seller}'s stall for {listing(pay)}.")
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
