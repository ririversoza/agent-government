"""Cooking, fevers and plagues."""
import unittest
from dataclasses import replace
from unittest.mock import patch

from tests.fake_model import FakeModel, is_townsperson, speaker
from tests.test_day import DayTests
from town import sickness
from town.danger import find_dangers
from town.day import DEATH_WORDS, Day
from town.people import starting_town
from town.prompts import person_role
from town.record import Record
from town.strategy import advice
from town.work import Work, live_day, makes, possible_work, store_queue
from town.world import Law, town_from_dict, town_to_dict


def NEVER():
    return 1.0


def with_person(town, name, **changes):
    return town.with_person(replace(town.person(name), **changes))


def ill(name="Odo", illness=sickness.PLAGUE, **changes):
    town = replace(starting_town(), day=5)
    return with_person(town, name, **{"ill": illness, "ill_nights": sickness.ILLNESSES[illness].nights, **changes})


class Cooking(unittest.TestCase):
    def night(self, items, store=None):
        town = with_person(replace(starting_town(), store=store or {}), "Odo", items=items)
        town, reports, _ = live_day(town, "clear", {}, NEVER)
        return town.person("Odo"), reports[1], town.store

    def test_a_meal_burns_two_timber(self):
        odo, report, _ = self.night({"food": 5, "timber": 5})
        self.assertEqual((report.ate, odo.items["food"], odo.items["timber"]), (2, 3, 3))

    def test_food_without_fuel_is_not_eaten_and_nothing_is_burned(self):
        odo, report, _ = self.night({"food": 5, "timber": 1})
        self.assertEqual((report.ate, odo.items["food"], odo.items["timber"], odo.health), (0, 5, 1, 8))
        self.assertIn("had food but no timber to cook it", report.text())

    def test_missing_fuel_is_bought_from_the_store(self):
        odo, report, store = self.night({"food": 5, "timber": 1, "coins": 3}, {"timber": 9})
        self.assertEqual((report.ate, odo.items["timber"], odo.items["coins"], store["timber"]), (2, 0, 2, 8))

    def test_nobody_buys_fuel_with_nothing_to_cook(self):
        for coins, store in ((9, {"timber": 9}), (2, {"timber": 9, "food": 9})):
            odo, report, left = self.night({"coins": coins}, store)
            self.assertEqual((report.ate, odo.items["coins"], left["timber"]), (0, coins, 9))

    def test_nobody_buys_fuel_for_food_that_others_get_first(self):
        town = replace(starting_town(), store={"food": 1, "timber": 4})
        for name, health, items in (("Tamsin", 1, {"coins": 3}), ("Odo", 2, {"coins": 3}), ("Wren", 2, {"food": 2, "coins": 2})):
            town = with_person(town, name, health=health, items=items)
        after, reports, _ = live_day(town, "clear", {}, NEVER)
        self.assertEqual([r.ate for r in reports], [1, 0, 2])
        self.assertEqual((after.store["timber"], after.person("Wren").health), (0, 3))
        self.assertEqual(sum(p.items.get("coins", 0) for p in after.people) + after.store["coins"], 8)
        served, reports, _ = live_day(with_person(replace(town, store={"food": 2, "timber": 4}), "Tamsin", health=9), "clear", {}, NEVER, ("Odo",))
        self.assertEqual((reports[1].ate, reports[0].ate, served.person("Tamsin").items["coins"]), (1, 0, 3))       # Wren took the last timber, so Tamsin keeps the coins

    def test_nobody_barred_from_the_store_is_told_to_buy_there(self):
        town = with_person(replace(starting_town(), day=1, store={"timber": 9}, law=Law("x", "x", store_for="givers", day=1)), "Odo", items={"food": 9})
        self.assertIn("give something to the store first", person_role(town.person("Odo"), town, 1))
        self.assertIn("buy it there tonight", person_role(replace(town.person("Odo"), given=1), town, 1))

    def test_a_frost_warning_asks_for_no_more_timber_than_is_needed(self):
        town = with_person(starting_town(), "Odo", items={"food": 9}, health=2)
        self.assertNotIn("1 timber to burn", find_dangers(town, "frost")[0].text())

    def test_having_food_but_no_fuel_is_warned_about(self):
        town = with_person(starting_town(), "Odo", items={"food": 9}, health=2)
        [danger] = find_dangers(town, "clear")
        self.assertEqual((danger.name, danger.today), ("Odo", True))
        self.assertIn("no timber to cook with", danger.text())

    def test_the_queue_for_food_leaves_out_those_who_cannot_cook(self):
        town = with_person(replace(starting_town(), store={"food": 1}), "Odo", items={"coins": 9})
        self.assertEqual(store_queue(town, "clear", {}, NEVER)[0], {})

    def test_work_advice_sees_an_empty_woodpile(self):
        record = Record(":memory:")
        self.addCleanup(record.close)
        town = Day(record.load_town(starting_town), record, FakeModel()).live()
        town = replace(with_person(town, "Odo", items={"food": 20, "timber": 0}), weather="clear")
        self.assertEqual(advice(town, town.person("Odo"), possible_work(town.person("Odo"), town, "clear"))[0], "cut timber")


