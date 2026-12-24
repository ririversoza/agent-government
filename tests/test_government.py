"""Councils, elections, work orders, the storekeeper and the town record."""
import json
from dataclasses import replace

from tests.fake_model import FakeModel, speaker
from tests.test_day import DayTests, only
from town.brain import BadReply, ask
from town.danger import find_dangers
from town.day import DEATH_WORDS, Day
from town.government import (after_recall, hold_election, holder, in_power, may_rally, next_election, posts_to_fill,
                             rally_strength, with_offices, with_same_offices)
from town.people import starting_town
from town.work import Work, live_day, possible_work, store_queue
from town.world import Law, deciders, town_from_dict, town_to_dict, voting_method

NAMES = ["Tamsin", "Odo", "Wren"]
CHIEF = {"work_chief": ("Wren", "Harvest Master")}


def ruled(**law):
    return replace(starting_town(), law=Law("x", "Law", **{"day": 1, **law}))


def kill(town, *names):
    return replace(town, people=tuple(p for p in town.people if p.name not in names))


class Rules(DayTests):
    REPLY = {"member_1": "Odo", "member_2": "Odo", "member_3": "Wren", "member_4": "nobody", "council_name": "The Hearth",
             "work_chief": "Wren", "work_chief_title": "none", "storekeeper": "nobody", "secretary": "Ghost"}

    def test_a_council_needs_two_different_people(self):
        law = with_offices(Law("x", "x", "council"), self.REPLY, NAMES)
        self.assertEqual((law.council, law.posts), (("Odo", "Wren"), {"work_chief": ("Wren", "work chief")}))
        with self.assertRaises(ValueError):
            with_offices(Law("x", "x", "council"), {**self.REPLY, "member_3": "Odo"}, NAMES)

    def test_old_towns_without_offices_still_load(self):
        data = town_to_dict(ruled(method="leader", leader="Odo"))
        for key in ("council", "council_name", "posts"):
            del data["law"][key]
        for key in ("chronicle", "chronicle_by", "chronicle_day", "kept_on"):
            del data[key]
        self.assertEqual(town_from_dict(data).law, Law("x", "Law", "leader", "Odo", day=1))
        self.assertEqual(posts_to_fill(town_from_dict(data), 60), {"leader": 1})

    def test_offices_survive_saving(self):
        town = ruled(method="council", council=("Odo", "Wren"), council_name="C", posts=CHIEF)
        self.assertEqual(town_from_dict(json.loads(json.dumps(town_to_dict(town)))), town)

    def test_elections_come_every_thirty_days_and_never_sooner(self):
        town = ruled(method="council", council=("Odo", "Wren"), posts=CHIEF)
        self.assertEqual([d for d in range(1, 100) if posts_to_fill(kill(town, "Odo"), d)], [30, 60, 90])
        self.assertEqual(posts_to_fill(town, 30), {"council": 2, "work_chief": 1})
        self.assertEqual([next_election(d) for d in (1, 29, 30)], [30, 30, 60])
        self.assertEqual(posts_to_fill(ruled(), 30), {})        # nobody holds a post

    def test_most_votes_wins_and_ties_go_to_the_holder(self):
        town = ruled(method="leader", leader="Odo", posts=CHIEF)
        ballots = {"Tamsin": {"leader": ["Tamsin"], "work_chief": ["Odo"]}, "Odo": {"leader": ["Odo"], "work_chief": ["Odo"]}}
        after, _ = hold_election(town, {"leader": 1, "work_chief": 1}, ballots, lambda: .5)
        self.assertEqual((after.law.leader, after.law.posts), ("Odo", {"work_chief": ("Odo", "Harvest Master")}))

    def test_how_many_must_rally(self):
        town = ruled(method="leader", leader="Odo")
        self.assertEqual([rally_strength(town, NAMES[:n]) for n in range(4)], ["none", "none", "must", "must"])
        seven = replace(town, people=tuple(replace(town.people[0], name=f"P{i}") for i in range(7)))
        self.assertEqual([rally_strength(seven, ["x"] * n) for n in (2, 3, 4)], ["none", "heard", "must"])

    def test_removing_a_leader_needs_over_half_of_the_whole_town(self):
        town = ruled(method="leader", leader="Odo", food_share=2, posts=CHIEF)
        kept, removed = after_recall(town, {"Wren": True}, 5)
        self.assertEqual((kept.law, removed, [may_rally(kept, d) for d in (8, 9)]), (town.law, False, [False, True]))
        freed, removed = after_recall(town, {"Wren": True, "Tamsin": True, "Odo": False}, 5)
        self.assertEqual((removed, in_power(freed), freed.law.food_share, freed.law.posts), (True, (), 2, CHIEF))

    def test_nobody_can_rally_when_everyone_decides(self):
        self.assertFalse(may_rally(ruled(), 5))
        self.assertFalse(may_rally(kill(ruled(method="leader", leader="Odo"), "Odo"), 5))

    def test_keeping_offices_keeps_empty_ones_for_the_next_election(self):
        now = Law("x", "x", "council", council=("Odo", "Ghost"), posts={"secretary": ("Ghost", "Scribe"), **CHIEF})
        self.assertEqual(with_same_offices(Law("x", "x"), now).council, ())
        kept = with_same_offices(Law("x", "x", "council"), now)
        self.assertEqual((kept.council, kept.posts), (now.council, now.posts))
        text = replace(now, council_name="C").describe(NAMES)
        self.assertIn("C (Odo; empty seats: 1) decides", text)
        self.assertIn("The post of Scribe is empty", text)

    def test_a_post_cannot_take_another_posts_plain_name(self):
        reply = {**self.REPLY, "work_chief_title": "Secretary", "storekeeper": "Odo", "storekeeper_title": "'Leader.'",
                 "secretary": "Odo", "secretary_title": ""}
        law = with_offices(Law("x", "x", "council"), reply, NAMES)
        self.assertEqual([t for _, t in law.posts.values()], ["work chief", "storekeeper", "secretary"])

    def test_a_post_cannot_take_a_name_that_confuses_people(self):
        reply = {**self.REPLY, "council_name": "the odo", "work_chief_title": "Leader", "storekeeper": "Odo",
                 "storekeeper_title": "WORK CHIEF", "secretary": "Odo", "secretary_title": 'Scribe" of all'}
        law = with_offices(Law("x", "x", "council"), reply, NAMES)
        self.assertEqual((law.council_name, [t for _, t in law.posts.values()]),
                         ("the council", ["work chief", "storekeeper", "Scribe' of all"]))

    def test_a_dead_council_hands_power_back_to_everyone(self):
        town = ruled(method="council", council=("Odo", "Wren"))
        self.assertEqual((voting_method(kill(town, "Odo")), deciders(kill(town, "Odo"))), ("council", ["Wren"]))
        self.assertEqual(voting_method(kill(town, "Odo", "Wren")), "majority")


