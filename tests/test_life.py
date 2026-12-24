"""Coins, the merchant, stealing, trials, whispers, feelings, homes, children, old age, the recap and backups."""
import unittest
from dataclasses import replace
from random import Random
from unittest.mock import patch

from tests.fake_model import FakeModel, is_townsperson, speaker
from tests.test_day import DayTests, only
from tests.test_loop_and_web import Base, until
from town import family, prompts
from town.dealings import clean_plans
from town.danger import find_dangers
from town.day import MOST_PROMPT, Day
from town.justice import has_backing, may_be_tried, pick_case, possible_charges, punish, steal, verdict
from town.loop import TownLoop
from town.market import BUYS, SELLS, Merchant, deal, food_count, merchant_is_here
from town.people import call_newcomers, free_name, join_as_adult, starting_town
from town.record import BACKUPS_KEPT
from town.stories import has_no_proof, proof_fits, talks_past
from town.ties import feel, feelings
from town.work import Work, live_day
from town.world import STORE, WAGE, Child, Law, Town, town_from_dict, town_to_dict


def robbed_town():
    """Something went missing lately, so people may accuse each other of theft."""
    return replace(starting_town(), last_theft=0)


class Always(Random):
    def random(self):
        return 0.0


def with_items(town, name, **items):
    return town.with_person(replace(town.person(name), items={**dict.fromkeys(town.person(name).items, 0), **items}))


class Coins(unittest.TestCase):
    def test_work_pays_and_rest_does_not(self):
        town, _, _ = live_day(starting_town(), "clear", {"Tamsin": Work("farm"), "Odo": Work("rest")}, lambda: 1)
        self.assertEqual([town.person(n).items["coins"] for n in ("Tamsin", "Odo")], [2 + WAGE, 6])

    def test_the_store_sells_and_gives_nothing_for_free(self):
        town = replace(starting_town(), store={"food": 9})
        town = with_items(with_items(town, "Odo", timber=2, coins=5), "Wren", timber=2, coins=1)
        after, reports, _ = live_day(town, "clear", {}, lambda: 1)
        self.assertEqual([r.ate for r in reports], [2, 2, 1])
        self.assertEqual((after.person("Odo").items["coins"], after.store["food"], after.store["coins"]), (3, 6, 3))

    def test_todays_wage_buys_todays_meal(self):
        town = with_items(replace(starting_town(), store={"food": 9}), "Odo")
        _, reports, _ = live_day(town, "clear", {"Odo": Work("cut timber")}, lambda: 1)
        self.assertEqual(reports[1].ate, 2)

    def test_someone_without_coins_is_warned_beside_a_full_store(self):
        town = with_items(replace(starting_town(), store={"food": 40, "timber": 40}), "Odo")
        town = town.with_person(replace(town.person("Odo"), health=2))
        self.assertEqual([(d.name, d.today) for d in find_dangers(town, "clear")], [("Odo", True)])
        self.assertEqual(find_dangers(with_items(town, "Odo", coins=9), "clear"), [])

    def test_others_could_buy_the_last_food_with_todays_wage(self):
        town = replace(starting_town(), store={"food": 2})
        for name, coins in (("Tamsin", 0), ("Odo", 0), ("Wren", 9)):
            town = with_items(town, name, coins=coins)
        town = town.with_person(replace(town.person("Wren"), health=1))
        town = town.with_person(replace(town.person("Odo"), health=1))
        self.assertIn("Wren", [d.name for d in find_dangers(town, "clear") if d.today])