class Illness(unittest.TestCase):
    def test_an_illness_takes_health_each_night_and_then_ends(self):
        for illness, health in ((sickness.FEVER, 7), (sickness.PLAGUE, 2)):
            town = replace(ill(illness=illness), store={"food": 99, "timber": 99})
            for _ in range(sickness.ILLNESSES[illness].nights):
                town = with_person(town, "Odo", items={"food": 9, "timber": 9})
                town, _, _ = live_day(town, "clear", {}, NEVER)
            self.assertEqual((town.person("Odo").health, town.person("Odo").ill), (health, ""))
            self.assertEqual(town.person("Odo").plague_safe_until, 45 if illness == sickness.PLAGUE else 0)

    def test_a_doctor_cures_and_anyone_else_only_shortens(self):
        for healer, nights in (("Wren", 0), ("Tamsin", 1)):      # one more night then passes
            town = with_person(ill(), "Tamsin", items={"herbs": 1, "food": 9, "timber": 9})
            after, _, _ = live_day(town, "clear", {healer: Work("heal", "Odo")}, NEVER)
            self.assertEqual(after.person("Odo").ill_nights, nights, healer)
            self.assertIn("cures" if healer == "Wren" else "shortens",
                          possible_work(town.person(healer), town, "clear")["heal Odo"][1])

    def test_a_cure_does_not_change_the_days_output_whoever_is_seen_first(self):
        town = ill(illness=sickness.FEVER)
        works = {"Wren": Work("heal", "Odo"), "Odo": Work("cut timber")}
        for people in (town.people, town.people[::-1]):
            after, reports, _ = live_day(replace(town, people=people), "clear", works, NEVER)
            self.assertEqual((next(r.produced for r in reports if r.name == "Odo"), after.person("Odo").ill), (3, ""))

    def test_invented_plague_deaths_are_refused(self):
        for text in ("Odo was claimed by a fever", "Plagues claim two", "The plague has claimed Odo"):
            self.assertTrue(DEATH_WORDS.search(text), text)
        for text in ("Odo has a fever", "Odo claims the plague is a lie"):
            self.assertFalse(DEATH_WORDS.search(text), text)

    def test_the_ill_get_half_as_much_done(self):
        town = ill()
        self.assertEqual((makes(starting_town().person("Odo"), "cut timber", town, "clear"),
                          makes(town.person("Odo"), "cut timber", town, "clear")), (5, 3))

    def test_a_death_from_plague_is_warned_and_named(self):
        town = ill(health=2)
        [danger] = find_dangers(town, "clear")
        self.assertEqual((danger.name, danger.today), ("Odo", True))
        self.assertIn("Cause: the plague. What would help: a doctor", danger.text())
        after, _, _ = live_day(town, "clear", {}, NEVER)
        self.assertEqual(after.dead[0][3], "the plague")
        after, _, _ = live_day(with_person(town, "Odo", items={}), "storm", {}, NEVER)
        self.assertEqual(after.dead[0][3], "hunger, the weather and the plague")

    def test_the_plague_spreads_but_not_to_those_who_had_it(self):
        with patch.object(sickness, "CATCH_IN_TOWN", 1), patch.object(sickness, "MOST_IN_TOWN", 1):
            town, struck = sickness.dawn(with_person(ill(), "Wren", plague_safe_until=9), 6)
        self.assertEqual(struck, ["Tamsin"])

    def test_a_called_plague_strikes_on_its_day_only(self):
        town = sickness.call_plague(replace(starting_town(), day=2), 4)
        self.assertNotIn("plague", [p.ill for p in sickness.dawn(town, 3)[0].people])
        town, struck = sickness.dawn(town, 4)
        self.assertEqual((sum(p.ill == "plague" for p in town.people), town.plagues, town.last_plague), (2, (), 4))
        self.assertEqual(town_from_dict(town_to_dict(town)), town)

    def test_the_same_day_always_goes_the_same_way(self):
        self.assertEqual(sickness.dawn(ill(), 6), sickness.dawn(ill(), 6))

    def test_plagues_are_rare_and_fevers_are_not(self):
        fevers = plagues = 0
        for day in range(30, 2030):
            people = sickness.dawn(replace(starting_town(), day=day), day)[0].people
            fevers += sum(p.ill == "fever" for p in people)
            plagues += any(p.ill == "plague" for p in people)
        self.assertTrue(60 < fevers < 140 and 25 < plagues < 80, (fevers, plagues))


class CalledByTheClerk(DayTests):
    def test_townspeople_see_the_plague_but_never_who_called_it(self):
        self.record.post_notice("A plague is coming to town.")
        town = self.live(model=FakeModel(plague="yes", plague_in_days=0, why="HIDDEN"))
        self.assertEqual(len([e for e in self.events("illness") if e["data"]["illness"] == "plague"]), 2)
        self.assertIn("Lets a plague start on day 1", self.events("secret")[0]["text"])
        told = [role + prompt for role, prompt in self.model.seen if is_townsperson(role)]
        self.assertTrue(any("woken up ill with the plague" in text for text in told))
        for text in told:
            for word in ("HIDDEN", "Lets a plague", "secretly decide", "plague_in_days"):
                self.assertNotIn(word, text)
        self.assertNotIn("plagues", self.record.day()["town"])
        ill_one = next(p for p in town.people if p.ill)
        self.live(town)
        role = next(role for role, _ in self.model.seen if is_townsperson(role) and speaker(role) == ill_one.name)
        self.assertIn("You are ill with the plague. It takes 2 health a night", role)