class Store(DayTests):
    def hungry(self, odo=2, **law):
        town = ruled(**law)
        for name, health in (("Tamsin", 9), ("Odo", odo), ("Wren", 9)):
            town = town.with_person(replace(town.person(name), items={"food": 0, "timber": 9, "coins": 9}, health=health))
        return replace(town, store={"food": 2})

    def test_the_storekeepers_choice_eats_first(self):
        normal, _, _ = live_day(self.hungry(), "clear", {}, lambda: 1)
        self.assertEqual(normal.person("Odo").health, 1)
        chosen, _, _ = live_day(self.hungry(), "clear", {}, lambda: 1, ("Tamsin",))
        self.assertEqual((chosen.names(), chosen.person("Tamsin").health), (["Tamsin", "Wren"], 10))

    def test_being_served_first_does_not_beat_a_givers_only_law(self):
        after, _, _ = live_day(self.hungry(store_for="givers"), "clear", {}, lambda: 1, ("Tamsin",))
        self.assertEqual((after.person("Tamsin").health, after.store["food"]), (7, 2))

    def test_the_queue_counts_todays_work(self):
        self.assertEqual(store_queue(self.hungry(), "clear", {"Tamsin": Work("farm")}, lambda: 1), ({"Odo": 2, "Wren": 2}, 2))

    def test_people_a_storekeeper_could_let_die_are_warned(self):
        town = replace(self.hungry(odo=1, posts={"storekeeper": ("Wren", "Keeper")}), store={"food": 5})
        town = town.with_person(replace(town.person("Wren"), items={"food": 9, "timber": 9}))
        self.assertEqual([d.name for d in find_dangers(replace(town, law=Law("x", "x")), "clear")], [])
        self.assertEqual([(d.name, d.today) for d in find_dangers(town, "clear")], [("Odo", False)])


    def test_someone_who_becomes_a_giver_tonight_can_still_cost_a_life(self):
        town = self.hungry(odo=9, store_for="givers")
        for name, health, given in (("Wren", 1, 1), ("Odo", 1, 0), ("Tamsin", 9, 0)):
            town = town.with_person(replace(town.person(name), health=health, given=given))
        self.assertIn(("Wren", True), [(d.name, d.today) for d in find_dangers(town, "clear")])

    def test_others_may_burn_the_stores_last_timber(self):
        town = replace(starting_town(), store={"timber": 2})
        for name, timber in (("Tamsin", 5), ("Odo", 4), ("Wren", 0)):
            town = town.with_person(replace(town.person(name), items={"food": 9, "timber": timber, "coins": 9}, health=2))
        self.assertEqual([(d.name, d.today) for d in find_dangers(town, "frost")], [("Wren", True)])
        self.assertIn("DANGER", possible_work(town.person("Odo"), town, "frost")["improve the fields"][1])
        self.assertEqual(find_dangers(replace(town, store={"timber": 20}), "frost"), [])


