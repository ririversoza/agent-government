"""Dice for coins: the code rolls, both must agree, and nobody stakes their supper."""
import random
import unittest
from dataclasses import replace
from types import SimpleNamespace

from tests.fake_model import FakeModel
from tests.test_day import DayTests, only
from tests.test_needs import owning
from town import dice
from town.people import starting_town
from town.world import Law

RICH = {"food": 9, "timber": 9, "coins": 20}


class Dice(DayTests):
    def evening(self, town=None, day=3, **answers):
        town = town or owning(starting_town(), Odo=RICH, Wren=RICH, Tamsin=RICH)
        town = replace(town, day=day - 1, voted_on=day - 1, law=Law("x", "Old", leader="Wren", day=1), store={})
        self.model = FakeModel(**{"work": "rest", "sell": "nothing", "visit": only("Wren", "Odo", "nobody"), "do": lambda role, prompt: "dice" if "Dice:" in prompt else "chat",
                                  "stake": 5, "accept": "yes", **answers})
        return self.live(town, self.model)

    def coins(self, town):
        return {p.name: p.items.get("coins", 0) for p in town.people}

    def test_the_winner_takes_the_stake_and_no_coins_appear(self):
        after, games = self.evening(), self.events("dice", 3)
        self.assertEqual(len(games), 2)
        coins = dict.fromkeys(("Wren", "Odo"), 20)
        for game in games:
            data = game["data"]
            high, low = max(data["rolls"]), min(data["rolls"])
            self.assertGreater(high, low)
            self.assertEqual(data["players"][data["rolls"].index(high)], data["winner"])
            coins[data["winner"]] += 5
            coins[data["loser"]] -= 5
        self.assertEqual({n: self.coins(after)[n] for n in coins}, coins)
        self.assertEqual(self.coins(after)["Wren"] + self.coins(after)["Odo"], 40)
        self.assertIn(f"{games[0]['data']['winner']} wins 5 coins from", games[0]["text"])

    def test_the_other_may_say_no(self):
        after = self.evening(accept="no")
        self.assertEqual((self.events("dice", 3), self.coins(after)["Odo"]), ([], 20))
        self.assertIn("Odo refused", self.events("refusal", 3)[0]["text"])

    def test_the_stake_shrinks_to_what_the_other_has(self):
        town = owning(starting_town(), Odo={**RICH, "coins": 2}, Wren=RICH, Tamsin=RICH)
        self.evening(town)
        self.assertEqual(self.events("dice", 3)[0]["data"]["stake"], 2)
        self.assertIn("You have only 2 coins to spare", " ".join(prompt for _, prompt in self.model.seen))

    def test_nobody_stakes_the_coins_that_buy_their_supper(self):
        town = owning(starting_town(), Odo={"timber": 5, "coins": 3})
        town = replace(town, store={"food": 50, "timber": 50, "coins": 0}, law=Law("x", "Old", leader="Wren", day=1))
        self.assertEqual(dice.most_to_lose(town, "Odo"), 1)
        self.assertEqual(dice.most_to_lose(owning(town, Odo={"timber": 5, "coins": 2}), "Odo"), 0)

    def test_games_that_cannot_be_played_are_refused_before_anyone_is_asked(self):
        town = owning(starting_town(), Odo={**RICH, "coins": 0}, Wren=RICH, Tamsin=RICH)
        day = SimpleNamespace(town=town, games=["Tamsin"] * dice.MOST_GAMES)
        for other, stake in (("Odo", 3), ("Tamsin", 3), ("Wren", 3)):
            with self.assertRaises(ValueError):
                dice.check(day, "Wren", other, stake)
        day.games = []
        dice.check(day, "Wren", "Tamsin", 10)
        with self.assertRaises(ValueError):
            dice.check(day, "Wren", "Tamsin", 0)

    def test_nobody_plays_more_than_three_games_a_day(self):
        self.evening(visit=lambda role, prompt: "Odo" if not role.startswith("You are Odo") else "nobody", town=owning(starting_town(), **{n: RICH for n in starting_town().names()}))
        played = [name for game in self.events("dice", 3) for name in game["data"]["players"]]
        self.assertEqual(played.count("Odo"), dice.MOST_GAMES)

    def test_dice_are_fair_and_the_same_when_a_day_is_played_again(self):
        luck = random.Random(1)
        first = sum(rolls[0] > rolls[1] for rolls, _ in (dice._roll(luck) for _ in range(20_000)))
        self.assertAlmostEqual(first / 20_000, 0.5, delta=0.02)
        once = [self.events("dice", 3) for _ in [self.evening()]][0]
        self.setUp()
        again = [self.events("dice", 3) for _ in [self.evening()]][0]
        self.assertEqual([g["text"] for g in once], [g["text"] for g in again])

    def test_dice_on_a_day_off(self):
        after = self.evening(day=7, dice_with=only("Wren", "Odo", "nobody"), visit="nobody")
        self.assertTrue(self.events("dice", 7))
        self.assertEqual(self.coins(after)["Wren"] + self.coins(after)["Odo"], 40)

    def test_no_dice_on_an_ordinary_day(self):
        self.evening(day=4)
        self.assertEqual(self.events("dice", 4), [])
        self.assertNotIn("Dice:", " ".join(prompt for _, prompt in self.model.seen))

    def test_both_remember_who_won(self):
        after = self.evening()
        for name in ("Wren", "Odo", "Tamsin"):
            self.assertTrue(any("play dice" in m["text"] and m["source"] == "public record" for m in after.society["minds"][name]["memories"]), name)


if __name__ == "__main__":
    unittest.main()
