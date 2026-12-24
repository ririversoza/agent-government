"""Looking after one's own needs: knowing what is missing, asking for it, refusing orders, and contracts for work."""
import unittest
from dataclasses import replace

from tests.fake_model import FakeModel, speaker
from tests.test_day import DayTests, only
from town import civic, hire, prompts, supper
from town.day import Day
from town.justice import pick_case, possible_charges
from town.people import starting_town
from town.pledges import on_record
from town.record import Record
from town.work import Work
from town.world import Child, Law


def owning(town, **goods):
    """The town with these people owning exactly these goods."""
    for name, items in goods.items():
        town = town.with_person(replace(town.person(name), items=items))
    return town


RICH = {"food": 9, "timber": 9, "coins": 5}


class KnowingWhatIsMissing(unittest.TestCase):
    def test_everyone_is_told_exactly_what_they_lack(self):
        town = owning(replace(starting_town(), store={}), Odo={"food": 1, "timber": 0, "coins": 9}, Wren=RICH)
        role = prompts.person_role(town.person("Odo"), town, 1)
        self.assertIn("STILL SHORT OF 1 food, 2 timber", role)
        self.assertIn("cannot sell you enough food or timber", role)
        self.assertNotIn("keep coins", role)
        self.assertIn("enough of your own for supper tonight", prompts.person_role(town.person("Wren"), town, 1))

    def test_the_store_is_a_way_out_only_for_those_who_may_buy(self):
        town = owning(replace(starting_town(), store={"timber": 3}), Odo={"food": 5})
        self.assertIn("keep coins to buy it there tonight", supper.told_to(town, town.person("Odo")))
        closed = replace(town, law=Law("x", "x", store_for="givers", day=1))
        self.assertIn("you must give something to the store first", supper.told_to(closed, closed.person("Odo")))

    def test_after_supper_it_is_about_tomorrow(self):
        town = owning(starting_town(), Odo={})
        self.assertNotIn("tonight YOU", prompts.person_role(town.person("Odo"), town, 1, supper.OVER))
        self.assertIn("For supper tomorrow YOU ARE STILL SHORT", prompts.person_role(town.person("Odo"), town, 1, supper.OVER))

    def test_children_count(self):
        town = owning(replace(starting_town(), children=(Child("Pip", 1, ("Odo",), "farmer"),)), Odo={"food": 2, "timber": 2})
        self.assertEqual(supper.shortage(town, "Odo"), {"food": 1})
        self.assertIn("takes 3 food, your children included,", prompts.after_deal(town, town.person("Odo"), {}, {}))

    def test_a_child_is_counted_only_for_the_parent_who_feeds_it(self):
        town = owning(replace(starting_town(), children=(Child("Pip", 1, ("Odo", "Wren"), "farmer"),)), Odo={"food": 2, "timber": 2}, Wren=RICH)
        self.assertEqual((supper.shortage(town, "Odo"), supper.food_needed(town, "Wren")), ({}, 3))

    def test_a_store_with_too_little_timber_is_no_way_out(self):
        town = owning(replace(starting_town(), store={"timber": 1}), Odo={"food": 5, "coins": 9})
        told = supper.told_to(town, town.person("Odo"))
        self.assertNotIn("keep coins", told)
        self.assertIn("cannot sell you enough timber", told)
        self.assertNotIn("keep coins", supper.told_to(replace(town, store={"timber": 9}), town.person("Odo"), supper.AFTER_WORK))

    def test_an_order_that_brings_nothing_may_be_refused(self):
        town = owning(replace(starting_town(), weather="flood"), Odo={"timber": 9})
        self.assertTrue(supper.is_fair_refusal(town, "Odo", "farm", "forage"))
        self.assertFalse(supper.is_fair_refusal(replace(town, weather="clear"), "Odo", "farm", "forage"))

    def test_needs_are_public_but_holdings_are_not(self):
        town = owning(starting_town(), Odo={"food": 13}, Wren=RICH, Tamsin=RICH)
        self.assertEqual(supper.needs(town), "Still short for supper tonight: Odo needs 2 timber.")
        self.assertEqual(supper.needs(owning(town, Odo=RICH)), "")
        self.assertIn("Odo is weak", supper.needs(town.with_person(replace(town.person("Odo"), health=4))))


