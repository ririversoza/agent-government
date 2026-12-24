"""Things people do together: shared cooking fires, town buildings and the tax."""
import unittest
from dataclasses import replace

from tests.fake_model import FakeModel
from tests.test_day import DayTests, only
from tests.test_needs import owning
from town import fires, night_market, projects, prompts, supper, taxes
from town.danger import find_dangers
from town.day import Day
from town.people import starting_town
from town.record import Record
from town.work import Work, do_work, live_day, possible_work, would_go_hungry
from town.world import NO_LAW, Law, make_law

FED = {"food": 9, "timber": 9, "coins": 9}
COLD = {"food": 9}


def with_society(town, **society):
    return replace(town, society={**town.society, **society})


def sharing(town, *members):
    for guest in members[1:]:
        town = fires.join(town, guest, members[0])
    return town


class SharedFires(unittest.TestCase):
    def setUp(self):
        self.town = sharing(owning(replace(starting_town(), store={}), Odo={"food": 9, "timber": 2}, Wren=COLD, Tamsin=COLD), "Odo", "Wren", "Tamsin")

    def test_one_fire_feeds_everyone_around_it(self):
        after, reports, _ = live_day(self.town, "clear", {}, lambda: 1)
        self.assertEqual([r.ate for r in reports], [2, 2, 2])
        self.assertEqual(after.person("Odo").items["timber"], 0)
        self.assertEqual(would_go_hungry(sharing(replace(self.town, society={}), "Odo", "Wren")), ["Tamsin"])

    def test_whoever_has_put_in_least_pays_first(self):
        town = owning(self.town, Odo=FED, Wren=FED, Tamsin=FED)
        for _ in range(3):
            town, _, _ = live_day(town, "clear", {}, lambda: 1)
        self.assertEqual([town.person(n).items["timber"] for n in ("Odo", "Wren", "Tamsin")], [7, 7, 7])
        self.assertIn("Odo 2, you 2, Tamsin 2", fires.told_to(town, "Wren"))

    def test_the_timber_is_counted_together(self):
        self.assertEqual(supper.shortage(self.town, "Wren"), {})
        short = owning(self.town, Odo={"food": 9, "timber": 1})
        self.assertEqual(supper.shortage(short, "Wren"), {"timber": 1})
        self.assertEqual(supper.needs(short), "Still short for supper tonight: the fire of Odo and Wren and Tamsin needs 1 timber.")

    def test_fuel_for_a_shared_fire_is_bought_once(self):
        town = replace(owning(self.town, Odo=COLD, Wren={"food": 9, "coins": 5}), store={"timber": 5})
        after, reports, _ = live_day(town, "clear", {}, lambda: 1)
        self.assertEqual((after.store["timber"], after.person("Wren").items["coins"], [r.ate for r in reports]), (3, 3, [2, 2, 2]))

    def test_a_lit_fire_warms_even_those_with_nothing_to_eat(self):
        town = owning(self.town, Tamsin={})
        _, reports, _ = live_day(town, "frost", {}, lambda: 1)
        self.assertEqual({r.name: (r.ate, r.weather_harm) for r in reports}["Tamsin"], (0, 0))

    def test_people_at_a_fire_pay_for_its_fuel_together(self):
        poor = {"food": 9, "coins": 1}
        town = replace(owning(self.town, Odo=poor, Wren=poor, Tamsin=COLD), store={"timber": 5})
        _, reports, _ = live_day(town, "clear", {}, lambda: 1)
        self.assertEqual([r.ate for r in reports], [2, 2, 2])

    def test_someone_who_may_be_outbid_by_their_own_fire_is_warned(self):
        town = owning(self.town, Odo={"timber": 4}, Wren={"timber": 4, "coins": 4}, Tamsin={"timber": 4})
        town = replace(town, store={"food": 4}, law=Law("x", "x", posts={"storekeeper": ("Tamsin", "Keeper")}, day=1))
        town = town.with_person(replace(town.person("Wren"), health=2))
        self.assertEqual([d.today for d in find_dangers(town, "clear") if d.name == "Wren"], [True])

    def test_nobody_sells_the_timber_a_mate_needs(self):
        town = sharing(replace(self.town, society={}), "Odo", "Wren")
        self.assertTrue(supper._leaves_a_mate_hungry(town, "Tamsin", "Odo", {}, {"timber": 2}))
        self.assertFalse(supper._leaves_a_mate_hungry(town, "Tamsin", "Odo", {}, {"food": 1}))
        self.assertTrue(night_market._spoils_supper(town, "Odo", {"timber": 1}, {"coins": 5}))

    def test_spare_coins_pay_for_fuel_before_a_mates_food_money(self):
        town = owning(sharing(replace(self.town, society={}), "Odo", "Wren"), Odo={"food": 5, "coins": 9, "timber": 1}, Wren={"food": 1, "coins": 1})
        town = replace(town.with_person(replace(town.person("Wren"), health=1)), store={"food": 5, "timber": 5})
        _, reports, _ = live_day(town, "clear", {}, lambda: 1)
        self.assertEqual({r.name: r.ate for r in reports if r.name != "Tamsin"}, {"Odo": 2, "Wren": 2})
        alone = replace(owning(self.town, Tamsin={"coins": 3}), society={}, store={"food": 5, "timber": 5})
        self.assertEqual({r.name: r.ate for r in live_day(alone, "clear", {}, lambda: 1)[1]}["Tamsin"], 1)

    def test_a_mate_who_is_about_to_buy_supper_keeps_the_fire(self):
        town = replace(owning(sharing(replace(self.town, society={}), "Odo", "Wren"), Odo={"timber": 2}, Wren={"coins": 4}), store={"food": 6})
        self.assertTrue(night_market._spoils_supper(town, "Odo", {"timber": 2}, {"coins": 3}))
        self.assertFalse(night_market._spoils_supper(owning(town, Odo={"timber": 4}), "Odo", {"timber": 2}, {"coins": 3}))

    def test_asking_for_too_much_still_gets_what_can_be_spared(self):
        town = replace(owning(starting_town(), Odo={"food": 4, "timber": 4}, Wren={"food": 4}, Tamsin={"food": 4, "coins": 9}), store={})
        day = Day(sharing(town, "Odo", "Wren"), Record(":memory:"), FakeModel(ask="Odo", want="timber", want_amount=3, pay_with="nothing", accept="yes"))
        supper.open_market(day, {})
        self.assertEqual((day.town.person("Tamsin").items["timber"], would_go_hungry(day.town)), (2, []))

    def test_a_newcomer_starts_level_with_the_others(self):
        town = owning(sharing(replace(self.town, society={}), "Odo", "Wren"), Odo={"food": 99, "timber": 99}, Wren={"food": 99, "timber": 99}, Tamsin={"food": 99, "timber": 99})
        for _ in range(6):
            town, _, _ = live_day(town, "clear", {}, lambda: 1)
        town = sharing(town, "Odo", "Tamsin")
        for _ in range(6):
            town, _, _ = live_day(town, "clear", {}, lambda: 1)
        self.assertEqual(town.person("Tamsin").items["timber"], 99 - 12 - 4)       # six nights alone, then a third of the fire

    def test_a_deal_with_a_mate_tells_the_right_totals(self):
        town = sharing(replace(self.town, society={}), "Odo", "Wren")
        text = prompts.after_deal(town, town.person("Odo"), {}, {"timber": 2}, "Wren")
        self.assertIn("and 0 timber.", text)
        self.assertIn("share it with you will have 2.", text)

    def test_the_dead_leave_the_fire(self):
        gone = replace(self.town, people=tuple(p for p in self.town.people if p.name != "Odo"))
        self.assertEqual(fires.around(gone, "Wren"), ("Wren", "Tamsin"))
        self.assertEqual(fires.every_fire(replace(gone, people=gone.people[:1])), [(gone.people[0].name,)])

    def test_danger_counts_the_fire_as_it_really_is(self):
        town = sharing(Day(replace(self.town, society={}), Record(":memory:"), FakeModel()).town, "Odo", "Wren")
        weak = town.with_person(replace(town.person("Wren"), health=1))
        self.assertEqual([d.today for d in find_dangers(weak, "clear") if d.name == "Wren"], [False])       # tomorrow the wood is gone
        spent = find_dangers(weak, "clear", {"Odo": Work("make tools")})
        self.assertEqual([(d.today, d.needs_timber) for d in spent if d.name == "Wren"], [(True, True)])

    def test_using_up_the_fires_timber_is_warned_about(self):
        town = sharing(Day(replace(self.town, society={}), Record(":memory:"), FakeModel()).town, "Odo", "Wren")
        jobs = possible_work(town.person("Odo"), town, "clear")
        self.assertIn("leaves everyone at your fire 1 timber", jobs["make tools"][1])