class Trade(unittest.TestCase):
    def test_sell_first_then_buy_with_the_coins(self):
        town = with_items(starting_town(), "Odo", timber=10)
        town, merchant, said = deal(town, Merchant(), "Odo", ("timber", 20), ("food", 20))
        self.assertEqual(said, "sells 10 timber for 10 coins and buys 5 food for 10 coins")
        self.assertEqual((town.person("Odo").items["food"], town.person("Odo").items["coins"], dict(merchant.goods)["food"]), (5, 0, 19))

    def test_nobody_can_make_coins_from_nothing(self):
        self.assertTrue(all(BUYS[item] < SELLS[item] for item in BUYS))
        luck = Random(1)
        for _ in range(300):
            town, merchant = replace(starting_town(), store={"timber": 30, "food": 3}), Merchant()
            total = lambda: merchant.coins + town.store.get("coins", 0) + sum(p.items["coins"] for p in town.people)
            before = total()
            for who in ("Odo", STORE, "Wren"):
                town, merchant, _ = deal(town, merchant, who, (luck.choice(["nothing", *BUYS]), luck.randint(0, 20)),
                                         (luck.choice(["nothing", *SELLS]), luck.randint(0, 20)))
            self.assertEqual(total(), before)

    def test_food_count_is_plain_facts(self):
        town = replace(starting_town(), day=3, food_made=9, store={"food": 0, "timber": 84}, children=(Child("Bo", 1, ("Odo",), "farmer"),))
        self.assertNotIn("Yesterday", food_count(starting_town()))
        self.assertEqual(food_count(town), "Food count: 4 people, 1 of them children, who eat 7 food a day. Yesterday's work "
                         "brought in 9. Cooking burns 6 timber a day. The common store holds 0 food, 84 timber and 0 coins.")


class Justice(unittest.TestCase):
    def test_stealing_takes_at_most_three_and_may_be_seen(self):
        town, amount, witness = steal(starting_town(), "Odo", "Tamsin", "food", lambda: 0)
        self.assertEqual((amount, witness, town.person("Odo").items["food"], town.person("Tamsin").items["food"]), (3, "Tamsin", 9, 9))
        self.assertIsNone(steal(starting_town(), "Odo", "Tamsin", "food", lambda: .9)[2])
        for victim, item in (("Odo", "food"), ("Ghost", "food"), (STORE, "food")):
            self.assertEqual(steal(starting_town(), "Odo", victim, item, lambda: 0)[1], 0)

    def test_a_trial_needs_two_accusers_and_time_between(self):
        four = replace(starting_town(), people=(*starting_town().people, replace(starting_town().people[0], name="Bo")))
        case = [("Wren", "Odo", "theft"), ("Bo", "Tamsin", "theft"), ("Tamsin", "Odo", "abusing a post")]
        self.assertEqual(pick_case(four, case, 5), case[0])
        self.assertEqual([has_backing(four, case, n) for n in ("Odo", "Tamsin")], [True, False])
        self.assertEqual([may_be_tried(replace(four, tried={"Odo": 5}), "Odo", d) for d in (7, 8)], [False, True])

    def test_more_than_half_must_say_guilty(self):
        self.assertIsNone(verdict({"a": "fine", "b": None}, 2))
        self.assertIsNone(verdict({"a": "fine"}, 3))
        self.assertEqual(verdict({"a": "fine", "b": "warning", "c": None}, 3), "warning")      # a tie takes the milder one
        self.assertEqual(verdict({"a": "banishment", "b": "banishment", "c": "warning"}, 3), "banishment")

    def test_punishments(self):
        law = Law("x", "x", "council", council=("Odo", "Wren"), council_name="C", posts={"secretary": ("Odo", "Scribe")}, day=1)
        town = replace(starting_town(), law=law)
        self.assertEqual(punish(town, "Odo", "Wren", "fine", 1)[0].store["coins"], 5)
        self.assertEqual(punish(town, "Odo", "Wren", "pay back", 1)[0].person("Wren").items["coins"], 6)
        self.assertEqual(punish(town, "Odo", "Wren", "warning", 1)[0], town)
        lost = punish(town, "Odo", "Wren", "loses posts", 1)[0]
        self.assertIn("C (Wren; empty seats: 1) decides", lost.law.describe(lost.names()))
        self.assertIn("The post of Scribe is empty", lost.law.describe(lost.names()))
        gone = punish(town, "Odo", "Wren", "banishment", 7)[0]
        self.assertEqual((gone.names(), gone.gone, gone.dead), (["Tamsin", "Wren"], (("Odo", 7),), ()))
        self.assertNotEqual(free_name(gone, "Odo")[0], "Odo")


