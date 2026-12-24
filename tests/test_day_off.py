"""Every 7th day nobody has to work: people talk, trade and plan."""
import unittest
from dataclasses import replace

from tests.fake_model import FakeModel, speaker
from tests.test_day import DayTests, only
from tests.test_needs import RICH, owning
from town import prompts
from town.people import starting_town
from town.world import Law, is_day_off


class DayOff(DayTests):
    def spend(self, town=None, **answers):
        town = town or owning(starting_town(), Odo=RICH, Wren=RICH, Tamsin=RICH)
        town = replace(town, day=6, voted_on=6, law=Law("x", "Old", leader="Wren", day=1))
        return self.live(town, FakeModel(**answers))

    def kinds(self):
        return {e["kind"] for e in self.record.events_of(7)}

    def test_nobody_meets_orders_or_works(self):
        after = self.spend(propose="yes", person_1="Odo", job_1="farm", work="farm")
        self.assertIn("day_off", self.kinds())
        self.assertFalse(self.kinds() & {"clerk", "proposal", "order", "count", "thought"})
        self.assertTrue(all("rest" in r["did"] for r in self.events("work", 7)[0]["data"]))
        self.assertEqual((after.day, after.person("Odo").items["coins"]), (7, RICH["coins"]))

    def test_people_talk_and_are_answered_and_grow_closer(self):
        after = self.spend(talk_to=only("Odo", "Wren", "everyone"))
        said = [(e["speaker"], e["text"][:9]) for e in self.events("speech", 7)]
        self.assertEqual((said.count(("Odo", "(to Wren)")), said.count(("Wren", "(to Odo) "))), (2, 2))
        self.assertGreater(after.society["minds"]["Wren"]["bonds"]["Odo"]["familiarity"], 0)

    def test_they_can_trade_and_make_plans(self):
        self.spend(trade_with=only("Odo", "Wren", "nobody"), give_item="timber", give_amount=1, get_item="food", get_amount=1, accept="yes",
                   initiative=only("Tamsin", "promise to build shelter", "none"), with_person="Odo", within=5)
        self.assertEqual(len(self.events("trade", 7)), 2)
        self.assertEqual(len(self.events("pledge", 7)), 1)

    def test_only_those_in_need_are_offered_work(self):
        self.spend(owning(starting_town(), Odo={"food": 5}, Wren=RICH, Tamsin=RICH), work="cut timber")
        self.assertEqual({e["speaker"] for e in self.events("thought", 7)}, {"Odo"})

    def test_someone_with_a_herb_may_treat_the_dying(self):
        town = owning(starting_town(), Odo=RICH, Wren={**RICH, "herbs": 1}, Tamsin=RICH)
        self.spend(town.with_person(replace(town.person("Odo"), health=2)), work="rest")
        self.assertEqual({e["speaker"] for e in self.events("thought", 7)}, {"Wren"})

    def test_the_ill_may_treat_themselves(self):
        town = owning(starting_town(), Odo=RICH, Wren={**RICH, "herbs": 1}, Tamsin=RICH)
        self.spend(town.with_person(replace(town.person("Wren"), health=2)), work="rest")
        self.assertEqual({e["speaker"] for e in self.events("thought", 7)}, {"Wren"})

    def test_a_choice_that_endangers_someone_brings_a_warning(self):
        town = owning(replace(starting_town(), store={"food": 9}), Odo={"timber": 2, "coins": 9}, Wren=RICH, Tamsin=RICH)
        self.spend(town.with_person(replace(town.person("Odo"), health=2)), work=only("Odo", "make tools", "rest"), ask="nobody")
        kinds = [e["kind"] for e in self.record.events_of(7)]
        self.assertIn("warning", kinds[kinds.index("thought"):])

    def test_a_talk_is_not_remembered_as_an_evening(self):
        after = self.spend(talk_to=only("Odo", "Wren", "everyone"))
        told = str(after.society["minds"]["Wren"]["memories"])
        self.assertIn("Talked on our day off with Odo", told)
        self.assertNotIn("Spent the evening", told)

    def test_people_know_beforehand(self):
        self.assertIn("bring in food and timber for it beforehand", prompts.situation(starting_town(), 5))
        self.assertNotIn("beforehand", prompts.situation(starting_town(), 3))
        self.assertIn("next on day 14", prompts.situation(starting_town(), 8))
        self.assertEqual([d for d in range(1, 22) if is_day_off(d)], [7, 14, 21])

    def test_an_ordinary_day_has_no_free_time(self):
        self.live()
        self.assertEqual(self.events("day_off"), [])
        self.assertFalse(any("day off, with time" in prompt for _, prompt in self.model.seen))


if __name__ == "__main__":
    unittest.main()