class EveningMarket(DayTests):
    def supper(self, **answers):
        town = owning(replace(starting_town(), store={}), Odo={"food": 5, "coins": 6}, Wren=RICH, Tamsin=RICH)
        base = dict(work="rest", ask="Wren", want="timber", want_amount=2, pay_with="coins", pay_amount=2, accept="yes")
        return self.live(town, FakeModel(**{**base, **answers}))

    def ate(self, name):
        return next(r["ate"] for r in self.events("work")[0]["data"] if r["name"] == name)

    def asked(self):
        return [speaker(role) for role, prompt in self.model.seen if "Work is over and supper is next" in prompt]

    def test_a_neighbour_can_sell_what_is_missing_before_supper(self):
        town = self.supper()
        self.assertEqual((self.ate("Odo"), self.asked()), (2, ["Odo"]))
        self.assertEqual((town.person("Odo").items["coins"], town.person("Wren").items["coins"]), (4, 7))
        kinds = [e["kind"] for e in self.record.events_of(1)]
        self.assertLess(kinds.index("trade"), kinds.index("work"))

    def test_a_gift_is_remembered(self):
        self.supper(pay_with="nothing", pay_amount=0)
        self.assertIn("Odo asked Wren for a gift of 2 timber", self.events("trade")[0]["text"])

    def test_nobody_has_to_help_and_nobody_is_asked_twice(self):
        self.supper(accept="no", ask=lambda r, prompt: "Wren" if not self.events("refusal") else "Tamsin")
        self.assertEqual([e["speaker"] for e in self.events("refusal")], ["Wren", "Tamsin"])
        self.assertEqual(self.ate("Odo"), 0)

    def test_work_of_the_day_counts_first(self):
        self.supper(work=only("Odo", "cut timber", "rest"))
        self.assertEqual((self.ate("Odo"), self.asked()), (2, []))

    def test_a_smaller_amount_costs_less(self):
        town = owning(replace(starting_town(), store={}), Odo={"food": 5, "coins": 6}, Wren={"food": 5, "timber": 3}, Tamsin=RICH)
        after = self.live(town, FakeModel(work="rest", ask="Wren", want="timber", want_amount=6, pay_with="coins", pay_amount=6, accept="yes"))
        self.assertEqual(after.person("Odo").items["coins"], 3)

    def test_a_refusal_never_shows_what_the_neighbour_owns(self):
        for timber, publicly in ((3, 1), (0, 0)):
            with self.subTest(timber=timber):
                self.record = Record(":memory:")
                town = owning(replace(starting_town(), store={}), Odo={"food": 5, "coins": 6}, Wren={"food": 5, "timber": timber}, Tamsin={"food": 5, "timber": 5})
                self.live(town, FakeModel(work="rest", want="timber", want_amount=6, pay_with="coins", pay_amount=6, accept="no",
                                          ask=lambda role, prompt: "Wren" if speaker(role) == "Odo" and "already tried" not in prompt else "nobody"))
                self.assertEqual(len(self.events("refusal")), publicly)
                for event in self.events("refusal"):
                    self.assertIn("6 coins for 6 timber", event["text"])

    def test_someone_served_last_can_still_ask(self):
        town = owning(replace(starting_town(), store={"food": 3}, law=Law("x", "x", posts={"storekeeper": ("Tamsin", "Keeper")}, day=1)),
                      Odo={"timber": 2, "coins": 9}, Wren={"timber": 2, "coins": 9}, Tamsin=RICH)
        self.live(town.with_person(replace(town.person("Odo"), health=5)), FakeModel(work="rest", serve_1="Wren", ask="nobody"))
        self.assertEqual(self.asked(), ["Odo"])

    def test_goods_never_appear_or_vanish(self):
        town = owning(replace(starting_town(), store={}), Odo={"food": 5, "coins": 6}, Wren=RICH, Tamsin=RICH)
        after = self.supper()
        total = lambda t: sum(p.items.get("coins", 0) for p in t.people) + t.store.get("coins", 0)
        self.assertEqual(total(after), total(town))


