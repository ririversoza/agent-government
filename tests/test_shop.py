"""The common store by day, and its timber for town buildings."""
import unittest
from dataclasses import replace

from tests.fake_model import FakeModel
from tests.test_needs import owning
from tests.test_together import sharing
from town import projects, prompts, shop, supper
from town.day import Day
from town.people import starting_town
from town.record import Record
from town.work import Work, possible_work
from town.world import STORE, Child, Law

FED = {"food": 5, "timber": 5, "coins": 9}


class Shopping(unittest.TestCase):
    def setUp(self):
        self.record = Record(":memory:")
        self.town = replace(owning(starting_town(), Odo=FED, Wren=FED, Tamsin=FED), store={"food": 30, "timber": 30})

    def day(self, town=None, **special):
        return Day(town or self.town, self.record, FakeModel(**special))

    def asking(self, **reply):
        return {"trade_with": "nobody", "give_item": "coins", "give_amount": 0, "get_item": "food", "get_amount": 0, **reply}

    def test_goods_are_theirs_at_once_and_the_coins_go_to_the_town(self):
        day = self.day()
        shop.visit(day, "Odo", self.asking(store_food=2, store_timber=3))
        self.assertEqual({k: day.town.person("Odo").items[k] for k in ("food", "timber", "coins")}, {"food": 7, "timber": 8, "coins": 4})
        self.assertEqual({k: day.town.store[k] for k in ("food", "timber", "coins")}, {"food": 28, "timber": 27, "coins": 5})
        self.assertIn("Odo buys 2 food, 3 timber from the common store for 5 coins.", " ".join(day.heard))

    def test_what_others_need_for_supper_is_kept_back(self):
        town = replace(owning(self.town, Wren={"food": 0, "timber": 0}, Tamsin={"food": 1, "timber": 0}), store={"food": 5, "timber": 5})
        self.assertEqual(shop.for_sale(town, "Odo"), {"food": 2, "timber": 1})
        self.assertEqual(shop.for_sale(town, "Wren"), {"food": 4, "timber": 3})
        self.assertEqual(shop.for_sale(sharing(town, "Odo", "Wren"), "Wren"), {"food": 4, "timber": 3})
        orphan = replace(town, children=(Child("Pip", 1, ("Ghost",), "farmer"),))
        self.assertEqual(shop.for_sale(orphan, "Odo")["food"], 1)

    def test_nobody_can_buy_more_than_they_can_pay_for_or_carry(self):
        day = self.day(owning(self.town, Odo={"coins": 3}))
        shop.visit(day, "Odo", self.asking(store_timber=8))
        self.assertEqual((day.town.person("Odo").items["timber"], day.town.person("Odo").items["coins"]), (3, 0))
        self.assertEqual(shop.for_sale(self.town, "Wren"), {"food": 10, "timber": 10})

    def test_the_law_can_close_it_to_people_who_gave_nothing(self):
        town = replace(self.town, law=Law("Odo", "Givers", store_for="givers"))
        self.assertEqual(shop.for_sale(town, "Odo"), {})
        self.assertNotIn("store_food", prompts.work_task({"rest": (None, "")}, town.person("Odo"), town, ["Wren"])[1])
        self.assertTrue(shop.for_sale(town.with_person(replace(town.person("Odo"), given=1)), "Odo"))

    def test_an_offer_of_coins_to_the_store_is_one_purchase(self):
        reply = self.asking(trade_with=STORE, give_amount=4, get_item="timber", get_amount=4, store_timber=4)
        day = self.day()
        shop.visit(day, "Odo", reply)
        day._offer("Odo", reply)
        self.assertEqual((day.town.person("Odo").items["timber"], day.town.person("Odo").items["coins"]), (9, 5))

    def test_the_store_does_not_swap_goods(self):
        reply = self.asking(trade_with=STORE, give_item="food", give_amount=4, get_item="timber", get_amount=4)
        day = self.day()
        shop.visit(day, "Odo", reply)
        day._offer("Odo", reply)
        self.assertEqual(day.town.person("Odo").items["food"], 5)
        self.assertEqual(day.town.store["timber"], 30)

    def test_nobody_is_sent_to_the_store_by_day_for_goods_it_holds_back(self):
        town = replace(owning(self.town, Odo={"food": 0, "timber": 5, "coins": 5}, Wren={"food": 0, "timber": 5}, Tamsin={"food": 0, "timber": 5}), store={"food": 4, "timber": 0})
        self.assertNotIn("food", shop.for_sale(town, "Odo"))
        self.assertNotIn("when you choose your work", supper.told_to(town, town.person("Odo")))
        self.assertIn("when you choose your work", supper.told_to(replace(town, store={"food": 9}), town.person("Odo")))

    def test_timber_that_a_chosen_job_will_use_is_kept_back_too(self):
        town = replace(owning(self.town, Tamsin={"food": 5, "timber": 2}, Wren={"food": 5, "timber": 5}), store={"food": 0, "timber": 6})
        self.assertEqual(shop.for_sale(town, "Odo")["timber"], 6)
        self.assertEqual(shop.for_sale(town, "Odo", {"Tamsin": Work("make tools")})["timber"], 5)

    def test_upkeep_of_a_building_counts_as_a_job_that_uses_timber(self):
        town = replace(owning(self.town, Odo={"food": 5, "timber": 2}, Wren={"food": 5, "timber": 5}, Tamsin={"food": 5, "timber": 5}), store={"timber": 2})
        town = self.day(town).town
        town = replace(town, society={**town.society, "projects": {"granary": 10}})
        self.assertIn("maintain granary", possible_work(town.person("Odo"), town, "clear"))
        self.assertEqual(shop.for_sale(town, "Wren")["timber"], 2)
        self.assertEqual(shop.for_sale(town, "Wren", {"Odo": Work("maintain granary")}), {})

    def test_nobody_is_promised_timber_that_a_chosen_job_will_need(self):
        town = replace(owning(self.town, Odo={"food": 5, "coins": 5}, Tamsin={"food": 5, "timber": 2}, Wren={"food": 5, "timber": 5}), store={"food": 0, "timber": 2})
        day = self.day(town)
        self.assertIn("when you choose your work", day._as("Odo")())
        day.works = {"Tamsin": Work("make tools")}
        role, (task, fields) = day._as("Odo")(), prompts.work_task({"rest": (None, "")}, town.person("Odo"), town, ["Wren"], works=day.works)
        self.assertNotIn("when you choose your work", role + task)
        self.assertIn("up to 1 timber", task)

    def test_a_job_chosen_by_a_fire_mate_counts_against_the_fire_they_share(self):
        chosen = {"Odo": Work("make tools")}
        def told(odo, store):
            town = replace(sharing(owning(self.town, Odo={"food": 5, "timber": odo}, Wren={"food": 5, "coins": 1}, Tamsin=FED), "Odo", "Wren"), store={"timber": store})
            return [supper.told_to(town, town.person("Wren"), works=works) for works in ({}, chosen)]
        before, after = told(2, 0)
        self.assertIn("your fire has enough timber", before)
        self.assertIn("SHORT OF 1 timber", after)
        before, after = told(1, 1)
        self.assertIn("when you choose your work", before)
        self.assertIn("SHORT OF 2 timber", after)
        self.assertNotIn("when you choose your work", after)

    def test_someone_short_of_two_things_is_not_sent_for_one_that_is_held_back(self):
        town = replace(owning(self.town, Odo={"coins": 9}, Tamsin={"food": 5}, Wren={"food": 5, "timber": 5}), store={"food": 2, "timber": 2})
        self.assertEqual(shop.for_sale(town, "Odo"), {"food": 2})
        self.assertNotIn("when you choose your work", supper.told_to(town, town.person("Odo")))

    def test_an_offer_of_coins_buys_only_what_it_pays_for(self):
        day = self.day()
        shop.visit(day, "Odo", self.asking(trade_with=STORE, give_amount=2, get_amount=10))
        self.assertEqual((day.town.person("Odo").items["coins"], day.town.person("Odo").items["food"]), (7, 7))

    def test_people_can_shop_on_a_working_day_and_on_a_day_off(self):
        for number in (1, 7):
            record = Record(":memory:")
            town = replace(self.town, day=number - 1)
            Day(town, record, FakeModel(store_timber=lambda role, _: 1 if role.startswith("You are Odo,") else 0)).live()
            texts = [e["text"] for e in record.events_of(number) if e["kind"] == "trade"]
            self.assertIn("Odo buys 1 timber from the common store for 1 coin.", texts, number)


