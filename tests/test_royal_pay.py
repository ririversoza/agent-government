"""The king pays with food and coins from the common store for work done on the king's orders."""
import unittest
from dataclasses import replace

from tests.fake_model import speaker
from tests.test_kingdom import Kingdom as _Kingdom
from tests.test_kingdom import NAMES
from town import realm, royal_pay
from town.day import Day

STORE = {"food": 90, "timber": 90, "coins": 60}
KINGS_DAY, QUEENS_DAY = 10, 11


class RoyalPay(unittest.TestCase):
    setUp, day, due, crowned = _Kingdom.setUp, _Kingdom.day, _Kingdom.due, _Kingdom.crowned

    def reign(self, day=KINGS_DAY, store=STORE, refuse=(), **special):
        """One day under King Ada and Queen Ben, with Cy and Dee ordered to forage. Returns (the day, the town before, the town after)."""
        town = replace(self.crowned().town, day=day - 1, voted_on=day - 1, store=store, weather="clear", planned=((day, "clear"),))
        special = {"person_1": "Cy", "job_1": "forage", "person_2": "Dee", "job_2": "forage", "pay_food": 2, "pay_coins": 5,
                   "work": lambda role, _: "forage" if speaker(role) in ("Cy", "Dee") and speaker(role) not in refuse else "rest",
                   "speech": lambda role, prompt: f"{speaker(role)} has a view on point {len(prompt)}.", **special}
        running = self.day(town, **special)
        return running, town, running.live()

    def paid(self, running):
        return [e for e in self.record.events_of(running.day) if e["kind"] == "royal_pay"]

    def test_whoever_does_the_ordered_work_is_paid_from_the_store(self):
        running, before, after = self.reign()
        self.assertEqual([(e["speaker"], e["data"]) for e in self.paid(running)],
                         [("Ada", {"name": n, "paid": {"food": 2, "coins": 5}}) for n in ("Cy", "Dee")])
        self.assertIn("Whoever does it gets 2 food, 5 coins", " ".join(running.heard))
        self.assertGreaterEqual(after.person("Cy").items["coins"] - after.person("Eli").items["coins"], 5)

    def test_whoever_refuses_is_not_paid(self):
        running, *_ = self.reign(refuse=("Dee",))
        self.assertEqual([e["data"]["name"] for e in self.paid(running)], ["Cy"])

    def test_the_queen_gives_orders_without_this_pay(self):
        running, *_ = self.reign(day=QUEENS_DAY)
        self.assertEqual(self.paid(running), [])
        self.assertFalse(any("pay_food" in prompt for _, prompt in running.ask.seen))

    def test_an_elected_leader_cannot_pay_this_way(self):
        town = realm.end(self.crowned().town)
        town = replace(town, day=10, law=replace(town.law, leader="Ada"))
        self.assertEqual(royal_pay.question(town, 3), ("", {}))

    def test_a_day_of_food_for_the_town_always_stays(self):
        town = replace(self.crowned().town, day=KINGS_DAY, store={"food": 2 * len(NAMES) + 4, "coins": 7})
        self.assertEqual(royal_pay.most(town, 3), {"food": 1, "coins": 2})
        self.assertEqual(royal_pay.most(replace(town, store={"food": 5}), 3), {})

    def test_a_store_that_has_run_low_pays_what_it_can_and_says_so(self):
        town = replace(self.crowned().town, day=KINGS_DAY, store={"food": 2 * len(NAMES) + 1, "coins": 3})
        running = Day(town, self.record, None)
        running.royal_pay, running.paid_by, running.obeyed = {"food": 2, "coins": 5}, "Ada", ("Cy", "Dee")
        royal_pay.settle(running, {"Cy", "Dee"})
        first, second = [text for text in running.heard]
        self.assertIn("Cy gets 1 food, 3 coins", first)
        self.assertIn("cannot spare the other 1 food, 2 coins", first)
        self.assertIn("gets nothing for it", second)
        self.assertEqual((running.town.store["food"], running.town.store["coins"]), (2 * len(NAMES), 0))
        self.assertEqual(sum(q.items["coins"] for q in running.town.people), sum(q.items["coins"] for q in town.people) + 3)

    def test_ordered_work_that_could_not_be_done_is_not_paid(self):
        running = Day(replace(self.crowned().town, day=KINGS_DAY, store=STORE), self.record, None)
        running.royal_pay, running.paid_by, running.obeyed = {"coins": 5}, "Ada", ("Cy",)
        royal_pay.settle(running, set())
        self.assertEqual(running.heard, ())


if __name__ == "__main__":
    unittest.main()