class Families(unittest.TestCase):
    def test_three_shared_evenings_make_a_home(self):
        town = starting_town()
        for evening in range(3):
            town, pairs, new = family.spend_evening(town, {"Odo": "Wren", "Wren": "Odo", "Tamsin": "Odo"})
            self.assertEqual((pairs, len(new)), ([("Odo", "Wren")], evening // 2))
        self.assertEqual((family.partner_of(town, "Odo"), family.homes(town)), ("Wren", [("Odo", "Wren")]))
        for _ in range(3):
            town, _, new = family.spend_evening(town, {"Odo": "Tamsin", "Tamsin": "Odo"})
        self.assertEqual((new, family.partner_of(town, "Wren")), ([("Odo", "Tamsin", ["Wren"])], None))

    def test_relatives_never_share_a_home(self):
        town = replace(starting_town(), lineage={"Wren": ("Odo", "X"), "Tamsin": ("X", "Y")}, evenings={"Odo|Wren": 9, "Tamsin|Wren": 9})
        for pair in (("Odo", "Wren"), ("Tamsin", "Wren")):
            self.assertEqual(family.spend_evening(town, dict([pair, pair[::-1]]))[2], [])

    def test_a_child_is_born_grows_up_and_inherits(self):
        town = replace(starting_town(), day=5)
        for a, b in (("Odo", "Wren"), ("Wren", "Odo")):
            town = town.with_person(replace(town.person(a), partner=b))
        self.assertEqual(family.children_born(town, [("Odo", "Tamsin")], Always(), free_name)[1], [])
        town, [child] = family.children_born(town, [("Odo", "Wren")], Always(), free_name)
        self.assertEqual((child.parents, town.lineage[child.name]), (("Odo", "Wren"), ("Odo", "Wren")))
        self.assertNotEqual(free_name(town, child.name)[0], child.name)
        self.assertEqual([family.grown_up(town, d)[1] for d in (184, 185)], [[], [child]])
        for later, births in ((14, 0), (15, 1)):       # brothers and sisters are at least a year apart
            self.assertEqual(len(family.children_born(replace(town, day=later), [("Odo", "Wren")], Always(), free_name)[1]), births)
        self.assertEqual(town_from_dict(town_to_dict(town)), town)

    def test_children_eat_first_and_never_come_to_harm(self):
        town = replace(starting_town(), children=(Child("Bo", 0, ("Odo", "Wren"), "farmer"), Child("Cy", 0, ("Ghost",), "farmer")),
                       store={"food": 1})
        town = with_items(with_items(town, "Odo", food=3, timber=2), "Wren", food=2, timber=2)
        after, reports, _ = live_day(town, "clear", {}, lambda: 1)
        self.assertEqual(([r.ate for r in reports], after.store["food"], len(after.children)), ([2, 2, 2], 0, 2))

    def test_old_people_die_and_leave_things_to_their_home(self):
        town = starting_town()
        town = town.with_person(replace(town.person("Odo"), start_age=80, partner="Wren"))
        town = town.with_person(replace(town.person("Wren"), partner="Odo"))
        after, [odo] = family.grow_old(town, Always())
        self.assertEqual((odo.name, after.dead[0][3], after.person("Wren").items["timber"]), ("Odo", "old age", 14))
        self.assertEqual(family.grow_old(starting_town(), Random(1))[1], [])

    def test_people_grow_a_year_older_every_ten_days(self):
        odo = replace(starting_town().person("Odo"), start_age=70, arrived=3)
        self.assertEqual([odo.age(d) for d in (3, 12, 13, 103)], [70, 70, 71, 80])
        self.assertEqual([family.dies_of_age(odo, d, Always()) for d in (12, 13, 14)], [False, True, False])

    def test_people_in_an_old_town_file_get_different_ages(self):
        data = town_to_dict(starting_town())
        for person in data["people"]:
            for new in ("start_age", "partner", "ties", "notes", "thefts"):
                del person[new]
        town = town_from_dict({k: v for k, v in data.items() if k in ("people", "store", "day", "law", "seed")})
        self.assertEqual(town, town_from_dict(town_to_dict(town)))
        old = town_from_dict({**{k: v for k, v in data.items() if k in ("people", "store", "law")}, "day": 40})
        self.assertTrue(all(20 <= p.age(40) <= 45 for p in old.people))
        self.assertGreater(len({p.start_age for p in town.people}), 1)


class Ties(unittest.TestCase):
    def test_feelings_build_up_and_have_limits(self):
        town = starting_town()
        for _ in range(9):
            town = feel(town, "Odo", "Wren", 1, 'she said "hi"')
        self.assertEqual(town.person("Odo").ties, {"Wren": (5, "she said 'hi'")})
        self.assertEqual(feelings(town.person("Odo"), town.names()), "You trust deeply Wren: she said 'hi'.")
        self.assertEqual(feelings(town.person("Odo"), ["Odo"]), "")
        for about in ("Odo", "Ghost", "nobody"):
            self.assertEqual(feel(town, "Odo", about, 1, "x"), town)


class LifeInTheDay(DayTests):
    def test_people_can_only_accuse_of_what_could_have_happened(self):
        town = starting_town()
        self.assertNotIn("accuse", prompts.private_choices(town, "Odo", 1)[1])
        promise = replace(town, law=Law("x", "x", rule="Be kind", day=1))
        self.assertEqual(possible_charges(promise, 1), ["breaking a promise"])
        self.assertEqual([possible_charges(replace(town, last_theft=3), d) for d in (8, 9)], [["theft"], []])

    def test_a_theft_is_known_but_the_thief_is_not(self):
        town = self.live(model=FakeModel(steal_from=only("Odo", "Wren", "nobody"), steal_item="food"))
        self.assertEqual(self.events("theft")[0]["text"], "3 food is missing from Wren. Someone must have taken it.")
        self.assertEqual((town.person("Odo").thefts, self.events("truth")[0]["private"]), (1, 1))
        witness = self.events("truth")[0]["text"].split(". ")[1].split(" saw")[0]
        for role, prompt in self.model.seen:
            if is_townsperson(role) and speaker(role) not in ("Odo", witness):
                self.assertNotIn("Odo secretly took", role + prompt)

    def test_a_trial_from_accusation_to_verdict(self):
        model = FakeModel(accuse=only("Wren", "Odo", "nobody"), guilty="yes", punishment="banishment")
        town = self.live(robbed_town(), model)
        kinds = [e["kind"] for e in self.record.events_of(1)]
        self.assertLess(kinds.index("accusation"), kinds.index("trial"))
        self.assertLess(kinds.index("trial"), kinds.index("verdict"))
        self.assertEqual((town.names(), town.gone), (["Tamsin", "Wren"], (("Odo", 1),)))
        self.assertIn("The truth: Odo has never stolen anything.", [e["text"] for e in self.events("truth")])

    def test_only_the_two_people_know_a_whisper(self):
        model = FakeModel(whisper_to=only("Odo", "Wren", "nobody"), whisper="PLOT at dawn")
        town = self.live(model=model)
        heard = {speaker(role) for role, prompt in self.model.seen if "PLOT" in role + prompt}
        self.assertEqual(heard, {"Odo", "Wren"})
        self.assertIn("Odo whispered to me", town.person("Wren").notes[0])

    def test_selling_food_that_endangers_the_seller_brings_a_warning(self):
        town = with_items(replace(starting_town(), day=4), "Odo", food=9)
        town = town.with_person(replace(town.person("Odo"), health=2))
        self.assertTrue(merchant_is_here(5))
        self.live(town, FakeModel(sell_item=lambda _, prompt: "food" if "You have 9 food" in prompt else "nothing", sell_amount=9))
        self.assertEqual(len(self.events("deal", 5)), 1)
        self.assertIn(("Odo", True), [(e["data"]["name"], e["data"]["today"]) for e in self.events("warning", 5)])

    def test_a_storekeeper_deals_for_the_town(self):
        law = Law("x", "x", posts={"storekeeper": ("Wren", "Keeper")}, day=1)
        town = replace(starting_town(), day=4, law=law, store={"timber": 20})
        town = self.live(town, FakeModel(sell_item=lambda _, prompt: "timber" if "You keep the common store" in prompt else "nothing",
                                         sell_amount=20, buy_item="food", buy_amount=10))
        self.assertIn("Wren sells 20 timber for 20 coins and buys 10 food for 20 coins for the common store.",
                      [e["text"] for e in self.events("deal", 5)])

    def test_agents_are_never_told_how_families_or_ageing_work(self):
        town = starting_town()
        model = FakeModel(evening_with=lambda role, _: {"Odo": "Wren", "Wren": "Odo"}.get(speaker(role), "nobody"))
        for _ in range(3):
            town = self.live(town, model)
        self.assertEqual(self.events("home", 3)[0]["text"], "Odo and Wren now share a home.")
        everything = " ".join(role + prompt for role, prompt in model.seen).lower()
        for hint in ("three evenings", "3 evenings", "old age", "may have a child", "couple", "partner", "marry"):
            self.assertNotIn(hint, everything)

    def test_death_from_old_age_is_told_once(self):
        town = starting_town()
        town = town.with_person(replace(town.person("Odo"), start_age=200, arrived=-9))
        town = self.live(town)
        self.assertEqual([e["text"].split(",")[0] for e in self.events("death")], ["Odo the builder has died of old age"])
        self.assertEqual(len(town.people), 3)       # a newcomer fills the gap the same morning

    def test_a_grown_child_joins_even_a_full_town(self):
        town = starting_town()
        eight = tuple(replace(town.people[i % 3], name=f"P{i}") for i in range(8))
        town = replace(town, people=eight, day=182, children=(Child("Bo", 3, ("P1", "P2"), "farmer"),))
        town = self.live(town)
        self.assertEqual((len(town.people), town.children, town.person("Bo").age(183)), (9, (), 18))

    def test_a_prompt_always_fits_the_model(self):
        town = starting_town()
        people = tuple(replace(town.people[i % 3], name=f"Person {i}", instructions=("x" * 200,) * 10, notes=("n" * 230,) * 6,
                               diary=("d" * 260,) * 9, story="s" * 600,
                               ties={f"Person {j}": (5, "w" * 100) for j in range(20) if j != i}) for i in range(20))
        model = FakeModel(speech=lambda *_: f"{len(model.seen)} " + "y" * 600)
        self.live(replace(town, people=people, day=4), model)
        longest = max(len(role) + len(prompt) for role, prompt in model.seen if is_townsperson(role))
        self.assertLess(longest, MOST_PROMPT + 100)


class ReviewFindings(DayTests):
    def total(self, town, item):
        return town.store.get(item, 0) + sum(p.items.get(item, 0) for p in town.people)

    def couple(self, **changes):
        town = starting_town()
        for a, b in (("Odo", "Wren"), ("Wren", "Odo")):
            town = town.with_person(replace(town.person(a), partner=b, **changes))
        return town

    def test_partners_who_die_together_lose_nothing(self):
        town = self.couple(health=1)
        after, _, _ = live_day(town, "storm", {}, lambda: 1)
        self.assertEqual((after.names(), self.total(after, "coins")), (["Tamsin"], self.total(town, "coins")))
        old = self.couple(start_age=300)
        self.assertEqual(self.total(family.grow_old(old, Always())[0], "timber"), self.total(old, "timber"))

    def frost_day(self, model, **items):
        town = with_items(replace(starting_town(), planned=((1, "frost"),)), "Tamsin", food=12, **items)
        town = with_items(town.with_person(replace(town.person("Tamsin"), health=2)), "Odo", food=9, timber=1)
        after = self.live(town, model)
        self.assertNotIn("Tamsin", after.names())
        kinds = [e["kind"] for e in self.record.events_of(1)]
        self.assertIn(("Tamsin", True), [(e["data"]["name"], e["data"]["today"]) for e in self.events("warning")])
        self.assertLess(kinds.index("warning"), kinds.index("death"))

    def test_timber_stolen_after_the_work_is_chosen_brings_a_warning(self):
        self.frost_day(FakeModel(work=only("Tamsin", "make tools", "rest"), steal_from=only("Odo", "Tamsin", "nobody"),
                                 steal_item="timber"), timber=4)

    def test_using_the_last_timber_in_a_frost_brings_a_warning(self):
        self.frost_day(FakeModel(work=only("Tamsin", "make tools", "rest")), timber=1)

    def test_a_convict_does_not_get_the_post_back_from_a_plan_made_before_the_trial(self):
        law = Law("x", "x", posts={"storekeeper": ("Odo", "Keeper")}, day=1)
        model = FakeModel(accuse=only("Wren", "Odo", "nobody"), guilty="yes", punishment="loses posts",
                          propose=only("Wren", "yes"), food_share=1, plan_1="yes")
        town = self.live(replace(starting_town(), law=law), model)
        self.assertEqual((town.law.food_share, town.law.posts), (1, {"storekeeper": ("", "Keeper")}))

    def test_a_banished_person_cannot_become_leader_the_same_day(self):
        model = FakeModel(accuse=only("Wren", "Odo", "nobody"), guilty="yes", punishment="banishment",
                          propose=only("Wren", "yes"), method="leader", leader="Odo", plan_1="yes")
        town = self.live(robbed_town(), model)
        self.assertIsNone(town.law.leader)
        self.assertIn("falls away", self.events("ruling")[0]["text"])

    def test_trying_to_buy_from_the_store_by_day_costs_nothing(self):
        town = with_items(replace(starting_town(), store={"food": 20}), "Odo", timber=2, coins=6)
        model = FakeModel(trade_with=only("Odo", STORE, "nobody"), give_item="coins", give_amount=6, get_item="food", get_amount=6,
                          work="rest")
        town = self.live(town, model)
        self.assertEqual((self.events("trade"), town.person("Odo").items["coins"], town.person("Odo").health), ([], 4, 10))

    def test_nobody_is_called_dead_who_is_not(self):
        law = Law("x", "x", "council", council=("", ""), council_name="C", day=1)
        self.assertIn("nobody is left on the council", prompts.situation(replace(starting_town(), law=law), 2))
        led = replace(starting_town(), law=Law("x", "x", "leader", leader="Ghost", day=1))
        self.assertIn("Ghost is gone", prompts.situation(led, 2))

    def test_the_rule_for_a_trial_is_told_as_it_is(self):
        town = robbed_town()
        self.assertIn("that is enough for a trial", prompts.private_choices(town, "Odo", 1)[0])
        four = replace(town, people=(*town.people, replace(town.people[0], name="Bo")))
        self.assertIn("if someone else accuses them too", prompts.private_choices(four, "Odo", 1)[0])

    def test_two_people_remember_their_evening(self):
        model = FakeModel(evening_with=lambda role, _: {"Odo": "Wren", "Wren": "Odo"}.get(speaker(role), "nobody"))
        town = self.live(model=model)
        self.assertTrue(town.person("Odo").diary[-1].endswith("I spent the evening with Wren."))
        self.assertNotIn("evening", town.person("Tamsin").diary[-1])

    def test_a_parent_is_told_how_long_food_really_lasts(self):
        town = replace(starting_town(), children=(Child("Bo", 0, ("Tamsin",), "farmer"),))
        role = prompts.person_role(town.person("Tamsin"), town, 1)
        self.assertIn("lasts 4 more days.", role)
        self.assertNotIn("child eats", role)       # the rule itself they must find out

    def test_a_post_can_only_be_abused_by_someone_who_holds_one(self):
        def charges(**law):
            return possible_charges(replace(starting_town(), law=Law("x", "x", day=1, **law)), 1)
        self.assertEqual(charges(method="council", council=("Odo", "Wren"), council_name="C"), ["abusing a post"])
        self.assertEqual(charges(posts={"secretary": ("", "S")}), [])
        self.assertEqual(charges(method="leader", leader="Ghost"), [])

    def test_saying_i_have_no_proof_accuses_nobody(self):
        for proof in ("I have no proof.", " "):
            self.live(robbed_town(), FakeModel(accuse=only("Wren", "Odo", "nobody"), proof=proof, guilty="yes"))
            self.assertEqual((self.events("accusation"), self.events("trial")), ([], []))

    def test_a_council_that_a_trial_made_too_small_is_not_voted_on(self):
        law = Law("Wren", "x", "council", council=("Odo", "Wren"), council_name="C", day=1)
        day = Day(starting_town(), self.record, FakeModel())
        self.assertEqual([clean_plans(day, [law], who) for who in (None, "Tamsin", "Odo")], [[law], [law], []])

    def test_the_death_notice_names_who_really_inherits(self):
        town = replace(starting_town(), planned=((1, "storm"),), store={})
        for a, b in (("Odo", "Wren"), ("Wren", "Odo")):
            town = town.with_person(replace(town.person(a), partner=b, health=1))
        self.live(town, FakeModel(work="rest"))
        notices = [e["text"].split("What they owned ")[1] for e in self.events("death")]
        self.assertEqual(notices, ["goes to Wren.", "goes to the common store."])

    def test_the_town_never_grows_past_what_the_model_can_hold(self):
        kids = tuple(Child(f"C{i}", 0, ("Odo",), "farmer") for i in range(17))
        full = replace(starting_town(), children=kids)
        self.assertEqual(call_newcomers(full, 5, "", "", 1)[1], 0)
        due = self.couple()
        due = replace(due, children=kids[:16], coming=((1, "", ""),))
        self.assertEqual(family.children_born(due, [("Odo", "Wren")], Always(), free_name)[1], [])

    def test_growing_up_makes_no_coins(self):
        town = replace(starting_town(), day=20)
        after = join_as_adult(town, Child("Bo", 3, ("Odo", "Wren"), "farmer"), 21)
        self.assertEqual(self.total(after, "coins"), self.total(town, "coins"))


class MixUps(DayTests):
    """Real replies from the live town, where the model mixed up who did what to whom."""
    NAMES = ("Tamsin", "Odo", "Wren", "The Evans Family", "Corin", "refugee", "Maren", "Joss")

    def fits(self, accuser, accused, proof):
        return proof_fits(proof, accused, accuser, self.NAMES)

    def test_proof_about_someone_else_does_not_fit(self):
        for accuser, accused, proof in (
                ("Corin", "Maren", "I saw Evans take three food from Odo on Day 35."),
                ("Odo", "Wren", "I saw Corin steal 3 timber from Wren on Day 28."),
                ("Corin", "Odo", "I saw you steal two timbers from Odo's home on day 36."),
                ("refugee", "Tamsin", "I saw Corin take 3 food from Tamsin on day 33; I heard him admit it."),
                ("Tamsin", "Wren", "I saw Corin steal my grain on day 34, and I still owe you 4 timbers."),
                ("Maren", "Tamsin", "I saw Corin steal your timber on Day 35."),
                ("Odo", "The Evans Family", "I saw the refugee steal 3 timber from Corin on day 30.")):
            self.assertFalse(self.fits(accuser, accused, proof), proof)

    def test_admitting_your_own_theft_is_no_proof_against_others(self):
        for accused, proof in (("Tamsin", "Day 35: I secretly took 3 food from The Evans Family."),
                               ("Joss", "I took 1 timber from Joss on day 37, not food from Tamsin.")):
            self.assertFalse(self.fits("Odo", accused, proof), proof)

    def test_proof_about_the_accused_fits_even_if_it_may_be_a_lie(self):
        for accuser, accused, proof in (
                ("Odo", "Corin", "I saw you steal 3 timber from The Evans Family on day 26."),
                ("Corin", "The Evans Family", "I saw Evans hoard the refugees' grain on day 28."),
                ("refugee", "Tamsin", "I saw her take our timber on day 28; everyone knows it."),
                ("Tamsin", "Odo", "Odo: I saw him steal 3 timber from The Evans Family on day 27."),
                ("refugee", "Tamsin", "I saw Wren steal 3 timber from Evans on day 27; Tamsin stole 3 food from me."),
                ("Wren", "Corin", "I saw the theft with my own eyes.")):
            self.assertTrue(self.fits(accuser, accused, proof), proof)

    def test_no_proof_in_any_wording_is_no_proof(self):
        for proof in ("I have no proof.", " ", "No proof", "I owe Wren 98 timber; I have no proof of her hoarding.",
                      "Day 42: I have 0 proof of theft. Wren threatened fire."):
            self.assertTrue(has_no_proof(proof, "Wren", self.NAMES), proof)
        for proof in ("I saw Wren's timber stolen on Day 41; I have no proof against Corin.", "I have proof Wren hid timber.",
                      "I saw Wren lie without evidence."):
            self.assertFalse(has_no_proof(proof, "Wren", self.NAMES), proof)

    def test_a_whisper_may_call_its_listener_but_not_talk_about_them(self):
        for text in ("Betray Odo. I know you threatened me.", "Trust me, we need Odo's wisdom."):
            self.assertTrue(talks_past("Odo", text), text)
        for text in ("Odo, vote yes.", "Odo: vote yes.", "Vote yes, Odo.", "Corin lies to you."):
            self.assertFalse(talks_past("Odo", text), text)

    def test_a_mixed_up_reply_loses_only_the_mixed_up_part(self):
        self.live(robbed_town(), FakeModel(accuse=only("Wren", "Odo", "nobody"), proof="I saw Tamsin steal food.", guilty="yes",
                                           whisper_to=only("Wren", "Odo", "nobody"), whisper="Betray Odo at dawn."))
        self.assertEqual([self.events(kind) for kind in ("accusation", "trial", "whisper")], [[], [], []])
        self.assertTrue(any(e["speaker"] == "Wren" and e["text"].startswith("some speech") for e in self.events("speech")))
        self.assertEqual(sum("was dropped" in e["text"] for e in self.events("trouble")), 2)

    def test_the_model_is_asked_only_once_more(self):
        asked = []

        def stubborn(role, prompt, fields, check=lambda r: r):
            reply = {name: FakeModel()._answer(name, kind, role, prompt) for name, kind in fields.items()}
            if "speech" in reply:
                reply["speech"] = f"{speaker(role)} speaks after {len(prompt)} letters"
            if "accuse" not in fields or speaker(role) != "Wren":
                return check(reply)
            for turn in range(3):
                asked.append(turn)
                try:
                    return check({**reply, "speech": ("first try", "second try", "third try")[turn], "accuse": "Odo", "proof": "I saw Tamsin steal food."})
                except ValueError:
                    continue
            raise AssertionError("never accepted")

        self.live(robbed_town(), stubborn)
        self.assertEqual((asked, self.events("accusation")), ([0, 1], []))

    def test_people_are_told_who_cannot_be_accused_today(self):
        town = replace(robbed_town(), tried={"Odo": 1})
        task, fields = prompts.private_choices(town, "Wren", 2)
        self.assertNotIn("Odo", fields["accuse"]["enum"])
        self.assertIn("Tried too recently to be accused again today: Odo.", task)
        self.assertNotIn("Tried too recently", prompts.private_choices(robbed_town(), "Wren", 2)[0])


class RecapAndBackups(Base):
    def test_an_accusation_without_a_trial_is_not_the_biggest_fight(self):
        town = robbed_town()
        town = replace(town, people=(*town.people, replace(town.people[0], name="Bo")))
        self.record.load_town(lambda: town)
        Day(town, self.record, FakeModel(accuse=only("Wren", "Odo", "nobody"))).live()
        self.assertEqual(self.record.recap(0)["fight"]["kind"], "accusation")

    def test_a_failed_backup_leaves_nothing_behind(self):
        self.record.load_town(starting_town)
        folder = self.folder / "backups"
        folder.mkdir()
        (folder / "t-2026-12-01.unfinished").write_text("half")
        (folder / "t-2026-12-01.unfinished-journal").write_text("half")
        copy = self.record.back_up("2026-12-02")
        self.assertEqual(list(folder.iterdir()), [copy])

    def test_the_recap_covers_only_the_days_missed(self):
        town = self.record.load_town(robbed_town)
        for accuse in ("nobody", "Odo", "nobody"):
            town = Day(town, self.record, FakeModel(accuse=only("Wren", accuse, "nobody"))).live()
        recap = self.record.recap(1)
        self.assertEqual((recap["last"], recap["counts"]["verdict"], recap["fight"]["kind"], recap["fight"]["day"]), (3, 1, "trial", 2))
        self.assertEqual([h["day"] for h in recap["headlines"]], [3, 2])
        self.assertIsNone(self.record.recap(2)["fight"])

    def test_one_backup_a_day_and_two_weeks_kept(self):
        town = self.record.load_town(starting_town)
        (self.folder / "backups").mkdir()
        mine = self.folder / "backups" / "t-notes.db"
        mine.write_text("not a backup")
        for day in range(1, 21):
            copy = self.record.back_up(f"2026-12-{day:02}")
        self.assertEqual(len(list(copy.parent.glob("t-2026*.db"))), BACKUPS_KEPT)
        self.assertTrue(mine.exists())
        self.assertEqual(copy, self.record.back_up("2026-12-20"))
        saved = type(self.record)(copy)
        self.addCleanup(saved.close)
        self.assertEqual(saved.load_town(None), town)

    @patch("builtins.print")
    def test_a_failed_backup_is_shown_and_the_town_goes_on(self, _):
        with patch("town.record.Record.back_up", side_effect=OSError("disk full")):
            loop = TownLoop(self.open_record, FakeModel(), last_day=1)
            loop.start()
            self.assertTrue(until(lambda: loop.status["state"] == "finished"))
            loop.join(5)
        self.assertEqual(loop.backup["error"], "disk full")


if __name__ == "__main__":
    unittest.main()
