"""Coins, the travelling merchant and the food count. Pure rules: nothing here talks to the model."""
from dataclasses import dataclass, replace

from town import fires
from town.world import COOKING_TIMBER, FOOD_NEEDED_PER_DAY, STORE, STORE_PRICE, WAGE, Town, add_items, listing

MERCHANT_EVERY = 5
SELLS = {"food": 2, "timber": 2, "herbs": 3, "tools": 4}      # what one costs, in coins
BUYS = {"food": 1, "timber": 1, "herbs": 2, "tools": 2}       # what the merchant pays for one
MOST_PER_DEAL = 20


@dataclass(frozen=True)
class Merchant:
    """What the merchant still has today. A fresh one comes each visit."""
    goods: tuple = (("food", 24), ("timber", 8), ("herbs", 6), ("tools", 3))
    coins: int = 60


def merchant_is_here(day: int) -> bool:
    return day % MERCHANT_EVERY == 0


def next_visit(day: int) -> int:
    return (day // MERCHANT_EVERY + 1) * MERCHANT_EVERY


def food_count(town: Town) -> str:
    children = f", {len(town.children)} of them children" if town.children else ""
    eats = FOOD_NEEDED_PER_DAY * len(town.people) + len(town.children)
    made = f" Yesterday's work brought in {town.food_made}." if town.food_made is not None else ""
    return (f"Food count: {len(town.people) + len(town.children)} people{children}, who eat {eats} food a day.{made} "
            f"Cooking burns {COOKING_TIMBER * len(fires.every_fire(town))} timber a day. "
            f"The common store holds {town.store.get('food', 0)} food, {town.store.get('timber', 0)} timber and {town.store.get('coins', 0)} coins.")


def _owned(town: Town, name: str) -> dict:
    return town.store if name == STORE else town.person(name).items


def _change(town: Town, name: str, change: dict) -> Town:
    items = add_items(_owned(town, name), change)
    return replace(town, store=items) if name == STORE else town.with_person(replace(town.person(name), items=items))


def can_deal(town: Town, name: str) -> bool:
    return any(_owned(town, name).get(item, 0) for item in ("coins", *BUYS))


def deal(town: Town, merchant: Merchant, name: str, sell: tuple, buy: tuple) -> tuple:
    """Sell to the merchant first, then buy, as far as goods and coins allow. `sell` and `buy` are (item, amount).
    Returns (town, merchant, what happened), with "" if nothing changed hands."""
    goods, said = dict(merchant.goods), []
    purse = merchant.coins
    item, amount = sell
    if item in BUYS:
        amount = max(0, min(amount, _owned(town, name).get(item, 0), purse // BUYS[item]))
        if amount:
            town = _change(town, name, {item: -amount, "coins": amount * BUYS[item]})
            goods, purse = add_items(goods, {item: amount}), purse - amount * BUYS[item]
            said.append(f"sells {listing({item: amount})} for {amount * BUYS[item]} coins")
    item, amount = buy
    if item in SELLS and item != sell[0]:
        amount = max(0, min(amount, goods[item], _owned(town, name).get("coins", 0) // SELLS[item]))
        if amount:
            town = _change(town, name, {item: amount, "coins": -amount * SELLS[item]})
            goods, purse = add_items(goods, {item: -amount}), purse + amount * SELLS[item]
            said.append(f"buys {listing({item: amount})} for {amount * SELLS[item]} coins")
    return town, Merchant(tuple(goods.items()), purse), " and ".join(said)


PRICES = (f"Sells, each: {', '.join(f'{k} {v} coins' for k, v in SELLS.items())}. "
          f"Buys, each: {', '.join(f'{k} {v} coin' + ('s' if v > 1 else '') for k, v in BUYS.items())}.")
COIN_RULES = (f"Any day of work except rest earns {WAGE} coins before tax. The common store sells food and timber for {STORE_PRICE} coin "
              "each, all day, and gives nothing for free. It keeps back what others still need for supper. What you still lack for your own supper is bought there at night, if you have the coins and it is not sold out.")
