"""A king or queen pays with food and coins from the common store for work done on their orders."""
import unittest
from dataclasses import replace

from tests.fake_model import speaker
from tests.test_government import kill
from tests.test_kingdom import Kingdom as _Kingdom
from tests.test_kingdom import NAMES
from town import prompts, realm, royal_pay, supper, taxes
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

    def test_the_tax_line_counts_the_pay_that_nobody_earned(self):
        running, _, after = self.reign(work=lambda role, _: "forage" if speaker(role) == "Eli" else "rest")
        [line] = [e["text"] for e in self.record.events_of(KINGS_DAY) if e["kind"] == "tax" and "brings in" in e["text"]]
        self.assertIn(f"brings in 1 coin from the day's work. It now has {STORE['coins'] + 1} coins", line)

    def test_a_single_coin_is_called_a_coin(self):
        running, *_ = self.reign(pay_food=0, pay_coins=1)
        self.assertIn("Cy gets 1 coin from", self.paid(running)[0]["text"])

    def test_the_queen_pays_too_when_giving_the_orders(self):
        running, *_ = self.reign(day=QUEENS_DAY)
        self.assertEqual([(e["speaker"], e["data"]["name"]) for e in self.paid(running)], [("Ben", "Cy"), ("Ben", "Dee")])
        self.assertTrue(any("As queen you may promise pay" in prompt for _, prompt in running.ask.seen))

    def test_the_pay_holds_when_the_ruler_steps_down_that_day(self):
        for day, ruler in ((KINGS_DAY, "Ada"), (QUEENS_DAY, "Ben")):
            self.setUp()
            running, _, after = self.reign(day=day, initiative=lambda role, _: "renounce office" if speaker(role) == ruler else "none")
            self.assertNotIn(ruler, realm.rulers(after))
            self.assertEqual([e["data"]["name"] for e in self.paid(running)], ["Cy", "Dee"])

    def test_an_elected_leader_cannot_pay_this_way(self):
        town = realm.end(self.crowned().town)
        town = replace(town, day=10, law=replace(town.law, leader="Ada"))
        self.assertEqual(royal_pay.question(town, 3), ("", {}))

    def test_a_day_of_food_for_the_town_always_stays(self):
        town = replace(self.crowned().town, day=KINGS_DAY, store={"food": 2 * len(NAMES) + 4, "coins": 2 * len(NAMES) + 7})
        self.assertEqual(royal_pay.most(town, 3), {"food": 1, "coins": 2})
        self.assertEqual(royal_pay.most(replace(town, store={"food": 5}), 3), {})

    def promised(self, pay, workers=2, **change):
        running = Day(replace(self.crowned().town, day=KINGS_DAY, store=STORE, **change), self.record, None)
        royal_pay.promise(running, "Ada", {f"pay_{item}": n for item, n in pay.items()}, workers)
        return running

    def test_the_pay_is_set_aside_so_nobody_can_buy_it_first(self):
        running = self.promised({"food": 2, "coins": 5})
        self.assertEqual((running.town.store["food"], running.town.store["coins"]), (86, 50))
        running.town, running.obeyed = replace(running.town, store={"food": 0, "coins": 0}), ("Cy",)       # the rest is sold out
        royal_pay.settle(running, {"Cy"})
        self.assertEqual(running.town.person("Cy").items["food"], 11)
        self.assertEqual((running.town.store["food"], running.town.store["coins"]), (2, 5))       # what nobody earned

    def test_the_crown_leaves_the_coins_that_help_people_buy_supper(self):
        town = self.crowned().town
        town = replace(town, day=KINGS_DAY, store={"food": 90, "coins": 30})
        for use in taxes.SPENDING:       # the same limit whatever the tax pays for, so changing that in the same answer cannot cut the promise
            self.assertEqual(royal_pay.most(replace(town, society={**town.society, "spending": use}), 3)["coins"], (30 - 2 * len(NAMES)) // 3)

    def test_an_order_that_pays_for_supper_cannot_be_turned_down_for_hunger(self):
        town = self.crowned().town
        cy = town.person("Cy")
        town = replace(town.with_person(replace(cy, items={**cy.items, "food": 0})), weather="clear")
        self.assertTrue(supper.is_fair_refusal(town, "Cy", "cut timber", "forage"))
        self.assertFalse(supper.is_fair_refusal(town, "Cy", "cut timber", "forage", {"food": 3}))
        self.assertNotIn("fair reason", prompts.order_received("Ada", "cut timber", {"food": 2}, "king", {"food": 3}))

    def test_the_town_hears_that_either_ruler_may_pay(self):
        town = self.crowned().town
        self.assertIn("may pay for the work", realm.described(town))
        self.assertIn("may pay for the work", realm.described(kill(town, "Ada")))
        self.assertNotIn("may pay for the work", realm.described(kill(town, "Ada", "Ben")))

    def test_ordered_work_that_could_not_be_done_is_not_paid(self):
        running = self.promised({"coins": 5}, workers=1)
        running.obeyed = ("Cy",)
        royal_pay.settle(running, set())
        self.assertEqual((running.heard, running.town.store), ((), STORE))


if __name__ == "__main__":
    unittest.main()
