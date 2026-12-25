"""The kingdom: how it begins, who holds which seat, who decides, and how it ends."""
import unittest
from dataclasses import replace

from tests.fake_model import FakeModel, speaker
from tests.test_government import kill
from town import observer, offices, prompts, realm, royals
from town.day import Day
from town.government import holder, in_power, leader_needed, may_rally
from town.justice import may_be_tried
from town.people import starting_town
from town.record import Record, snapshot
from town.world import Law, Person, town_from_dict, town_to_dict

NAMES = ["Ada", "Ben", "Cy", "Dee", "Eli", "Fay", "Gus", "Hal", "Ivy", "Jo", "Kit"]
LAW = {"food_share": 1, "timber_share": 0, "tax": 1, "store_for": "anyone", "rule": "none", "title": "Fair"}


def town_of(names=NAMES, day=9):
    start = starting_town()
    people = tuple(replace(start.people[0], name=name, partner="", items={"food": 9, "timber": 9, "coins": 9}) for name in names)
    return replace(start, people=people, day=day, law=Law("Ada", "Old law", leader="Kit", day=1, posts={"storekeeper": ("Jo", "Keeper")}))


class Kingdom(unittest.TestCase):
    def setUp(self):
        self.record = Record(":memory:")

    def day(self, town, **special):
        day = Day(town, self.record, FakeModel(**special))
        return day

    def due(self, names=NAMES):
        town = town_of(names)
        return replace(town, society={**town.society, "kingdom_from": 1})

    def crowned(self, names=NAMES, **special):
        day = self.day(self.due(names), **{"king": "Ada", "queen": "Ben", **special})
        self.assertTrue(royals.morning(day))
        return day

    def test_the_town_votes_once_and_every_seat_is_filled(self):
        day = self.crowned()
        town, crown = day.town, realm.of(day.town)
        self.assertEqual((crown["king"], crown["queen"]), ("Ada", "Ben"))
        self.assertEqual(len(realm.council(town)), 4)
        self.assertEqual(set(town.law.posts), {"storekeeper", "secretary"})
        seats = ["Ada", "Ben", *realm.council(town), *(name for name, _ in town.law.posts.values())]
        self.assertEqual(len(set(seats)), 8)
        self.assertEqual(realm.empty_seats(town), [])
        self.assertNotIn("kingdom_from", town.society)

    def test_no_election_is_held_in_a_kingdom(self):
        day = self.crowned()
        day.day = 30
        before = len(day.heard)
        offices.elect(day)
        self.assertEqual(day.town.voted_on, 30)
        self.assertNotIn("Election today", " ".join(list(day.heard)[before:]))

    def test_it_waits_for_its_day_and_for_enough_people(self):
        later = replace(self.due(), society={**self.due().society, "kingdom_from": 99})
        self.assertFalse(royals.morning(self.day(later)))
        self.assertFalse(royals.morning(self.day(self.due(NAMES[:4]))))

    def test_one_person_cannot_win_both_thrones(self):
        (king, queen), _ = realm.pick_rulers([("Ada", "Ada"), ("Ada", "Ada"), ("Ben", "Cy")], NAMES, lambda: 0.5)
        self.assertEqual((king, queen), ("Ada", "Cy"))

    def test_a_small_town_has_a_smaller_council_but_every_post(self):
        for count in range(realm.FEWEST, 12):
            town = self.crowned(NAMES[:count]).town
            self.assertEqual(len(realm.council(town)), min(4, count - 4), count)
            self.assertEqual(realm.empty_seats(town), [], count)

    def test_empty_seats_are_filled_the_next_morning(self):
        day = self.crowned()
        lost = realm.council(day.town)[0]
        keeper = day.town.law.posts["storekeeper"][0]
        day.town = kill(day.town, lost, keeper)
        self.assertEqual(sorted(realm.empty_seats(day.town)), ["councillor", "storekeeper"])
        royals.morning(day)
        self.assertEqual(realm.empty_seats(day.town), [])

    def test_a_widowed_ruler_names_another(self):
        day = self.crowned()
        day.town = kill(day.town, "Ada")
        day.ask = FakeModel(choose="Kit")
        royals.morning(day)
        self.assertEqual(set(realm.rulers(day.town)), {"Kit", "Ben"})
        self.assertEqual(realm.of(day.town)["king"], "Kit")

    def test_a_grown_child_inherits_when_both_are_gone(self):
        day = self.crowned()
        town = replace(day.town, lineage={"Kit": ("Ada", "Ben")})
        self.assertEqual(realm.heir_of(kill(town, "Ada", "Ben")), "Kit")
        self.assertEqual(realm.heir_of(kill(day.town, "Ada", "Ben")), realm.council(day.town)[0])
        day.town = kill(town, "Ada", "Ben")
        royals.morning(day)
        self.assertEqual(realm.of(day.town)["king"], "Kit")
        self.assertEqual(len(realm.rulers(day.town)), 2)
        self.assertEqual(realm.empty_seats(day.town), [])

    def test_the_kingdom_ends_when_too_few_are_left(self):
        day = self.crowned()
        day.town = kill(day.town, *NAMES[4:])
        self.assertFalse(royals.morning(day))
        self.assertIsNone(realm.of(day.town))
        self.assertTrue(leader_needed(day.town, day.day))

    def test_king_and_queen_take_turns_at_giving_orders(self):
        town = self.crowned().town
        self.assertEqual({holder(replace(town, day=d), "leader") for d in (10, 11)}, {"Ada", "Ben"})
        self.assertEqual(in_power(town), ("Ada", "Ben"))

    def meeting(self, day, propose="Ada", votes=None, block="no", rally=()):
        """One meeting where one person proposes a law, and `votes` says yes for those named."""
        council = realm.council(day.town)
        votes = council if votes is None else votes
        special = {**LAW, "speech": lambda role, prompt: f"{speaker(role)} has a view on point {len(prompt)}.",
                   "propose": lambda role, _: "yes" if speaker(role) == propose else "no",
                   "plan_1": lambda role, _: "yes" if speaker(role) in votes else "no", "block": block,
                   "rally": lambda role, _: "yes" if speaker(role) in rally else "no"}
        day.ask = FakeModel(**special)
        day._meet()
        return day

    def asked(self, day, words):
        return {speaker(role) for role, prompt in day.ask.seen if words in prompt}

    def test_only_the_council_votes_on_a_law(self):
        day = self.crowned()
        council = set(realm.council(day.town))
        self.meeting(day)
        self.assertEqual(self.asked(day, "Vote in secret, yes or no"), council)
        self.assertEqual(day.town.law.title, "Fair")
        self.assertEqual(realm.empty_seats(day.town), [])        # the new law did not empty the posts

    def test_half_of_the_council_is_not_enough(self):
        day = self.crowned()
        self.meeting(day, votes=realm.council(day.town)[:2])
        self.assertIn("plan 1 got 2 of 4", " ".join(day.heard))
        self.assertEqual(day.town.law.title, "Old law")

    def test_either_ruler_can_block_a_law(self):
        for blocker in ("Ada", "Ben"):
            day = self.crowned()
            proposer = realm.council(day.town)[0]
            self.meeting(day, propose=proposer, block=lambda role, _: "yes" if speaker(role) == blocker else "no")
            self.assertEqual(day.town.law.title, "Old law", blocker)
            self.assertIn(f"{blocker} blocks", " ".join(day.heard))
            self.assertIn(f'{blocker} blocked "Fair"', " ".join(day.heard))

    def test_only_the_court_may_propose(self):
        day = self.crowned()
        commoner = realm.without_seat(day.town, "Ada")[0]
        self.meeting(day, propose=commoner)
        self.assertEqual(day.town.law.title, "Old law")
        self.assertIn(commoner, self.asked(day, "Only the crown and the council may propose laws"))

    def test_more_than_half_of_the_town_ends_the_kingdom(self):
        day = self.crowned()
        self.assertTrue(may_rally(day.town, day.day))
        rebels = [name for name in NAMES if name not in ("Ada", "Ben")]
        self.meeting(day, rally=rebels[:5])
        self.assertIsNotNone(realm.of(day.town))
        self.meeting(day, rally=rebels[:6])
        self.assertIsNone(realm.of(day.town))
        self.assertEqual((day.town.law.leader, day.town.law.posts), (None, {}))
        self.assertTrue(leader_needed(day.town, day.day + 1))

    def test_the_crown_stands_above_the_courts(self):
        town = self.crowned().town
        self.assertFalse(may_be_tried(town, "Ada", 20))
        self.assertTrue(may_be_tried(town, realm.council(town)[0], 20))

    def test_a_councillor_who_must_take_a_post_leaves_the_council(self):
        day = self.crowned(NAMES[:8])
        day.town = kill(day.town, *(name for name, _ in day.town.law.posts.values()))
        royals.morning(day)
        posts = {name for name, _ in day.town.law.posts.values()}
        self.assertEqual(len(posts), 2)
        self.assertFalse(posts & set(realm.council(day.town)))
        self.assertEqual(realm.empty_seats(day.town), [])

    def test_an_order_lapses_when_the_ruler_who_gave_it_steps_down(self):
        day = self.crowned()
        chief = holder(replace(day.town, day=11), "leader")       # the day it plays
        day = self.day(replace(day.town, day=10), person_1="Dee", initiative=lambda role, _: "renounce office" if speaker(role) == chief else "none")
        day.live()
        self.assertNotIn(chief, realm.rulers(day.town))
        other, = realm.rulers(day.town)
        self.assertNotRegex(" ".join(prompt for _, prompt in day.ask.seen), f"{other}, the (king|queen), has ordered you")

    def test_nobody_is_said_to_rule_when_both_thrones_are_empty(self):
        said = realm.described(kill(self.crowned().town, "Ada", "Ben"))
        self.assertIn("Both thrones are empty", said)
        self.assertNotIn("None", said)

    def test_a_ruler_can_give_up_the_throne(self):
        day = self.crowned()
        day.town = realm.renounce(day.town, "Ada")
        self.assertEqual(realm.rulers(day.town), ("Ben",))
        self.assertEqual(day.town.law.leader, "Ben")

    def test_everyone_is_told_the_new_order_and_no_election_day(self):
        town = self.crowned().town
        said = prompts.situation(town, 12)
        self.assertIn("kingdom since day", said)
        self.assertIn("more than half of the council", said)
        self.assertNotIn("up for election", said)
        self.assertNotIn("elected leader", said)

    def test_voters_on_the_crowning_day_hear_of_no_election_or_elected_leader(self):
        self.assertNotIn("kingdom", prompts.situation(self.due(), 0))        # its day has not come
        said = prompts.situation(self.due(), 1)
        self.assertIn("Today the town becomes a kingdom", said)
        self.assertNotIn("up for election", said)

    def test_a_kingdom_survives_saving_and_shows_on_the_page(self):
        town = self.crowned().town
        self.assertEqual(realm.of(town_from_dict(town_to_dict(town))), realm.of(town))
        self.assertEqual(snapshot(town)["realm"]["king"], "Ada")
        self.assertNotIn("realm", snapshot(town_of()))

    def test_an_announcement_begins_it_and_only_the_clerk_knows_when(self):
        self.record.post_notice("The town will become a kingdom in two days.")
        town = town_of()
        day = self.day(town, kingdom="yes", kingdom_in_days=2)
        day.live()
        self.assertIn("kingdom_from", day.town.society)
        self.assertNotIn("kingdom_from", str(snapshot(day.town)))
        for viewer in ("", "Cy", "*"):
            self.record.db.commit()
            self.assertNotIn("kingdom_from", str(observer.read(self.record, {"viewer": [viewer]})))
        secret = self.record._rows("SELECT private FROM events WHERE text LIKE '%become a kingdom on day%'")
        self.assertTrue(secret and all(row["private"] for row in secret))


if __name__ == "__main__":
    unittest.main()