class AskingToShare(DayTests):
    def test_someone_asks_and_is_let_in(self):
        after = self.live(model=FakeModel(cook_with=only("Wren", "Odo", "nobody"), accept="yes"))
        self.assertEqual(fires.around(after, "Wren"), ("Odo", "Wren"))
        self.assertIn("Wren now cooks on one fire with Odo", self.events("fire")[0]["text"])

    def test_the_host_may_say_no(self):
        after = self.live(model=FakeModel(cook_with=only("Wren", "Odo", "nobody"), accept="no"))
        self.assertEqual(fires.around(after, "Wren"), ("Wren",))
        self.assertIn("Odo refused", self.events("fire")[0]["text"])

    def test_a_fire_has_room_for_four(self):
        model = FakeModel(cook_with=lambda role, prompt: "nobody", accept="yes")
        town = starting_town(people=6)
        names = town.names()
        full = sharing(town, *names[:4])
        self.live(full, model)
        asked = [role for role, prompt in model.seen if "cook_with:" in prompt]
        self.assertEqual(len(asked), 2)

    def test_only_the_host_can_send_others_away(self):
        town = sharing(starting_town(), "Odo", "Wren", "Tamsin")
        self.assertEqual(fires.choices(town, "Wren"), ["stay", "cook alone"])
        after = self.live(town, FakeModel(fire=only("Odo", "send Wren away", "stay")))
        self.assertEqual(fires.around(after, "Odo"), ("Odo", "Tamsin"))
        self.assertIn("sends Wren away", self.events("fire")[-1]["text"])


