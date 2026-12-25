"""Dice for coins: the code rolls, both must agree, and nobody stakes their supper."""
import random
import unittest
from dataclasses import replace
from types import SimpleNamespace

from tests.fake_model import FakeModel
from tests.test_day import DayTests, only
from tests.test_needs import owning
from town import dice, mind, work
from town.people import starting_town
from town.world import Child, Law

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
        self.assertIn("You can stake only 2 coins", " ".join(prompt for _, prompt in self.model.seen))

    def test_the_coins_for_supper_are_set_aside(self):
        town = replace(starting_town(), store={"food": 50, "timber": 50, "coins": 0}, law=Law("x", "Old", leader="Wren", day=1))
        for food, timber, coins, most in ((2, 2, 4, 4), (9, 9, 20, 10), (1, 5, 9, 6), (0, 5, 9, 3), (0, 5, 6, 0), (0, 0, 40, 10), (5, 5, 0, 0)):
            self.assertEqual(dice.most_to_lose(owning(town, Odo={"food": food, "timber": timber, "coins": coins}), "Odo"), most, (food, timber, coins))
        scarce = replace(owning(town, Odo={"food": 1, "timber": 5, "coins": 50}, Tamsin={"food": 0, "timber": 5}), store={"food": 3, "timber": 50, "coins": 0})
        self.assertEqual(dice.most_to_lose(scarce, "Odo"), 0)       # someone else may be served first
        empty = replace(owning(town, Odo={"food": 0, "timber": 5, "coins": 50}), store={})
        self.assertEqual(dice.most_to_lose(empty, "Odo"), 0)        # they may need every coin to buy from a neighbour

    def test_no_roll_changes_what_anyone_eats(self):
        luck, games = random.Random(5), 0
        for _ in range(2500):
            town = starting_town(luck.randrange(99), 6)
            town = owning(town, **{n: {"food": luck.choice((0, 0, 1, 2, 5)), "timber": luck.choice((0, 0, 1, 2, 4)), "coins": luck.choice((0, 1, 3, 8, 15, 30))} for n in town.names()})
            town = replace(town, store={"food": luck.randrange(40), "timber": luck.randrange(40), "coins": 0},
                           law=Law("x", "Old", leader=town.names()[0], day=1, food_share=luck.choice((0, 1, 2)), timber_share=luck.choice((0, 0, 1))),
                           people=tuple(replace(p, health=luck.randint(1, 10)) for p in town.people),
                           society={**(town.society or {}), "fires": [{"members": town.names()[:luck.choice((0, 2, 3))], "given": {}}]})
            names = town.names()
            town = replace(town, children=tuple(Child(f"Kid{i}", 1, tuple(luck.sample(names, 2)), "farmer") for i in range(luck.choice((0, 0, 2)))))
            one, two = luck.sample(names, 2)
            first = tuple(luck.sample(names, luck.choice((0, 2, 3))))       # whoever the storekeeper serves first
            stake = min(dice.most_to_lose(town, one), dice.most_to_lose(town, two))
            if not stake:
                continue
            games += 1
            before = self.eaten(town, first)
            for loser, winner in ((one, two), (two, one)):
                self.assertEqual(self.eaten(work.trade(town, loser, winner, {"coins": stake}, {}), first), before)
        self.assertGreater(games, 150)

    def eaten(self, town, first):
        town, _ = work._collect(town, town.law)
        return work._dine(work._feed_children(town), first)[1]

    def test_games_that_cannot_be_played_are_refused_before_anyone_is_asked(self):
        town = owning(starting_town(), Odo=RICH, Wren={**RICH, "coins": 6}, Tamsin=RICH)
        day = SimpleNamespace(town=town, games=["Tamsin"] * dice.MOST_GAMES)
        for other, stake in (("Tamsin", 3), ("Wren", 3), ("Odo", 0), ("Odo", 7)):
            with self.assertRaises(ValueError):
                dice.check(day, "Wren", other, stake)
        dice.check(day, "Wren", "Odo", 6)

    def test_nobody_learns_who_has_no_coins(self):
        self.evening(owning(starting_town(), Odo={**RICH, "coins": 0}, Wren=RICH, Tamsin=RICH))
        asked = next(prompt for role, prompt in self.model.seen if role.startswith("You are Wren") and "Dice:" in prompt)
        self.assertIn("You could ask Odo", asked.replace("Tamsin, Odo", "Odo, Tamsin"))
        self.assertIn("Odo refused: ", self.events("refusal", 3)[0]["text"])      # the same words as any other no
        self.assertEqual(self.events("dice", 3), [])

    def test_a_short_yes_is_still_a_yes(self):
        self.evening(speech=lambda role, prompt: "Yes" if role.startswith("You are Odo") else f"Yes, a fine evening {len(prompt)}")
        self.assertEqual(len(self.events("dice", 3)), 2)

    def test_losing_does_not_cheer_anyone_up(self):
        for stake in (1, 10):
            town = mind.prepare(owning(starting_town(), Odo=RICH, Wren=RICH))
            before = dict(town.society["minds"]["Odo"]["emotions"])
            dice._feel(SimpleNamespace(town=town, day=3), "Wren", "Odo", stake)
            after = town.society["minds"]["Odo"]["emotions"]
            self.assertLessEqual(after["happiness"], before["happiness"])
            self.assertGreater(after["frustration"], before["frustration"])

    def test_a_game_nobody_can_pay_for_does_not_cost_the_whole_turn(self):
        town = owning(starting_town(), Odo=RICH, Wren={**RICH, "coins": 5}, Tamsin=RICH)
        self.evening(town, day=7, visit="nobody", dice_with=only("Wren", "Odo", "nobody"), trade_with=only("Wren", "Tamsin", "nobody"),
                     give_item="coins", give_amount=5, get_item="herbs", get_amount=0)
        self.assertTrue(any(e["speaker"] == "Wren" for e in self.events("speech", 7)))
        self.assertIn("wanted to play dice", " ".join(e["text"] for e in self.events("trouble", 7)))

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