class StoreTimberForBuildings(unittest.TestCase):
    def setUp(self):
        self.record = Record(":memory:")
        self.town = replace(owning(starting_town(), Odo=FED, Wren=FED, Tamsin=FED), store={"timber": 50})
        self.day = Day(self.town, self.record, FakeModel())

    def test_the_leader_can_only_send_what_is_spare(self):
        self.assertEqual(projects.spare_timber(self.day.town), 20)
        self.day.town = replace(self.day.town, store={"timber": 33})
        projects.send_from_store(self.day, "Odo", "school", 8)
        self.assertEqual((self.day.town.store["timber"], self.day.town.society["sites"]["school"]["timber"]), (30, 3))
        projects.send_from_store(self.day, "Odo", "school", 8)
        self.assertEqual(self.day.town.store["timber"], 30)

    def test_it_can_finish_a_building_that_only_lacks_timber(self):
        town = self.day.town
        self.day.town = replace(town, society={**town.society, "sites": {"school": {"timber": 0, "help": 8, "by": {"Wren": [0, 8]}, "since": 1}}})
        projects.send_from_store(self.day, "Odo", "school", 20)
        self.assertEqual((self.day.town.store["timber"], self.day.town.society["projects"]["school"]), (42, 60))
        self.assertEqual(self.day.town.society["helpers"]["school"], {"Wren": [0, 8], STORE: [8, 0]})
        self.assertIn("The town has finished its school", " ".join(self.day.heard))

    def test_it_can_repair_a_worn_building_but_not_a_new_one(self):
        self.day.town.society["projects"] = {"bank": 60, "granary": 10}
        projects.send_from_store(self.day, "Odo", "bank", 8)
        projects.send_from_store(self.day, "Odo", "granary", 2)
        self.assertEqual((self.day.town.society["projects"], self.day.town.store["timber"]), ({"bank": 60, "granary": 30}, 48))

    def test_the_leader_is_only_asked_when_there_is_timber_to_spare(self):
        self.assertIn("build_with_store", prompts.orders_task(self.day.town, ["Wren"])[1])
        self.assertNotIn("build_with_store", prompts.orders_task(replace(self.day.town, store={"timber": 30}), ["Wren"])[1])


if __name__ == "__main__":
    unittest.main()