class OrdersAndPlans(DayTests):
    def ordered(self, goods, work="cut timber"):
        town = owning(replace(starting_town(), law=Law("x", "Old", leader="Wren", day=1)), Odo=goods, Tamsin=RICH, Wren=RICH)
        self.live(replace(town, voted_on=0), FakeModel(leader="Wren", person_1="Odo", job_1="farm", work=only("Odo", work, "rest"), answer="I must cook."))

    def test_going_hungry_is_a_fair_reason_to_refuse(self):
        self.ordered({"food": 9})
        self.assertEqual((len(self.events("excused")), self.events("defiance")), (1, []))
        told = next(prompt for role, prompt in self.model.seen if "has ordered you" in prompt)
        self.assertIn("You are short of 2 timber", told)
        self.assertNotIn("{", told.split("has ordered you")[1])

    def test_refusing_without_need_is_still_defiance(self):
        self.ordered(RICH)
        self.assertEqual((self.events("excused"), len(self.events("defiance"))), ([], 1))
        self.ordered({"food": 9}, "rest")
        self.assertEqual(self.events("excused"), [])

    def test_the_leader_hears_the_needs_before_giving_orders(self):
        self.ordered({"food": 9})
        kinds = [e["kind"] for e in self.record.events_of(1)]
        self.assertLess(kinds.index("needs"), kinds.index("order"))
        asked = next(prompt for role, prompt in self.model.seen if "You are the leader. You may order" in prompt)
        self.assertIn("Odo needs 2 timber", asked)

    def test_a_copy_of_a_plan_only_backs_it(self):
        self.live(model=FakeModel(propose="yes", food_share=2, rule="none"))
        [plan] = self.events("proposal")
        self.assertEqual(sum("Backs the plan" in e["text"] and plan["speaker"] in e["text"] for e in self.events("speech")), 2)
        later = [prompt for _, prompt in self.model.seen if "Already proposed today" in prompt]
        self.assertEqual(len(later), 2)

    def test_urgent_needs_come_before_notices(self):
        self.assertIn("A notice on the board comes after those", prompts.opening_task(starting_town())[0])


