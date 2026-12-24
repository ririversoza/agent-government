import json
import unittest
from dataclasses import replace

from town.people import LARGEST_TOWN, SMALLEST_TOWN, call_newcomers, starting_town, welcome_newcomers
from town.world import (Law, count_approvals, leading_plans, make_law, runoff_winner, town_from_dict, town_to_dict,
                        voting_method)

NAMES = ["Tamsin", "Odo", "Wren"]
GOOD = {"title": "Share", "method": "majority", "leader": "nobody", "food_share": 2, "timber_share": 0,
        "store_for": "anyone", "rule": "none"}


class Laws(unittest.TestCase):
    def test_leader_only_counts_with_the_leader_method(self):
        self.assertIsNone(make_law("Odo", {**GOOD, "leader": "Odo"}, NAMES, 1).leader)
        self.assertEqual(make_law("Odo", {**GOOD, "method": "leader", "leader": "Wren"}, NAMES, 1).leader, "Wren")

    def test_bad_laws_are_refused(self):
        for bad in ({"title": " "}, {"method": "magic"}, {"food_share": 4}, {"food_share": True}, {"timber_share": -1},
                    {"store_for": "me"}, {"method": "leader", "leader": "nobody"}):
            with self.subTest(bad), self.assertRaises(ValueError):
                make_law("Odo", {**GOOD, **bad}, NAMES, 1)

    def test_a_dead_leader_means_majority_again(self):
        town = replace(starting_town(), law=Law("Odo", "Me", "leader", "Ghost"))
        self.assertEqual(voting_method(town), "majority")
        self.assertEqual(voting_method(replace(town, law=Law("Odo", "Me", "leader", "Odo"))), "leader")


class Votes(unittest.TestCase):
    def test_counting(self):
        self.assertEqual(count_approvals({"a": [True, False], "b": [True, True]}, 2), [2, 1])
        with self.assertRaises(ValueError):
            count_approvals({"a": [True]}, 2)

    def test_majority_and_everyone(self):
        self.assertEqual(leading_plans([1, 1, 1], 3, "majority"), [])
        self.assertEqual(leading_plans([2, 2, 1], 3, "majority"), [0, 1])
        self.assertEqual(leading_plans([2, 1], 4, "majority"), [])
        self.assertEqual(leading_plans([2, 1], 3, "everyone"), [])
        self.assertEqual(leading_plans([3, 1], 3, "everyone"), [0])
        self.assertEqual(leading_plans([], 0, "everyone"), [])

    def test_runoff(self):
        self.assertEqual(runoff_winner({"a": 1, "b": 1, "c": 0}), 1)
        self.assertIsNone(runoff_winner({"a": 0, "b": 1, "c": 2}))


class Saving(unittest.TestCase):
    def test_a_town_survives_being_saved(self):
        town = replace(starting_town(), planned=((3, "frost"),), dead=(("A", "farmer", 1, "hunger"),), topics=("x",),
                       law=Law("Odo", "Me", "leader", "Odo", rule="be kind"))
        town = town.with_person(replace(town.people[0], diary=("Day 1: hi",)))
        self.assertEqual(town_from_dict(json.loads(json.dumps(town_to_dict(town)))), town)

    def test_newcomers_fill_the_town_with_new_names_and_missing_jobs(self):
        town = replace(starting_town(), people=())
        seen = set()
        for day in range(1, 30):
            town, new = welcome_newcomers(replace(town, people=()), day)
            self.assertEqual(len(town.people), SMALLEST_TOWN)
            self.assertEqual({p.job for p in new}, {"farmer", "builder", "doctor"})
            self.assertFalse(seen & {p.name for p in new})
            seen |= {p.name for p in new}
        self.assertEqual(welcome_newcomers(starting_town(), 1), (starting_town(), []))

    def test_people_called_by_the_clerk_arrive_on_their_day(self):
        town, room = call_newcomers(starting_town(), 2, "hunter", "Bo <script>", 4)
        self.assertEqual((room, welcome_newcomers(town, 3)[1]), (2, []))
        town, new = welcome_newcomers(town, 4)
        self.assertEqual([(p.name, p.job, p.arrived) for p in new], [("Bo script", "hunter", 4), ("Bram", "hunter", 4)])
        self.assertEqual(town.coming, ())

    def test_the_town_has_a_size_limit_and_names_are_never_reused(self):
        town, room = call_newcomers(starting_town(), 99, "", "Odo", 1)
        self.assertEqual(room, LARGEST_TOWN - 3)
        self.assertEqual(call_newcomers(town, 1, "", "", 1)[1], 0)
        town, _ = welcome_newcomers(town, 1)
        self.assertEqual(len(set(town.names())), LARGEST_TOWN)