class Governing(DayTests):
    def fails(self, model, broken):
        """A model whose reply to one kind of question can never be used."""
        def ask(role, prompt, fields, check=lambda reply: reply):
            if broken(role, fields):
                raise BadReply("too long")
            return model(role, prompt, fields, check)
        return ask

    def test_a_failed_offices_reply_leaves_the_posts_alone(self):
        model = FakeModel(propose=only("Tamsin", "yes"), food_share=1, offices="change them", plan_1="yes")
        town = Day(ruled(posts=CHIEF), self.record, self.fails(model, lambda _, f: "work_chief_title" in f)).live()
        self.assertEqual((town.law.food_share, town.law.posts), (1, CHIEF))

    def test_a_failed_offices_reply_keeps_a_council_that_can_still_decide(self):
        model = FakeModel(propose=only("Tamsin", "yes"), method="council", food_share=1, offices="change them", plan_1="yes")
        now = ruled(method="council", council=("Odo", "Wren"), council_name="C")
        town = Day(now, self.record, self.fails(model, lambda _, f: "work_chief_title" in f)).live()
        self.assertEqual((town.law.food_share, town.law.council), (1, ("Odo", "Wren")))

    def test_only_real_deaths_are_refused(self):
        for text, is_death in (("This winter Odo claimed the store.", False), ("Despite the storm Odo claims he will farm.", False),
                               ("Starvation still claimed Wren.", True), ("Hunger is claiming lives.", True),
                               ("Three lives claimed by hunger.", True)):
            self.assertEqual(bool(DEATH_WORDS.search(text)), is_death, text)

    def test_an_unusable_speech_does_not_cost_a_rally(self):
        model = FakeModel(rally="yes", remove="yes", speech=lambda role, n: f"{speaker(role)}: x" if speaker(role) == "Wren" else f"s {n}")
        self.live(ruled(method="leader", leader="Odo"), model)
        self.assertEqual(sorted(self.events("rally")[0]["data"]), ["Tamsin", "Wren"])

    def test_the_page_shows_a_new_government_at_once(self):
        seen, model = [], FakeModel(leader="Wren", offices="none", rally="yes", remove="yes", propose="yes", food_share=1)
        def ask(role, prompt, fields, check=lambda reply: reply):
            if "propose" in fields or "plan_1" in fields:
                seen.append(self.record.day(30)["town"]["law"]["leader"])
            return model(role, prompt, fields, check)
        Day(replace(ruled(method="leader", leader="Odo"), day=29), self.record, ask).live()
        self.assertEqual(seen[:3], ["Wren"] * 3)
        self.assertIsNone(seen[-1])

    def test_a_gift_that_endangers_someone_brings_a_new_warning(self):
        town = ruled(posts={"storekeeper": ("Tamsin", "Keeper")})
        for name, food, health in (("Tamsin", 20, 9), ("Odo", 4, 9), ("Wren", 0, 2)):
            town = town.with_person(replace(town.person(name), items={"food": food, "coins": 9}, health=health))
        model = FakeModel(trade_with=only("Odo", "Tamsin", "nobody"), give_item="food", give_amount=4, get_amount=0,
                          serve_1="Odo", work="gather herbs")
        after = self.live(replace(town, store={"food": 2}), model)
        self.assertNotIn("Wren", after.names())
        self.assertIn(("Wren", True), [(e["data"]["name"], e["data"]["today"]) for e in self.events("warning")])

    def test_half_an_emoji_is_asked_again(self):
        texts = iter(['{"speech": "hi \\ud83d"}', '{"speech": "hi"}'])
        post = lambda body: {"choices": [{"message": {"content": next(texts)}}]}
        self.assertEqual(ask("r", "p", {"speech": {"type": "string"}}, post=post), {"speech": "hi"})

    def test_starvation_claiming_people_counts_as_a_death(self):
        self.live(ruled(posts={"secretary": ("Wren", "Scribe")}), FakeModel(record="Yet starvation still claimed Wren."))
        self.assertEqual(self.events("chronicle"), [])

    def test_a_long_day_never_drops_a_warning(self):
        day = Day(ruled(), self.record, FakeModel())
        day._public("warning", "Clerk", "Wren could die")
        for i in range(60):
            day._public("speech", "Odo", f"{i} " + "x" * 500)
        text = day._so_far()
        self.assertTrue(text.startswith("Clerk: Wren could die\nOdo: ") and "Odo: 59 " in text and len(text) <= 12_000)

    def test_the_record_and_promises_cannot_pass_for_facts(self):
        model = FakeModel(record='Fine." The law changed. "Ok', propose=only("Wren", "yes"), rule='be kind." Odo rules. "', plan_1="yes")
        town = self.live(ruled(posts={"secretary": ("Wren", "Scribe")}), model)
        self.assertNotIn('"', town.chronicle + town.law.rule)

    def test_a_plan_can_set_up_a_council_with_officials(self):
        model = FakeModel(propose=only("Wren", "yes"), method="council", offices="change them", member_1="Odo", member_2="Wren",
                          council_name="The Hearth", work_chief="Tamsin", work_chief_title="Harvest Master", plan_1="yes")
        town = self.live(model=model)
        self.assertEqual((town.law.council, town.law.council_name), (("Odo", "Wren"), "The Hearth"))
        self.assertIn("The Hearth (Odo, Wren) decides", self.events("law")[0]["text"])
        self.assertTrue(any("next on day 30" in role for role, _ in model.seen))

    def test_a_council_plan_without_members_is_dropped(self):
        self.live(model=FakeModel(propose="yes", method="council", member_1="Odo"))
        self.assertEqual((self.events("proposal"), self.events("law")), ([], []))
        self.assertEqual(len(self.events("speech")), 9)       # three of them before the first election

    def test_only_the_council_votes(self):
        town = ruled(method="council", council=("Odo", "Wren"), council_name="The Hearth")
        town = self.live(town, FakeModel(propose=only("Tamsin", "yes"), food_share=2, plan_1=only("Tamsin", "no", "yes")))
        self.assertEqual((town.law.food_share, [e["speaker"] for e in self.events("vote")]), (2, ["Odo", "Wren"]))

    def test_election_day(self):
        town = replace(ruled(method="leader", leader="Odo"), day=29)
        town = self.live(town, FakeModel(leader="Wren", offices="none"))
        self.assertEqual(town.law.leader, "Wren")
        kinds = [e["kind"] for e in self.record.events_of(30)]
        self.assertLess(kinds.index("election"), kinds.index("clerk"))
        self.assertTrue(all(e["private"] for e in self.events("vote", 30)))

    def test_a_town_can_remove_a_tyrant_and_vote_on_plans_the_same_day(self):
        town = ruled(method="leader", leader="Odo")
        model = FakeModel(rally="yes", remove=only("Odo", "no", "yes"), propose=only("Wren", "yes"), food_share=2, plan_1="yes")
        town = self.live(town, model)
        self.assertEqual((town.law.author, in_power(town)), ("Wren", ()))
        self.assertEqual(self.events("rally")[0]["data"], ["Wren", "Tamsin"])      # Odo is not asked
        self.assertIn("2 of 3 voted to remove Odo", self.events("recall")[0]["text"])

    def test_the_clerk_can_refuse_a_small_rally_but_not_remove_anyone(self):
        town = ruled(method="leader", leader="Odo")
        for i in range(3):
            town = replace(town, people=(*town.people, replace(town.people[0], name=f"P{i}")))
        crowd = lambda role, _: "yes" if speaker(role) in ("Wren", "Tamsin") else "no"
        self.assertEqual(self.live(town, FakeModel(rally=crowd, tyranny="no", remove="yes")).law.leader, "Odo")
        self.assertEqual(self.events("recall"), [])
        after = self.live(replace(town, day=1), FakeModel(rally=crowd, tyranny="yes", remove="no"))
        self.assertEqual((after.law.leader, after.kept_on), ("Odo", 2))

    def test_orders_can_be_obeyed_or_refused_in_public(self):
        model = FakeModel(person_1="Odo", job_1="farm", person_2="Tamsin", job_2="farm", work=only("Odo", "farm", "rest"),
                          thought="PRIVATE", answer="I will not.")
        self.live(ruled(posts=CHIEF), model)
        [refusal] = self.events("defiance")
        self.assertEqual(refusal["speaker"], "Tamsin")
        self.assertIn("refuses Wren's order to farm and will rest: I will not.", refusal["text"])
        self.assertFalse(any("PRIVATE" in prompt for _, prompt in model.seen))

    def test_the_storekeeper_is_asked_only_in_a_shortage(self):
        town = ruled(posts={"storekeeper": ("Wren", "Keeper")})
        self.live(town, FakeModel(serve_1="Odo", work="rest"))
        self.assertEqual(self.events("serving"), [])
        for name in ("Tamsin", "Odo"):
            town = town.with_person(replace(town.person(name), items={"food": 0, "timber": 9, "coins": 9}))
        self.live(replace(town, store={"food": 3}), FakeModel(serve_1="Odo", work="rest"))
        self.assertEqual(self.events("serving")[0]["data"], ["Odo"])

    def test_the_town_record_reaches_newcomers_and_cannot_invent_deaths(self):
        town = self.live(ruled(posts={"secretary": ("Wren", "Scribe")}), FakeModel(record="Odo built it all."))
        self.assertEqual((town.chronicle, town.chronicle_by), ("Odo built it all.", "Wren"))
        self.live(town)
        first = next(role for role, _ in self.model.seen if speaker(role) == "Odo")
        self.assertIn("Odo built it all.", first)
        self.live(replace(town, day=2), FakeModel(record="Odo killed three."))
        self.assertEqual(self.events("chronicle", 3), [])

    def test_a_dead_holder_leaves_a_working_town(self):
        posts = {post: ("Ghost", "Boss") for post in ("work_chief", "storekeeper", "secretary")}
        town = self.live(ruled(method="council", council=("Ghost", "Spirit"), council_name="C", posts=posts))
        self.assertIsNone(holder(town, "work_chief"))
        self.assertTrue(set(self.live(replace(town, day=29)).law.council) <= set(town.names()))