class ContractsForWork(DayTests):
    def begin(self, **goods):
        town = owning(starting_town(), **{"Odo": {**RICH}, "Wren": {**RICH}, **goods})
        self.model = FakeModel(accept="yes")
        return Day(town, self.record, self.model)

    def contracts(self, day):
        return day.town.society["contracts"]

    def test_a_shelter_is_built_paid_for_and_marked_done(self):
        day = self.begin()
        self.assertTrue(hire.hire(day, "Wren", "Odo", "shelter", 3, {"coins": 4}))
        hire.settle(day, {"Odo": Work("shelter", "Wren")}, {"Odo"})
        self.assertEqual(self.contracts(day)[0]["status"], "paid")
        self.assertEqual([day.town.person(n).items["coins"] for n in ("Odo", "Wren")], [9, 1])

    def test_work_is_never_due_on_a_day_off(self):
        day = self.begin()
        day.day = 6
        hire.promise(day, "Odo", "Wren", "shelter", 1)
        self.assertEqual(self.contracts(day)[0]["due"], 8)

    def test_nobody_is_asked_to_accept_what_they_already_promised(self):
        day = self.begin()
        hire.promise(day, "Odo", "Wren", "shelter", 3)
        self.assertFalse(hire.hire(day, "Wren", "Odo", "shelter", 3, {"coins": 4}))
        self.assertEqual(self.model.seen, [])

    def test_a_doctor_can_sell_a_treatment_and_is_paid_the_same_night(self):
        town = owning(replace(starting_town(), store={}), Odo=RICH, Wren={**RICH, "herbs": 2}, Tamsin=RICH)
        town = town.with_person(replace(town.person("Odo"), health=5))
        after = self.live(town, FakeModel(initiative=only("Wren", "offer to heal for pay", "none"), with_person="Odo", resource="coins", quantity=3,
                                          within=1, accept="yes", work=only("Wren", "heal Odo", "rest")))
        self.assertEqual(after.society["contracts"][0]["status"], "paid")
        self.assertIn("Odo pays Wren 3 coins for the work", self.events("trade")[0]["text"])
        self.assertGreater(after.person("Odo").health, 5)
        self.assertTrue(any("Wren offers to heal you by day 2, and you would pay 3 coins" in prompt for _, prompt in self.model.seen))

    def test_the_patient_may_say_no_and_the_well_are_not_asked(self):
        day = self.begin()
        day.ask = FakeModel(accept="no")
        self.assertFalse(hire.sell(day, "Wren", "Odo", "heal", 2, {"coins": 3}))
        self.assertEqual(day.ask.seen, [])
        day.town = day.town.with_person(replace(day.town.person("Odo"), health=5))
        self.assertFalse(hire.sell(day, "Wren", "Odo", "heal", 2, {"coins": 3}))
        self.assertEqual((len(day.ask.seen), self.contracts(day)), (1, []))

    def test_the_worker_may_say_no(self):
        day = self.begin()
        day.ask = FakeModel(accept="no")
        self.assertFalse(hire.hire(day, "Wren", "Odo", "shelter", 3, {"coins": 4}))
        self.assertEqual(self.contracts(day), [])

    def test_work_that_failed_or_was_for_someone_else_does_not_count(self):
        day = self.begin()
        hire.promise(day, "Odo", "Wren", "shelter", 3)
        hire.settle(day, {"Odo": Work("shelter", "Tamsin")}, {"Odo"})
        hire.settle(day, {"Odo": Work("shelter", "Wren")}, set())
        self.assertEqual(self.contracts(day)[0]["status"], "open")

    def test_whoever_cannot_pay_owes_the_rest(self):
        day = self.begin(Wren={"food": 5, "coins": 1})
        hire.hire(day, "Wren", "Odo", "shelter", 3, {"coins": 4})
        hire.settle(day, {"Odo": Work("shelter", "Wren")}, {"Odo"})
        debt = self.contracts(day)[1]
        self.assertEqual((debt["by"], debt["to"], debt["item"], debt["left"]), ("Wren", "Odo", "coins", 3))

    def test_a_contract_nobody_needs_any_more_is_closed(self):
        day = self.begin()
        hire.promise(day, "Odo", "Wren", "shelter", 3)
        self.assertFalse(hire.promise(day, "Odo", "Wren", "shelter", 3))
        self.assertFalse(hire.promise(day, "Odo", "Wren", "heal", 3))       # Wren is well
        day.town = day.town.with_person(replace(day.town.person("Wren"), shelter=True))
        hire.settle(day, {}, set())
        self.assertEqual(self.contracts(day)[0]["status"], "closed")

    def test_banishing_the_customer_does_not_break_the_night(self):
        day = self.begin()
        hire.promise(day, "Odo", "Wren", "shelter", 3)
        day.town = day.town.without("Wren")
        hire.settle(day, {"Odo": Work("rest")}, {"Odo"})
        civic.settle(day)
        self.assertEqual(self.contracts(day)[0]["status"], "closed")

    def test_nobody_is_blamed_for_healing_someone_already_well(self):
        day = self.begin()
        day.town = day.town.with_person(replace(day.town.person("Wren"), health=8))
        hire.promise(day, "Odo", "Wren", "heal", 1)
        day.town, day.day = day.town.with_person(replace(day.town.person("Wren"), health=10)), 9
        civic.settle(day)
        self.assertEqual(self.contracts(day)[0]["status"], "closed")

    def test_unpaid_wages_join_an_older_debt(self):
        day = self.begin(Wren={"food": 5, "coins": 1})
        civic.promise(day, "Wren", "Odo", "coins", 2, 3)
        hire.hire(day, "Wren", "Odo", "shelter", 3, {"coins": 9})
        hire.settle(day, {"Odo": Work("shelter", "Wren")}, {"Odo"})
        self.assertEqual(self.contracts(day)[0]["left"], 10)

    def test_the_customer_can_extend_or_forgive_the_work(self):
        day = self.begin()
        hire.promise(day, "Odo", "Wren", "shelter", 3)
        reply = dict(with_person="Odo", resource="food", quantity=1, within=2, topic_detail="", skill="farm")
        civic.act(day, "Wren", {**reply, "initiative": "extend"})
        self.assertEqual(self.contracts(day)[0]["due"], day.day + 5)
        civic.act(day, "Wren", {**reply, "initiative": "forgive debt"})
        self.assertEqual(self.contracts(day)[0]["status"], "forgiven")

    def test_it_works_from_a_choice_to_a_broken_promise(self):
        town = self.live(model=FakeModel(initiative=only("Wren", "hire to build shelter", "none"), with_person="Odo", resource="coins",
                                         quantity=2, within=1, accept="yes", work="rest"))
        self.assertIn("Wren", self.events("pledge")[0]["text"])
        for _ in range(3):
            town = self.live(town, FakeModel(work="rest"))
        self.assertEqual(town.society["contracts"][0]["status"], "late")
        reminder = [prompt for role, prompt in self.model.seen if speaker(role) == "Odo" and "You have a contract to build a shelter for Wren" in prompt]
        self.assertTrue(reminder)