class TownBuildings(DayTests):
    def test_eight_timber_and_eight_help_from_anyone_make_a_building(self):
        town = owning(starting_town(), Odo=FED, Wren=FED, Tamsin=FED)
        town, timber, help, done = projects.add(town, "Odo", "bank", 5, 4)
        self.assertEqual((timber, help, done, projects.progress(town, "bank")), (5, 4, False, "5 of 8 timber and 4 of 8 help"))
        town, timber, help, done = projects.add(town, "Wren", "bank", 9, 9)
        self.assertEqual((timber, help, done), (3, 4, True))
        self.assertEqual((town.society["projects"], town.society["sites"]), ({"bank": 60}, {}))
        bank = projects.overview(town.society)[0]
        self.assertEqual((bank["days_left"], bank["by"]), (60, {"Odo": [5, 4], "Wren": [3, 4]}))
        self.assertEqual(town.person("Wren").items["timber"], 6)

    def test_an_evening_of_help_and_what_the_tax_pays(self):
        town = replace(owning(starting_town(), Odo=FED, Wren=FED, Tamsin=FED), store={"coins": 9})
        after = self.live(town, FakeModel(work="rest", project=only("Wren", "bank", "none"), project_timber=2, project_help="yes", project_reason="We need a safe place for coins"))
        self.assertIn("Wren adds 2 timber and an evening's help to the bank. It has 2 of 8 timber and 1 of 8 help. The tax pays them 3 coins. Wren: We need a safe place for coins", self.events("project")[0]["text"])
        self.assertEqual((after.person("Wren").items["coins"], after.store["coins"]), (12, 6))

    def test_nobody_can_give_timber_they_do_not_have(self):
        town = owning(starting_town(), Odo=FED, Wren={"food": 9}, Tamsin=FED)
        self.live(town, FakeModel(work="rest", project=only("Wren", "bank", "none"), project_timber=5))
        self.assertEqual(self.events("project"), [])

    def test_the_last_help_finishes_it_and_everyone_hears(self):
        town = with_society(owning(starting_town(), Odo=FED, Wren=FED, Tamsin=FED), projects={}, sites={"bank": {"timber": 8, "help": 6, "by": {"Odo": [8, 6]}, "since": 1}})
        after = self.live(town, FakeModel(work=only("Tamsin", "build bank", "rest")))
        self.assertIn("The town has finished its bank", self.events("built")[0]["text"])
        self.assertIn("bank", after.society["projects"])

    def test_a_worn_building_can_be_repaired(self):
        town = with_society(owning(starting_town(), Odo=FED), projects={"bank": 10, "school": 50}, sites={})
        self.assertIn("bank", projects.open_to_help(town))
        self.assertNotIn("school", projects.open_to_help(town))
        town, timber, _, _ = projects.add(town, "Odo", "bank", 3, 1)
        self.assertEqual((timber, town.society["projects"]["bank"]), (3, 40))

    def test_only_people_with_supper_are_asked_to_think_of_buildings(self):
        town = Day(owning(starting_town(), Odo=FED, Wren=COLD, Tamsin=FED), self.record, FakeModel()).town
        self.assertIn("think further ahead", prompts.building_talk(town, "Odo"))
        self.assertEqual(prompts.building_talk(town, "Wren"), "")

    def test_everyone_is_told_what_buildings_are_for(self):
        told = prompts.situation(starting_town(), 1)
        for why in projects.WHY.values():
            self.assertIn(why, told)


