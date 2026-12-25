import unittest
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory

from tests.simulate import simulate
from town.loop import TownLoop
from town.observer import read
from town.people import starting_town
from town.record import Record


class ObserverTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        folder = TemporaryDirectory()
        cls.addClassCleanup(folder.cleanup)
        cls.path = Path(folder.name) / "town.db"
        simulate(1, 4, cls.path)
        r = Record(cls.path)
        try:
            r.event(4, "whisper", "Tamsin", "a quiet word", "Odo", private=True)
            r.event(4, "truth", "Tamsin", "observer only", private=True)
        finally:
            r.close()

    def view(self, section="overview", **params):
        r = Record(self.path)
        try:
            return read(r, {"section":[section], **{k:[str(v)] for k,v in params.items()}})
        finally:
            r.close()

    def test_the_day_compared_with_keeps_everyones_private_things_private(self):
        for viewer in ("", "Tamsin"):
            seen = self.view(viewer=viewer)["previous_realm"]
            self.assertTrue(seen["people"])
            self.assertTrue(all(set(person) == {"name"} for person in seen["people"]))

    def test_public(self):
        x = self.view(viewer="")
        self.assertFalse(any(e["private"] for e in x["events"]))
        for person in [*x["town"]["people"], *x["previous"].values()]:
            self.assertFalse({"items","instructions","connections","notes","ties"} & person.keys())
        self.assertIsNone(self.view("profile",name="Odo",viewer="Tamsin")["psychology"])
        self.assertEqual(self.view("search",viewer="",kind="truth")["rows"], [])

    def test_whispers_and_truth(self):
        for name in ["Tamsin", "Odo"]:
            self.assertTrue(self.view("search",viewer=name,q="a quiet word")["rows"])
            self.assertFalse(self.view("search",viewer=name,kind="truth")["rows"])
        self.assertFalse(self.view("search",viewer="Wren",q="a quiet word")["rows"])
        self.assertTrue(self.view("search",viewer="*",kind="truth")["rows"])

    def test_history(self):
        x = self.view("profile",name="Odo",day=2)
        self.assertEqual([s["day"] for s in x["psychology"]["timeline"]],[1,2])
        self.assertTrue(all(e["day"]<=2 for e in x["entries"]))
        self.assertFalse(self.view("search",q="a quiet word",day=3)["rows"])
        self.assertEqual(self.view("statistics",day=2)["series"][-1]["day"],2)
        self.assertEqual(set(self.view(day=2)["phases"]),{"Morning","Meeting","Work","Night","Diary"})
        self.assertFalse(self.view(day=0)["community"])

    def test_past_townsfolk_follow_the_chosen_day_and_count_everyone(self):
        r = Record(":memory:")
        self.addCleanup(r.close)
        town = r.load_town(starting_town)
        dead = tuple((f"P{i}", "farmer", 1 if i < 20 else 3, "hunger") for i in range(120))
        r.finish_day(replace(town, day=1), "")
        r.show_day(replace(town, day=3, dead=dead), "Spring")
        r.finish_day(replace(town, day=3, dead=dead), "")
        self.assertEqual((r.past_townsfolk(until=1)["total"], len(r.past_townsfolk(until=1)["people"])), (20, 20))
        self.assertEqual((r.past_townsfolk()["total"], len(r.past_townsfolk()["people"])), (120, 100))
        self.assertEqual(self.view("households")["total"], 0)

    def test_controls(self):
        loop = TownLoop()
        r = loop.record = Record(":memory:")
        self.addCleanup(r.close)
        for mode in ["phase","turn","day"]:
            loop.control(r,dict(mode=mode))
            self.assertFalse(r.is_paused())
            loop._check(mode)
            self.assertTrue(r.is_paused())
        loop.control(r,dict(mode="event",kind="injury",name="Odo"))
        loop._check("event","work",data=[dict(change=-1,name="Wren")])
        self.assertFalse(r.is_paused())
        loop._check("event","work",data=[dict(change=-1,name="Odo")])
        self.assertTrue(r.is_paused())
        loop.control(r,dict(mode="until",day=3))
        loop.today=2
        loop._check("day")
        self.assertFalse(r.is_paused())
        loop.today=3
        loop._check("day")
        self.assertTrue(r.is_paused())
        with self.assertRaises(ValueError):
            loop.control(r,dict(mode="until",day=-1))