class BrokenPromises(DayTests):
    """Alder paid Odo for a shelter that never came, and nobody else accused Odo."""
    def big_town(self):
        town = owning(starting_town(), Odo=RICH, Wren=RICH, Tamsin=RICH)
        return replace(town, people=(*town.people, replace(town.person("Wren"), name="Alder"), replace(town.person("Wren"), name="Bo")),
                       law=Law("x", "x", rule="keep your word", day=1), day=1, voted_on=1)

    def accuse(self, charge):
        self.live(self.big_town(), FakeModel(accuse=only("Alder", "Odo", "nobody"), charge=charge, proof="Odo never built my shelter.",
                                             guilty="yes", punishment="pay back", work="rest"))

    def test_the_wronged_person_alone_can_bring_it_to_trial(self):
        self.accuse("breaking a promise")
        self.assertEqual(self.events("verdict", 2)[0]["data"], ["Odo", "pay back"])
        self.assertTrue(any("Written contracts between Alder and Odo: none" in prompt for _, prompt in self.model.seen))

    def test_other_charges_still_need_a_second_accuser(self):
        self.accuse("theft")
        self.assertEqual(self.events("trial", 2), [])

    def test_a_case_that_can_be_heard_goes_first(self):
        said = [("Bo", "Wren", "theft"), ("Alder", "Odo", "breaking a promise")]
        self.assertEqual(pick_case(self.big_town(), said, 5), said[1])

    def test_whoever_paid_can_still_complain(self):
        town = Day(self.big_town(), self.record, FakeModel()).town
        town = replace(town, law=Law("x", "x", day=1))
        self.assertNotIn("breaking a promise", possible_charges(town, 12))
        town.society["contracts"].append(dict(id="9.1", by="Alder", to="Odo", item="coins", left=0, amount=3, day=9, due=11, status="paid"))
        self.assertIn("breaking a promise", possible_charges(town, 12))
        self.assertNotIn("breaking a promise", possible_charges(town, 30))
        self.assertIn("Alder to Odo: 3 coins, all given by day 11, paid", on_record(town, "Odo", "Alder"))

    def test_people_are_told_their_word_is_enough(self):
        town = Day(self.big_town(), self.record, None).town
        town = replace(town, law=replace(town.law, leader="Odo"))       # so there is another charge, too
        self.assertIn("for breaking a promise your word alone is enough", prompts.private_choices(town, "Alder", 2)[0])


if __name__ == "__main__":
    unittest.main()