class Tax(DayTests):
    def worked(self, coins, law=NO_LAW):
        town = replace(owning(starting_town(), Odo={"coins": coins}), law=law, store={})
        after, *_ = do_work(town, {"Odo": Work("farm")}, "clear", lambda: 1)
        return after.person("Odo").items["coins"], after.store.get("coins", 0)

    def test_it_takes_a_coin_from_the_wage_but_not_from_the_poor(self):
        self.assertEqual([self.worked(c) for c in (0, 2, 3, 9)], [(2, 0), (4, 0), (4, 1), (10, 1)])
        self.assertEqual(self.worked(9, Law("x", "x", tax=0)), (11, 0))
        self.assertEqual(self.worked(3, Law("x", "x", tax=2)), (4, 1))

    def test_a_law_can_change_it(self):
        plan = {"title": "Low tax", "food_share": 0, "timber_share": 0, "store_for": "anyone", "rule": "", "tax": 0}
        self.assertEqual(make_law("Odo", plan, 1).tax, 0)
        with self.assertRaises(ValueError):
            make_law("Odo", {**plan, "tax": 3}, 1)

    def test_the_leader_decides_what_it_pays_for(self):
        town = replace(owning(starting_town(), Odo=FED, Wren=FED, Tamsin=FED), voted_on=1, day=1, law=replace(NO_LAW, leader="Odo"))
        after = self.live(town, FakeModel(spend_tax=taxes.SUPPER))
        self.assertEqual(taxes.spending(after), taxes.SUPPER)
        self.assertIn("Odo decides that the tax now pays for supper", self.events("tax", 2)[0]["text"])

    def test_it_can_help_the_hungry_buy_supper(self):
        town = with_society(replace(owning(starting_town(), Odo=FED, Wren=COLD, Tamsin=FED), store={"coins": 5}), spending=taxes.SUPPER)
        self.live(town, FakeModel(work="rest", leader="Odo", spend_tax=taxes.SUPPER))
        self.assertTrue(any("Wren gets 2 coins" in e["text"] for e in self.events("tax")))

    def test_help_with_supper_is_given_once_for_each_fire(self):
        town = with_society(replace(owning(starting_town(), Odo=COLD, Wren=COLD, Tamsin=COLD), store={"coins": 4, "timber": 9}), spending=taxes.SUPPER)
        after = self.live(sharing(town, "Odo", "Wren"), FakeModel(work="rest", leader="Odo", spend_tax=taxes.SUPPER, fire="stay", cook_with="nobody"))
        self.assertEqual({a["name"]: a["ate"] for a in self.events("work")[0]["data"]}, {"Odo": 2, "Wren": 2, "Tamsin": 2})
        self.assertEqual(after.day, 1)

    def test_voters_know_that_supper_is_safe_and_which_plan_is_theirs(self):
        model = FakeModel(propose=only("Wren", "yes"), timber_share=2)
        self.live(model=model)
        ballots = [(role, prompt) for role, prompt in model.seen if "Vote in secret, yes or no" in prompt]
        self.assertTrue(all("after setting aside tonight's supper" in prompt for _, prompt in ballots))
        self.assertEqual([role.startswith("You are Wren") for role, prompt in ballots if "You proposed plan 1 yourself" in prompt], [True])


