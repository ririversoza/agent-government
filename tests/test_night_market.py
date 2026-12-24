"""Every 3rd evening people put out stalls, browse, haggle and talk."""
import unittest
from dataclasses import replace

from tests.fake_model import FakeModel
from tests.test_day import DayTests, only
from tests.test_needs import owning
from town import observer, prompts
from town.people import starting_town
from town.world import Law, is_market_night

RICH = {"food": 9, "timber": 9, "coins": 9}


class NightMarket(DayTests):
    def hold(self, town=None, day=3, **answers):
        town = town or owning(starting_town(), Odo=RICH, Wren=RICH, Tamsin=RICH)
        town = replace(town, day=day - 1, voted_on=day - 1, law=Law("x", "Old", leader="Wren", day=1), store={})
        return self.live(town, FakeModel(**{"work": "rest", **answers}))

    def visit(self, goods="food", **more):
        """Odo has a stall, and Wren visits it."""
        return dict(sell=only("Odo", goods, "nothing"), amount=2, price=3, price_in="coins", how_many=2, visit=only("Wren", "Odo", "nobody"), **more)

    def items(self, town, name):
        return town.person(name).items

    def test_it_is_every_third_evening(self):
        self.assertEqual([d for d in range(1, 10) if is_market_night(d)], [3, 6, 9])
        self.assertIn("Tonight is the night market", prompts.situation(starting_town(), 3))
        self.assertIn("next on day 6", prompts.situation(starting_town(), 4))
        self.hold(day=4)
        self.assertEqual(self.events("night_market", 4), [])

    def test_buying_at_the_asking_price_needs_no_answer(self):
        after = self.hold(**self.visit(do="buy"))
        sales = self.events("trade", 3)
        self.assertEqual(len(sales), 2)
        self.assertIn("Wren buys 2 food from Odo's stall for 3 coins", sales[0]["text"])
        self.assertEqual(self.items(after, "Wren")["coins"], RICH["coins"] - 6)
        self.assertEqual(self.events("night_market", 3)[-1]["data"], {"open": False, "sales": 2})

    def test_a_stall_never_sells_more_than_it_has(self):
        town = owning(starting_town(), Odo={"food": 3, "timber": 2}, Wren=RICH, Tamsin=RICH)
        self.hold(town, **self.visit(do="buy"))
        self.assertEqual(self.events("stall", 3)[0]["data"]["left"], 1)
        self.assertEqual(len([e for e in self.events("trade", 3) if "stall" in e["text"]]), 1)

    def test_haggling_is_up_to_the_seller(self):
        self.hold(**self.visit(do="haggle", offer=1, accept="no"))
        self.assertEqual(len(self.events("refusal", 3)), 2)
        after = self.hold(**self.visit(do="haggle", offer=1, accept="yes"))
        self.assertEqual(self.items(after, "Wren")["coins"], RICH["coins"] - 2)

    def test_what_someone_cannot_pay_is_refused(self):
        town = owning(starting_town(), Odo=RICH, Wren={"food": 5, "timber": 5, "coins": 1}, Tamsin=RICH)
        after = self.hold(town, **self.visit(do="buy"))
        self.assertEqual(self.events("trade", 3), [])
        self.assertEqual(self.items(after, "Wren")["coins"], 1)

    def test_a_treatment_is_a_contract_paid_when_it_is_done(self):
        town = owning(starting_town(), Odo={**RICH, "herbs": 1}, Wren=RICH, Tamsin=RICH)
        town = town.with_person(replace(town.person("Wren"), health=6))
        after = self.hold(town, **self.visit("a treatment", do="buy"))
        contracts = after.society["contracts"]
        self.assertEqual([(c["by"], c["to"], c["item"], c["pay"], c["due"]) for c in contracts], [("Odo", "Wren", "heal", {"coins": 3}, 4)])
        self.assertEqual(self.items(after, "Wren")["coins"], RICH["coins"])

    def test_people_can_just_talk(self):
        after = self.hold(visit=only("Wren", "Odo", "nobody"), do="chat")
        self.assertEqual(self.events("stall", 3), [])
        self.assertIn("Talked at the night market with Odo", str(after.society["minds"]["Wren"]["memories"]))

    def test_supper_can_be_bought_there(self):
        town = owning(starting_town(), Odo=RICH, Wren={"timber": 4, "coins": 3}, Tamsin=RICH)
        self.hold(town, **self.visit(do="buy"))
        report = {r["name"]: r["ate"] for r in self.events("work", 3)[0]["data"]}
        self.assertEqual(report["Wren"], 2)

    def test_the_page_gets_only_what_happened_at_the_market(self):
        self.hold(**self.visit(do="buy"))
        shown = observer.read(self.record, {"section": ["market"], "day": ["3"]})
        kinds = [e["kind"] for e in shown["rows"]]
        self.assertEqual((shown["day"], shown["days"], shown["open"], kinds[0], kinds[-1]), (3, [3], False, "night_market", "night_market"))
        self.assertEqual(set(kinds), {"night_market", "stall", "trade"})


if __name__ == "__main__":
    unittest.main()
