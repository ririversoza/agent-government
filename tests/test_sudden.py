"""Sudden events, set off with a button."""
import json
import unittest
from dataclasses import replace

from tests.fake_model import FakeModel
from tests.test_day import DayTests
from tests.test_needs import owning
from town import sudden
from town.day import Day
from town.dice import supper_coins
from town.people import starting_town
from town.record import snapshot
from town.world import Law

RICH = {"food": 9, "timber": 9, "coins": 9}
STORE = {"food": 11, "timber": 6, "coins": 9}


class Sudden(DayTests):
    def play(self, *events, day=4, late=(), health=10, **answers):
        """One day. `events` wait since last night, and `late` ones are pressed during the meeting."""
        town = owning(starting_town(), **{n: RICH for n in starting_town().names()})
        town = replace(town, day=day - 1, voted_on=day - 1, law=Law("x", "Old", leader="Wren", day=1), store=STORE, weather="clear",
                       planned=((day, "clear"), (day + 1, "clear")), people=tuple(replace(p, health=health, shelter=False) for p in town.people))
        for event in events:
            self.record.post_sudden(event)
        waiting = list(late)

        def speech(role, prompt):
            while waiting:
                self.record.post_sudden(waiting.pop())
            return f"I say {len(prompt)} {role[:20]}"
        self.model = FakeModel(**{"work": "rest", "speech": speech, **answers})
        return self.live(town, self.model)

    def seen(self, day=4):
        return [e["text"] for e in self.events("sudden", day)]

    def test_every_event_strikes_at_dawn(self):
        for name in sudden.EVENTS:
            with self.subTest(name):
                self.setUp()
                self.play(name)
                self.assertEqual(self.record.waiting_sudden(), [])

    def test_a_storm_at_dawn_warns_whoever_could_die(self):
        self.play("storm", health=1)
        kinds = [e["kind"] for e in self.record.events_of(4)]
        self.assertIn("a violent storm", self.events("weather", 4)[0]["text"])
        self.assertLess(kinds.index("warning"), kinds.index("work"))

    def test_a_storm_during_the_meeting_strikes_before_people_choose_their_work(self):
        self.play(late=["storm"], health=1)
        events = self.record.events_of(4)
        kinds = [e["kind"] for e in events]
        self.assertEqual([e["data"]["weather"] for e in self.events("weather", 4)], ["clear", "storm"])
        warned = {e["data"]["name"] for e in self.events("warning", 4) if e["data"]["today"]}
        self.assertEqual({e["text"].split(" the ")[0] for e in self.events("death", 4)} - warned, set())
        self.assertLess(kinds.index("sudden"), kinds.index("warning"))
        asked = [prompt for _, prompt in self.model.seen if "Choose your work" in prompt]
        self.assertTrue(asked and all("violent storm breaks" in prompt for prompt in asked))

    def test_the_plague_waits_for_the_morning(self):
        self.play(late=["plague"])
        self.assertEqual([r["event"] for r in self.record.waiting_sudden()], ["plague"])
        self.setUp()
        after = self.play("plague")
        self.assertEqual(len(self.events("illness", 4)), 2)
        self.assertEqual(self.seen(), [])

    def test_a_fire_takes_half_and_says_so(self):
        self.play("fire")
        self.assertIn("6 food and 3 timber burn", self.seen()[0])

    def steal(self, *, coins, store, bank=None, **items):
        """Only the theft itself, for people who carry these coins and this much else."""
        town = owning(starting_town(), **{n: {**{"food": 9, "timber": 9}, **items, "coins": c} for n, c in coins.items()})
        society = {**town.society, "projects": {"bank": 1} if bank else {}, "treasury": bank or {}}
        day = Day(replace(town, day=4, store=store, society=society), self.record, FakeModel())
        day.day = 4
        return day, sudden._happen(day, "thieves", sudden.EVENTS["thieves"], True)

    def test_thieves_take_half_of_what_people_carry_and_nothing_else(self):
        day, text = self.steal(coins={"Tamsin": 9, "Odo": 40, "Wren": 3}, store=STORE, bank={"Odo": 30})
        self.assertEqual([day.town.person(n).items.get("coins", 0) for n in ("Tamsin", "Odo", "Wren")], [5, 20, 2])
        self.assertEqual((day.town.store, day.town.society["treasury"]), (STORE, {"Odo": 30}))
        self.assertIn("25 coins", text)
        self.assertIn("bank were not touched", text)

    def test_only_the_person_robbed_knows_how_much_they_lost(self):
        day, text = self.steal(coins={"Tamsin": 9, "Odo": 40, "Wren": 1}, store=STORE)
        self.assertNotIn("bank", text)
        self.assertIn("some coins", text)       # two were robbed, so a total would tell each what the other lost
        self.assertFalse(any(n in text for n in ("Tamsin", "Odo", "Wren")))
        self.assertIn("took 20 coins from my pocket", " ".join(day.town.person("Odo").notes))
        self.assertNotIn("Thieves", " ".join(day.town.person("Wren").notes))
        self.assertTrue(all(e["private"] for e in self.record.events_of(4) if "Odo" in e["text"]))

    def test_thieves_leave_the_coins_for_supper(self):
        day, _ = self.steal(coins={"Tamsin": 8, "Odo": 40, "Wren": 5}, store=STORE, food=0)
        for name, had in (("Tamsin", 8), ("Odo", 40), ("Wren", 5)):
            self.assertGreaterEqual(day.town.person(name).items["coins"], min(had, supper_coins(day.town, name)))
        self.assertEqual(day.town.person("Wren").items["coins"], 5)

    def test_thieves_find_nothing_when_nobody_carries_coins(self):
        day, text = self.steal(coins={"Tamsin": 0, "Odo": 0, "Wren": 1}, store=STORE)
        self.assertEqual(text, "")
        self.assertIn("nobody carried enough", self.events("trouble", 4)[0]["text"])

    def test_nothing_is_said_when_the_store_is_empty(self):
        town = replace(starting_town(), day=3, store={}, law=Law("x", "Old", leader="Wren", day=1), voted_on=3)
        self.record.post_sudden("fire")
        self.live(town, FakeModel(work="rest"))
        self.assertEqual(self.seen(), [])
        self.assertIn("nothing in the common store", " ".join(e["text"] for e in self.events("trouble", 4)))

    def test_gifts_reach_the_common_store(self):
        self.play("supplies", "treasure")
        n = len(starting_town().names())
        self.assertIn(f"{2 * n} food and {n} timber go to the common store", self.seen()[0])
        self.assertIn(f"{2 * n} coins", self.seen()[1])

    def test_newcomers_and_delegates_arrive(self):
        after = self.play("newcomers", "delegates")
        self.assertEqual(len(self.events("arrival", 4)), sudden.NEWCOMERS)
        self.assertTrue(self.events("guests", 4))
        self.assertEqual(len(after.people), len(starting_town().people) + sudden.NEWCOMERS)

    def test_the_town_never_learns_that_it_was_chosen(self):
        after = self.play("storm", "fire", late=["treasure"])
        told = " ".join(role + prompt for role, prompt in self.model.seen)
        for word in ("button", "set off", "Sudden event", "post_sudden", "chose it"):
            self.assertNotIn(word, told)
        self.assertNotIn("sudden_", json.dumps(snapshot(after)))

    def test_an_event_waits_once_and_can_be_called_off(self):
        self.record.post_sudden("storm")
        for wrong in ("storm", "earthquake"):
            with self.assertRaises(ValueError):
                self.record.post_sudden(wrong)
        self.record.cancel_sudden("storm")
        self.assertEqual(self.record.waiting_sudden(), [])
        with self.assertRaises(ValueError):
            self.record.cancel_sudden("storm")

    def test_a_day_cut_short_brings_its_events_again(self):
        self.record.post_sudden("fire")
        self.assertEqual(self.record.take_sudden(4, self.record.waiting_sudden()), ["fire"])
        self.record.begin_day(4)
        self.assertEqual([r["event"] for r in self.record.waiting_sudden()], ["fire"])

    def test_nothing_strikes_in_the_middle_of_a_day_off(self):
        self.play(day=7, late=["storm"], health=2)
        self.assertEqual((self.seen(7), [r["event"] for r in self.record.waiting_sudden()]), ([], ["storm"]))
        self.assertEqual(self.events("death", 7), [])

    def test_a_second_kind_of_weather_waits_for_another_day(self):
        for more in ({"late": ["flood"]}, {}):
            self.setUp()
            self.play(*(("storm",) if more else ("storm", "flood")), **more)
            self.assertEqual([r["event"] for r in self.record.waiting_sudden()], ["flood"])
            self.assertEqual([e["data"]["weather"] for e in self.events("weather", 4)], ["storm"])

    def test_an_event_pressed_again_does_not_strike_twice_when_the_day_is_played_again(self):
        self.record.post_sudden("fire")
        self.record.take_sudden(4, self.record.waiting_sudden())
        self.record.post_sudden("fire")
        self.record.begin_day(4)
        self.assertEqual([r["event"] for r in self.record.waiting_sudden()], ["fire"])

    def test_the_page_says_why_a_plague_did_not_come(self):
        town = starting_town()
        town = replace(town, day=3, voted_on=3, law=Law("x", "Old", leader="Wren", day=1), people=tuple(replace(p, plague_safe_until=40) for p in town.people))
        self.record.post_sudden("plague")
        self.live(town, FakeModel(work="rest"))
        self.assertIn("The plague made nobody else ill", " ".join(e["text"] for e in self.events("trouble", 4)))

    def test_the_plague_can_strike_people_who_arrive_that_morning(self):
        self.record.post_sudden("plague")
        self.live(replace(starting_town(), day=3, people=(), store={}), FakeModel(work="rest"))
        self.assertEqual(len(self.events("illness", 4)), 2)

    def test_new_delegates_wait_until_the_present_ones_have_left(self):
        after = self.play("delegates")
        self.assertTrue(after.society["abroad"]["visit"])
        self.record.post_sudden("delegates")
        self.live(after, FakeModel(work="rest"))
        self.assertEqual([r["event"] for r in self.record.waiting_sudden()], ["delegates"])

    def test_a_cart_for_an_empty_town_is_not_lost(self):
        town = replace(starting_town(), day=3, people=(), store={})
        self.record.post_sudden("supplies")
        self.live(town, FakeModel(work="rest"))
        self.assertIn("6 food and 3 timber", self.seen()[0])


if __name__ == "__main__":
    unittest.main()