class Appeal(DayTests):
    def appeal(self, coins, *asking, food=1):
        town = replace(owning(starting_town(), Odo={"food": 5}, Wren={"food": 4}, Tamsin={"food": food}), store={"coins": coins})
        day = Day(town, self.record, FakeModel())
        taxes.hear_appeals(day, dict.fromkeys(asking, "food"))
        return [day.town.person(n).items["food"] for n in ("Odo", "Wren", "Tamsin")], day.town.store["coins"]

    def test_two_people_and_more_than_ten_coins_feed_everyone_with_little(self):
        self.assertEqual(self.appeal(11, "Wren", "Odo"), ([5, 6, 3], 1))
        self.assertEqual(self.appeal(10, "Wren", "Odo"), ([5, 4, 1], 10))
        self.assertEqual(self.appeal(30, "Wren"), ([5, 4, 1], 30))
        self.assertEqual(self.appeal(30), ([5, 4, 1], 30))

    def test_timber_is_a_separate_appeal(self):
        def ask(coins, **wanted):
            town = replace(owning(starting_town(), Odo={"timber": 5}, Wren={"timber": 1}, Tamsin={"food": 9}), store={"coins": coins})
            day = Day(town, self.record, FakeModel())
            taxes.hear_appeals(day, wanted)
            return [(day.town.person(n).items.get("food", 0), day.town.person(n).items.get("timber", 0)) for n in ("Odo", "Wren", "Tamsin")], day.town.store["coins"]
        self.assertEqual(ask(11, Odo="timber", Wren="both"), ([(0, 5), (0, 3), (9, 2)], 1))
        self.assertEqual(ask(25, Odo="both", Wren="both"), ([(2, 5), (2, 3), (9, 2)], 5))
        self.assertEqual(ask(20, Odo="both", Wren="both"), ([(2, 5), (2, 1), (9, 0)], 10))       # only enough for food
        self.assertEqual(ask(99, Odo="food", Wren="timber"), ([(0, 5), (0, 1), (9, 0)], 99))

    def test_people_ask_at_the_meeting_and_everyone_hears(self):
        town = replace(owning(starting_town(), Odo=FED, Wren=COLD, Tamsin={"timber": 9}), store={"coins": 20})
        self.live(town, FakeModel(work="rest", appeal=only("Tamsin", "food", "no")))
        self.assertIn("At least 2 people must ask", self.events("appeal")[0]["text"])

    def test_people_can_also_ask_on_a_day_off(self):
        town = replace(owning(starting_town(), Odo=FED, Wren=COLD, Tamsin={"timber": 9}), store={"coins": 20}, day=6)
        self.live(town, FakeModel(appeal=only("Odo", "no", "food")))
        self.assertEqual(self.events("day_off", 7)[0]["speaker"], "Clerk")
        self.assertEqual([e["text"].endswith("It has 10 coins left.") for e in self.events("appeal", 7)], [True])

    def test_a_spoiled_speech_on_a_day_off_does_not_lose_the_appeal(self):
        town = replace(owning(starting_town(), Odo=COLD, Wren={"timber": 9}, Tamsin={"timber": 9}), store={"coins": 20}, day=6)
        self.live(town, FakeModel(appeal="food", speech="The very same words from everyone here today"))
        self.assertIn("The town spends 10 coins", self.events("appeal", 7)[0]["text"])

    def test_nobody_is_asked_when_everyone_has_enough(self):
        model = FakeModel(appeal="food")
        self.live(owning(starting_town(), Odo=FED, Wren=FED, Tamsin=FED), model)
        self.assertFalse(any("appeal: ask" in prompt for _, prompt in model.seen))


if __name__ == "__main__":
    unittest.main()
