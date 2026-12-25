"""Talk around the fire on ordinary nights, and what two people do with an evening together."""
import unittest
from dataclasses import replace

from tests.fake_model import FakeModel, speaker
from tests.test_needs import owning
from tests.test_together import sharing
from town import dealings, evenings, observer, prompts
from town.day import Day
from town.people import starting_town
from town.record import Record
from town.world import Child

FED = {"food": 9, "timber": 9, "coins": 9}


def talk(role, prompt):
    return f"{speaker(role)} has a thought about point {len(prompt)}."


class Evenings(unittest.TestCase):
    def setUp(self):
        self.record = Record(":memory:")
        self.town = sharing(owning(starting_town(), Odo=FED, Wren=FED, Tamsin=FED), "Odo", "Wren")

    def day(self, town=None, **special):
        return Day(town or self.town, self.record, FakeModel(**{"speech": talk, **special}))

    def events(self, *kinds):
        return self.record._rows(f"SELECT kind, speaker, text, private FROM events WHERE kind IN ({','.join('?' * len(kinds))}) ORDER BY id", kinds)

    def test_only_those_who_share_a_fire_talk_there(self):
        day = self.day()
        evenings.supper_talk(day, {"Odo", "Wren"})
        told = self.events("supper", "speech")
        self.assertEqual([e["kind"] for e in told], ["supper", "speech", "speech"])
        self.assertEqual({e["speaker"] for e in told[1:]}, {"Odo", "Wren"})
        self.assertTrue(all(e["text"].startswith("(at the fire)") and not e["private"] for e in told[1:]))

    def test_they_talk_on_ordinary_nights_but_not_after_a_market(self):
        for finished, expected in ((3, 1), (5, 0)):
            self.record = Record(":memory:")
            self.day(replace(self.town, day=finished)).live()
            self.assertEqual(len(self.events("supper")), expected, finished + 1)

    def test_nobody_sits_around_a_fire_that_never_burned(self):
        day = self.day()
        evenings.supper_talk(day, {"Tamsin"})
        self.assertEqual(self.events("supper", "speech"), [])
        cold = replace(owning(self.town, Odo={"food": 9}, Wren={"food": 9}), day=3, store={})
        self.day(cold, work="rest").live()
        self.assertEqual(self.events("supper"), [])

    def test_the_two_of_them_can_read_it_and_nobody_else(self):
        for special in ({"we_do": "counting stars"}, {"we_do": " . "}):
            evenings.together(self.day(**special), "Odo", "Wren")
        for viewer, seen in (("*", 2), ("Odo", 2), ("Wren", 2), ("Tamsin", 0), ("", 0)):
            self.assertEqual(len(observer.events(self.record, viewer, 99, kinds=["evening"])), seen, viewer)
        self.assertEqual(len(observer.events(self.record, "*", 99, kinds=["evening"], speaker="Odo")), 2)
        self.assertEqual(len(observer.events(self.record, "*", 99, kinds=["evening"], speaker="Tamsin")), 0)

    def test_the_talk_comes_before_the_new_home(self):
        town = replace(self.town, evenings={"Odo|Wren": 2}, people=tuple(replace(p, diary=("Day 1: a day.",)) for p in self.town.people))
        day = self.day(town)
        dealings.evening(day, {"Odo": "Wren", "Wren": "Odo", "Tamsin": "nobody"})
        self.assertEqual([e["kind"] for e in self.events("evening", "home")], ["evening", "home"])
        self.assertNotIn("You two share a home", " ".join(prompt for _, prompt in day.ask.seen))

    def test_a_couple_chooses_what_to_do_and_both_speak(self):
        day = self.day(we_do="walking by the river.")
        self.assertEqual(evenings.together(day, "Odo", "Wren"), "walking by the river")
        told, = self.events("evening")
        self.assertTrue(told["private"])
        first, *said = told["text"].split("\n")
        self.assertEqual(first, "Odo and Wren spend the evening together: walking by the river.")
        self.assertEqual({line.split(":")[0] for line in said}, {"Odo", "Wren"})

    def test_what_they_did_is_remembered_by_both_and_told_to_nobody_else(self):
        day = self.day(replace(self.town, people=tuple(replace(p, diary=("Day 1: a day.",)) for p in self.town.people)), we_do="counting stars")
        before = day.heard
        dealings.evening(day, {"Odo": "Wren", "Wren": "Odo", "Tamsin": "nobody"})
        for name in ("Odo", "Wren"):
            self.assertIn("counting stars", day.town.person(name).diary[-1])
        self.assertNotIn("counting stars", day.town.person("Tamsin").diary[-1])
        self.assertEqual(day.heard, before)

    def test_a_silent_model_still_leaves_a_plain_evening(self):
        day = self.day(we_do=" . ")
        self.assertEqual(evenings.together(day, "Odo", "Wren"), "")
        self.assertEqual([e["text"] for e in self.events("evening")], ["Odo and Wren spend the evening together."])

    def test_an_evening_moves_no_goods(self):
        day = self.day(we_do="giving Wren 9 coins")
        before = [p.items for p in day.town.people]
        evenings.together(day, "Odo", "Wren")
        evenings.supper_talk(day, {"Odo", "Wren"})
        self.assertEqual([p.items for p in day.town.people], before)

    def test_those_who_share_a_home_are_reminded_of_it_and_others_get_no_hint(self):
        town = self.town
        for a, b in (("Odo", "Wren"), ("Wren", "Odo")):
            town = town.with_person(replace(town.person(a), partner=b))
        town = replace(town, children=(Child("Pip", 1, ("Odo", "Wren"), "farmer"),))
        self.assertIn("Pip", prompts.together_task(town, "Odo", "Wren")[0])
        self.assertNotIn("home", prompts.together_task(town, "Odo", "Tamsin")[0])


if __name__ == "__main__":
    unittest.main()
