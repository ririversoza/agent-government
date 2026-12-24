"""Councils, elections, work orders, the storekeeper and the town record."""
import json
from dataclasses import replace

from tests.fake_model import FakeModel, speaker
from tests.test_day import DayTests, only
from town.brain import BadReply, ask
from town.danger import find_dangers
from town.day import DEATH_WORDS, Day
from town.government import (after_recall, first_round, hold_election, holder, leader_needed, second_round, in_power, may_rally, next_election, posts_to_fill,
                             rally_strength, with_offices)
from town.people import starting_town
from town.work import Work, live_day, possible_work, store_queue
from town import prompts
from town.record import Record
from town.world import Law, town_from_dict, town_to_dict

NAMES = ["Tamsin", "Odo", "Wren"]
KEEPER = {"storekeeper": ("Wren", "Harvest Master")}


def ruled(**law):
    return replace(starting_town(), law=Law("x", "Law", **{"day": 1, **law}))


def kill(town, *names):
    return replace(town, people=tuple(p for p in town.people if p.name not in names))


class Rules(DayTests):
    REPLY = {"storekeeper": "Wren", "storekeeper_title": "none", "secretary": "Ghost"}

    def test_a_plan_can_never_name_a_leader(self):
        law = with_offices(Law("x", "x"), {**self.REPLY, "leader": "Odo"}, NAMES)
        self.assertEqual((law.leader, law.posts), (None, {"storekeeper": ("Wren", "storekeeper")}))

    def test_towns_with_the_old_ways_to_decide_still_load(self):
        data = town_to_dict(ruled(leader="Odo"))
        for key in ("chronicle", "chronicle_by", "chronicle_day", "kept_on"):
            del data[key]
        data["law"] |= {"method": "council", "council": ["Odo", "Wren"], "council_name": "C",
                        "posts": {"work_chief": ["Wren", "Boss"], "secretary": ["Odo", "Scribe"]}}
        town = town_from_dict(data)
        self.assertEqual(town.law, Law("x", "Law", "Odo", day=1, posts={"secretary": ("Odo", "Scribe")}))
        self.assertIn("more than half", town.law.describe(NAMES))
        del data["law"]["posts"]
        self.assertEqual(town_from_dict(data).law.posts, {})

    def test_offices_survive_saving(self):
        town = ruled(leader="Odo", posts=KEEPER)
        self.assertEqual(town_from_dict(json.loads(json.dumps(town_to_dict(town)))), town)

    def test_when_the_town_votes(self):
        town = ruled(leader="Odo", posts=KEEPER)
        self.assertEqual([d for d in range(2, 100) if leader_needed(town, d)], [30, 60, 90])
        self.assertEqual([d for d in range(1, 100) if posts_to_fill(kill(town, "Wren"), d)], [30, 60, 90])
        self.assertTrue(leader_needed(kill(town, "Odo"), 5) and leader_needed(starting_town(), 1) and leader_needed(starting_town(), 30))
        self.assertEqual([next_election(d) for d in (1, 29, 30)], [30, 30, 60])

    def test_a_leader_needs_more_than_half_of_the_votes(self):
        lots = lambda: iter((3, 1, 2)).__next__
        self.assertEqual(first_round({"a": "Odo", "b": "Odo", "c": "Wren"}, NAMES, lots()), ("Odo", ()))
        self.assertEqual(first_round({"a": "Odo", "b": "Wren"}, NAMES, lots()), (None, ("Wren", "Odo")))
        self.assertEqual(first_round({n: n for n in NAMES}, NAMES, lots()), (None, ("Odo", "Wren")))       # all level: lots
        self.assertEqual(first_round({"a": "Odo", "b": "Odo", "c": "Wren", "d": "Tamsin"}, NAMES, lots())[1][0], "Odo")

    def test_the_second_vote_draws_lots_only_for_a_tie(self):
        lots = lambda: iter((2, 1)).__next__
        self.assertEqual(second_round({"a": "Odo", "b": "Odo", "c": "Wren"}, ("Odo", "Wren"), lots()), ("Odo", False))
        self.assertEqual(second_round({"a": "Odo", "b": "Wren"}, ("Odo", "Wren"), lots()), ("Wren", True))
        self.assertEqual(second_round({}, ("Odo", "Wren"), lots()), ("Wren", True))

    def test_most_votes_wins_a_post_and_ties_go_to_the_holder(self):
        town = ruled(leader="Odo", posts={**KEEPER, "secretary": ("Odo", "Scribe")})
        ballots = {"Tamsin": {"storekeeper": "Odo", "secretary": "Tamsin"}, "Odo": {"storekeeper": "Odo", "secretary": "Odo"}}
        after, _ = hold_election(town, ["storekeeper", "secretary"], ballots, lambda: .5)
        self.assertEqual((after.law.leader, after.law.posts),
                         ("Odo", {"storekeeper": ("Odo", "Harvest Master"), "secretary": ("Odo", "Scribe")}))

    def test_how_many_must_rally(self):
        town = ruled(leader="Odo")
        self.assertEqual([rally_strength(town, NAMES[:n]) for n in range(4)], ["none", "none", "must", "must"])
        seven = replace(town, people=tuple(replace(town.people[0], name=f"P{i}") for i in range(7)))
        self.assertEqual([rally_strength(seven, ["x"] * n) for n in (2, 3, 4)], ["none", "heard", "must"])

    def test_removing_a_leader_needs_over_half_of_the_whole_town(self):
        town = ruled(leader="Odo", food_share=2, posts=KEEPER)
        kept, removed = after_recall(town, {"Wren": True}, 5)
        self.assertEqual((kept.law, removed, [may_rally(kept, d) for d in (8, 9)]), (town.law, False, [False, True]))
        freed, removed = after_recall(town, {"Wren": True, "Tamsin": True, "Odo": False}, 5)
        self.assertEqual((removed, in_power(freed), freed.law.food_share, freed.law.posts), (True, (), 2, KEEPER))

    def test_nobody_can_rally_without_a_leader(self):
        self.assertFalse(may_rally(ruled(), 5))
        self.assertFalse(may_rally(kill(ruled(leader="Odo"), "Odo"), 5))

    def test_an_empty_post_is_said_to_be_empty(self):
        self.assertIn("The post of Scribe is empty", Law("x", "x", posts={"secretary": ("Ghost", "Scribe")}).describe(NAMES))

    def test_a_post_cannot_take_a_name_that_confuses_people(self):
        for title in ("Secretary", "'Leader.'", "the odo", "None"):
            law = with_offices(Law("x", "x"), {**self.REPLY, "storekeeper_title": title, "secretary": "Odo", "secretary_title": 'Scribe" of all'}, NAMES)
            self.assertEqual([t for _, t in law.posts.values()], ["storekeeper", "Scribe' of all"], title)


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
        town = Day(ruled(posts=KEEPER), self.record, self.fails(model, lambda _, f: "storekeeper_title" in f)).live()
        self.assertEqual((town.law.food_share, town.law.posts), (1, KEEPER))

    def test_only_real_deaths_are_refused(self):
        for text, is_death in (("This winter Odo claimed the store.", False), ("Despite the storm Odo claims he will farm.", False),
                               ("Starvation still claimed Wren.", True), ("Hunger is claiming lives.", True),
                               ("Three lives claimed by hunger.", True)):
            self.assertEqual(bool(DEATH_WORDS.search(text)), is_death, text)

    def test_an_unusable_speech_does_not_cost_a_rally(self):
        model = FakeModel(rally="yes", remove="yes", speech=lambda role, n: f"{speaker(role)}: x" if speaker(role) == "Wren" else f"s {n}")
        self.live(ruled(leader="Odo"), model)
        self.assertEqual(sorted(self.events("rally")[0]["data"]), ["Tamsin", "Wren"])

    def test_the_page_shows_a_new_government_at_once(self):
        seen, model = [], FakeModel(leader="Wren", offices="none", rally="yes", remove="yes", propose="yes", food_share=1)
        def ask(role, prompt, fields, check=lambda reply: reply):
            if "propose" in fields or "plan_1" in fields:
                seen.append(self.record.day(30)["town"]["law"]["leader"])
            return model(role, prompt, fields, check)
        Day(replace(ruled(leader="Odo"), day=29), self.record, ask).live()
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

    def test_a_plan_can_set_up_officials_but_never_touches_the_leader(self):
        for offices, posts in (("change them", {"storekeeper": ("Tamsin", "Harvest Master")}), ("none", {})):
            model = FakeModel(propose=only("Wren", "yes"), offices=offices, storekeeper="Tamsin", storekeeper_title="Harvest Master",
                              food_share=1, plan_1="yes", leader="Wren", method="leader")
            town = self.live(ruled(leader="Odo", posts=KEEPER), model)
            self.assertEqual((town.law.food_share, town.law.leader, town.law.posts), (1, "Odo", posts))
            self.assertEqual(self.events("law")[-1]["data"]["leader"], "Odo")
        self.assertFalse(any("method" in prompt for _, prompt in model.seen))

    def test_the_leader_speaks_first(self):
        for leader in NAMES:
            record = Record(":memory:")
            Day(ruled(leader=leader), record, FakeModel()).live()
            self.assertEqual(next(e["speaker"] for e in record.events_of(1) if e["kind"] == "speech"), leader)

    def test_election_day_is_one_event_for_every_post(self):
        town = replace(ruled(leader="Odo", posts=KEEPER), day=29)
        town = self.live(town, FakeModel(leader="Wren", storekeeper="Odo"))
        self.assertEqual((town.law.leader, town.law.posts["storekeeper"][0]), ("Wren", "Odo"))
        [result] = self.events("election", 30)
        self.assertEqual(result["data"], {"leader": ["Wren"], "storekeeper": ["Odo"]})
        kinds = [e["kind"] for e in self.record.events_of(30)]
        self.assertLess(kinds.index("election"), kinds.index("clerk"))
        self.assertTrue(all(e["private"] for e in self.events("vote", 30)))

    def test_a_regular_election_nobody_votes_in_ends_the_term(self):
        broken = self.fails(FakeModel(), lambda _, f: set(f) == {"reason", "leader"})
        town = Day(replace(ruled(leader="Odo"), day=29), self.record, broken).live()
        self.assertIsNone(town.law.leader)
        self.assertEqual(self.live(town, FakeModel(leader="Odo")).law.leader, "Odo")
        self.assertEqual(len(self.events("election", 31)), 1)

    def test_the_pause_after_a_failed_recall_is_only_for_that_leader(self):
        for winner, kept_on in (("Odo", 29), ("Wren", 0)):
            town = Day(replace(ruled(leader="Odo"), day=29, kept_on=29), Record(":memory:"), FakeModel(leader=winner)).live()
            self.assertEqual(town.kept_on, kept_on)

    def test_a_removed_leader_is_replaced_the_next_morning(self):
        town = self.live(ruled(leader="Odo"), FakeModel(rally="yes", remove="yes"))
        self.assertIsNone(town.law.leader)
        self.assertIn("has no leader now", prompts.situation(town, 1))
        self.assertEqual(self.live(town, FakeModel(leader="Wren")).law.leader, "Wren")
        self.assertEqual(len(self.events("election", 2)), 1)

    def test_a_town_can_remove_a_tyrant_and_vote_on_plans_the_same_day(self):
        town = ruled(leader="Odo")
        model = FakeModel(rally="yes", remove=only("Odo", "no", "yes"), propose=only("Wren", "yes"), food_share=2, plan_1="yes")
        town = self.live(town, model)
        self.assertEqual((town.law.author, in_power(town)), ("Wren", ()))
        self.assertEqual(self.events("rally")[0]["data"], ["Wren", "Tamsin"])      # Odo is not asked
        self.assertIn("2 of 3 voted to remove Odo", self.events("recall")[0]["text"])

    def test_the_clerk_can_refuse_a_small_rally_but_not_remove_anyone(self):
        town = ruled(leader="Odo")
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
        self.live(ruled(leader="Wren"), model)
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
        posts = {post: ("Ghost", "Boss") for post in ("storekeeper", "secretary")}
        town = self.live(ruled(leader="Ghost", posts=posts))
        self.assertIsNone(holder(town, "storekeeper"))
        self.assertIn(town.law.leader, town.names())
        later = self.live(replace(town, day=29)).law
        self.assertTrue({later.leader, *(name for name, _ in later.posts.values())} <= set(town.names()))
