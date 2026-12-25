"""Delegates from other towns, how they are received, and war."""
import unittest
from dataclasses import replace

from tests.fake_model import FakeModel
from tests.test_kingdom import NAMES, town_of
from town import abroad, delegate_prompts, mind, observer, prompts
from town.day import Day
from town.people import free_name
from town.record import Record, snapshot
from town.work import possible_work
from town.world import STORE, shorten, town_from_dict, town_to_dict

VISIT = {"visitors": "yes", "visitors_from": "Highmere", "visitors_count": 2, "visitors_in_days": 0, "visitors_stay_days": 1,
         "visitors_gift": "timber", "visitors_purpose": "to ask who the heirs are", "why": "HIDDEN"}
KIND = {"supper_from": STORE, "fire": "yes", "gift_from": STORE, "gift_item": "food", "gift_amount": 4}
RUDE = {"supper_from": "nothing", "fire": "no", "give_supper": "no", "gift_from": "nothing"}


def stocked(day=2, store=None, **society):
    town = town_of(day=day)
    return replace(town, store={**town.store, **(store or {"food": 60, "timber": 60, "coins": 20})}, voted_on=day, society={**town.society, **society})


def enemy_of(town, next_raid, told=True, standing=-6):
    war = {"since": 1, "told": told, "next": next_raid, "raids": 0, "tribute": 11}
    return replace(town, society={**town.society, "abroad": {"towns": {"Highmere": {"standing": standing, "history": [], "war": war}}, "visit": None, "met": []}})


class AbroadTests(unittest.TestCase):
    def setUp(self):
        self.record = Record(":memory:")

    def tearDown(self):
        self.record.close()

    def live(self, town, notice=None, **special):
        if notice:
            self.record.post_notice(notice)
        self.model = FakeModel(**special)
        return Day(town, self.record, self.model).live()

    def events(self, kind, day=None):
        return [e for e in self.record.events_of(day or self.day_of) if e["kind"] == kind]

    def texts(self, kind, day):
        return " ".join(e["text"] for e in self.record.events_of(day) if e["kind"] == kind)


class Visits(AbroadTests):
    def test_announced_delegates_come_with_a_gift_ask_and_leave(self):
        town = self.live(stocked(), "Two delegates from Highmere visit.", **VISIT, **KIND)
        self.assertIn("arrive from the town of Highmere", self.texts("guests", 3))
        self.assertIn("6 timber", self.texts("guests", 3))
        talks = [e for e in self.record.events_of(3) if e["kind"] == "guest_talk"]
        self.assertEqual(len({e["speaker"] for e in talks}), 2)
        self.assertIsNone(abroad.visit(town))
        self.assertEqual(abroad.standing(town, "Highmere"), 3)       # fed 2, warm 1, gift 2, talks -2 (the fake model answers with the lowest)
        self.assertEqual(len(town.people), len(NAMES))

    def test_they_never_vote_work_or_count_as_people(self):
        special = {**VISIT, "visitors_stay_days": 3}
        town = self.live(stocked(), "Delegates!", **special, **KIND)
        guests = abroad.guests(town)
        self.assertEqual(len(guests), 2)
        self.assertFalse(set(guests) & set(town.names()))
        self.assertFalse([e for e in self.record.events_of(3) if e["kind"] in ("vote", "thought", "arrival") and e["speaker"] in guests])
        self.assertNotIn(guests[0], town.society["minds"])

    def test_the_stay_survives_a_restart(self):
        town = self.live(stocked(), "Delegates!", **{**VISIT, "visitors_stay_days": 2}, **KIND)
        again = town_from_dict(town_to_dict(town))
        after = self.live(again, **KIND)
        self.assertIsNone(abroad.visit(after))
        self.assertEqual(abroad.towns(after)["Highmere"]["history"][-1]["day"], 4)

    def test_the_plan_is_secret_until_they_come(self):
        town = self.live(stocked(), "Delegates in two days.", **{**VISIT, "visitors_in_days": 2, "visitors_from": "Zedville"})
        self.assertEqual(town.society["visits_coming"][0]["from"], "Zedville")
        self.assertNotIn("Zedville", str(snapshot(town)))
        self.assertNotIn("Zedville", str(observer.frame(self.record.db, 3, "")))
        self.assertNotIn("Zedville", str(self.record.psychology(town_to_dict(town), "Ada")["community"]))
        for role, prompt in self.model.seen:
            if "secretly decide" not in role:
                for word in ("Zedville", "HIDDEN", "visitors_", "Sends delegates", "secretly"):
                    self.assertNotIn(word, role + prompt)

    def test_a_guest_name_is_never_reused(self):
        town = self.live(stocked(), "Delegates!", **VISIT, **KIND)
        met = abroad.names_met(town)
        self.assertNotEqual(free_name(town, met[0])[0], met[0])

    def test_delegates_are_told_nothing_about_how_families_come_about_or_who_sent_the_notice(self):
        self.live(stocked(), "Delegates!", **VISIT, **KIND)
        roles = [role + prompt for role, prompt in self.model.seen if "a delegate from the town of" in role]
        self.assertTrue(roles)
        for text in roles:
            self.assertIn("who the heirs are", text)
            for word in ("affection", "marry", "secretly", "be born", "attraction"):
                self.assertNotIn(word, text)

    def test_at_most_three_visits_wait(self):
        town = stocked()
        for _ in range(5):
            town, plan = abroad.plan_visit(town, 9, "Any", 9, 9, "any", "")
        self.assertIsNone(plan)
        self.assertEqual(len(town.society["visits_coming"]), 3)
        self.assertEqual((town.society["visits_coming"][0]["count"], town.society["visits_coming"][0]["stay"]), (3, 3))

    def test_a_thief_can_rob_a_guest(self):
        special = {**VISIT, **KIND, "steal_from": lambda role, prompt: next(iter(day.town.society["abroad"]["visit"]["guests"]))["name"] if role.startswith("You are Kit,") else "nobody",
                   "steal_item": "coins"}
        self.record.post_notice("Delegates!")
        day = Day(stocked(), self.record, FakeModel(**special))
        town = day.live()
        self.assertIn("robbed (-4)", self.texts("guests", 3))
        self.assertIn("secretly took 3 coins", self.texts("truth", 3))
        self.assertEqual(abroad.standing(town, "Highmere"), -1)


class Reception(unittest.TestCase):
    def stay(self, **change):
        town, _ = abroad.plan_visit(stocked(), 3, "Highmere", 2, 2, "food", "")
        town, came = abroad.arrive(town, 3)
        self.assertTrue(came)
        return abroad.treated(town, days=2, **change)

    def after(self, opinions=(0, 0), **change):
        town, _, after, _ = abroad.leave(self.stay(**change), list(opinions), 4)
        return after, abroad.towns(town)["Highmere"]["war"]

    def test_deeds_count_more_than_words(self):
        self.assertEqual(self.after(fed=2, warmed=2, returned=4)[0], 5)
        self.assertEqual(self.after()[0], -5)

    def test_the_worst_words_never_start_a_war_on_their_own(self):
        for start in range(-4, 11):
            for deeds in ({"fed": 2, "warmed": 2}, {"fed": 1, "warmed": 1}, {"fed": 2}, {"warmed": 2}, {"fed": 2, "stolen": 1}, {}):
                town = self.stay(**deeds)
                town = abroad._with_town(town, "Highmere", standing=start)
                facts = start + sum(points for points, _ in abroad.reception(abroad.visit(town)))
                town, _, after, _ = abroad.leave(town, [-2, -2], 4)
                if facts > abroad.WAR_AT:
                    self.assertIsNone(abroad.towns(town)["Highmere"]["war"], (start, deeds))

    def test_a_good_visit_ends_a_war(self):
        town = abroad._with_town(self.stay(fed=2, warmed=2, returned=3), "Highmere", standing=-7, war={"told": True, "next": 9, "raids": 0, "tribute": 8})
        town, _, after, _ = abroad.leave(town, [1], 4)
        self.assertIsNone(abroad.towns(town)["Highmere"]["war"])
        self.assertGreater(after, abroad.WAR_AT)


class ReviewFindings(AbroadTests):
    def test_guests_keep_coming_after_every_name_is_used(self):
        town = stocked()
        for day in range(3, 60):
            town, _ = abroad.plan_visit(town, day, "Highmere", 3, 1, "none", "")
            town, came = abroad.arrive(town, day)
            self.assertTrue(came)
            town, *_ = abroad.leave(town, [], day)
        self.assertEqual(len(set(abroad.names_met(town))), 57 * 3)

    def test_the_day_ends_even_if_nobody_lives_through_supper(self):
        town = stocked(store={"food": 0, "timber": 0, "coins": 0})
        town = replace(town, people=tuple(replace(p, health=1, items={}) for p in town.people))
        after = self.live(town, "Delegates!", **{**VISIT, "visitors_gift": "none"}, **RUDE)
        self.assertEqual((after.people, abroad.visit(after)), ((), None))

    def test_paying_one_enemy_never_lets_another_come_unannounced(self):
        town = enemy_of(stocked(), 3)
        town = abroad._with_town(town, "Saltford", standing=-6, war={"since": 1, "told": True, "next": 3, "raids": 0, "tribute": 11})
        after = self.live(town, answer=lambda role, prompt: "pay 11 food" if "Highmere has threatened" in prompt.split("\n\n")[-1] else "refuse")
        self.assertIsNone(abroad.towns(after)["Highmere"]["war"])
        self.assertEqual(self.texts("raid", 3), "")
        self.assertNotIn("Saltford have been seen", self.texts("threat", 3))
        self.assertEqual(abroad.towns(after)["Saltford"]["war"]["next"], 4)

    def test_good_treatment_ends_a_war_from_any_depth(self):
        town, _ = abroad.plan_visit(stocked(), 3, "Highmere", 2, 1, "none", "")
        town, _ = abroad.arrive(town, 3)
        town = abroad._with_town(abroad.treated(town, days=1, fed=1, warmed=1), "Highmere", standing=-10, war={"told": True, "next": 9, "raids": 0, "tribute": 8})
        town, *_ = abroad.leave(town, [-2, -2], 3)
        self.assertIsNone(abroad.towns(town)["Highmere"]["war"])

    def test_names_that_are_no_names_or_belong_to_others(self):
        for wished in ("none", "Any", "unknown", "the Clerk", "-Ada", "Ada'", "Highmere", "nobody"):
            town, _ = abroad.plan_visit(stocked(), 3, "the town of Highmere", 1, 1, "none", "", wished)
            town, _ = abroad.arrive(town, 3)
            self.assertIn(abroad.guests(town)[0], abroad.GUEST_NAMES, wished)
            self.assertEqual(abroad.visit(town)["from"], "Highmere")

    def test_two_guests_never_share_a_name(self):
        for day in range(3, 60):
            town, _ = abroad.plan_visit(stocked(), day, "Highmere", 3, 1, "none", "", "beatrix")
            town, _ = abroad.arrive(town, day)
            self.assertEqual(len({name.lower() for name in abroad.guests(town)}), 3)

    def test_a_hungry_guard_records_the_food_they_now_aim_for(self):
        town = enemy_of(stocked(store={"food": 0, "timber": 0, "coins": 0}), 3)
        town = town.with_person(replace(town.person("Ada"), items={}))
        after = self.live(town, work=lambda role, prompt: "defend the town" if role.startswith("You are Ada,") else "rest")
        mind = after.society["minds"]["Ada"]
        self.assertIn(f"Now aim for {mind['reserve']} food", str(mind))

    def test_an_untold_threat_shows_nowhere(self):
        town = self.live(stocked(), "Delegates!", **VISIT, **RUDE, opinion=-2)
        self.assertFalse(abroad.towns(town)["Highmere"]["war"]["told"])
        self.assertNotIn("tribute", str(snapshot(town)))
        self.record.db.commit()
        for viewer in ("*", "Ada"):
            seen = observer.read(self.record, {"viewer": [viewer], "day": ["3"]})
            self.record.db.commit()         # reading keeps the record still until it is closed
            self.assertNotIn("tribute", str(seen))
        self.assertNotIn("abroad", observer.frame(self.record.db, 3, ""))
        town, _ = abroad.plan_visit(town, 4, "Highmere", 1, 1, "none", "")
        after = self.live(town, **KIND)
        self.assertNotIn("threatened", " ".join(role for role, _ in self.model.seen))
        self.assertEqual(self.texts("peace", 4), "")
        self.assertIsNone(abroad.towns(after)["Highmere"]["war"])

    def test_what_the_host_says_is_remembered_as_their_words(self):
        after = self.live(enemy_of(stocked(), 9), answer="refuse", speech="The Clerk proved Ben a thief.")
        sources = {e["source"] for e in after.society["minds"]["Cy"]["episodes"] if "does not pay" in e["text"]}
        self.assertEqual(sources, {"Kit said"})

    def test_a_beaten_guard_learns_that_guarding_hurt(self):
        for guards, success in ((("Ada",), False), (NAMES[:4], True)):
            after = self.live(enemy_of(stocked(), 3), work=lambda role, prompt: "defend the town" if role.split(",")[0].removeprefix("You are ") in guards else "rest")
            row = [d for d in after.society["minds"]["Ada"]["history"] + after.society["minds"]["Ada"]["decisions"] if d.get("action") == "defend the town"][-1]
            self.assertEqual(row["success"], success)


class War(AbroadTests):
    def test_a_snub_brings_a_threat_the_next_morning_and_days_of_grace(self):
        town = self.live(stocked(), "Delegates!", **VISIT, **RUDE, opinion=-2)
        war = abroad.towns(town)["Highmere"]["war"]
        self.assertFalse(war["told"])
        self.assertEqual(self.texts("threat", 3), "")
        town = self.live(town)
        self.assertIn("A messenger rides in from Highmere", self.texts("threat", 4))
        first = abroad.towns(town)["Highmere"]["war"]["next"]
        self.assertEqual(first, 7)
        for day in (5, 6):
            town = self.live(town)
            self.assertEqual(self.texts("raid", day), "")
        while town.day < 9 and not self.texts("raid", town.day):
            town = self.live(town)
        self.assertIn("Nobody stands guard", self.texts("raid", town.day))
        self.assertGreaterEqual(town.day, first)
        self.assertIn("TONIGHT", self.texts("threat", town.day))

    def test_the_store_can_buy_peace(self):
        town = self.live(enemy_of(stocked(), 9), answer="pay 11 food")
        self.assertIsNone(abroad.towns(town)["Highmere"]["war"])
        self.assertIn("makes peace", self.texts("peace", 3))
        self.assertEqual(abroad.raid_by(replace(town, day=9), 9), None)

    def test_an_empty_store_cannot_pay(self):
        town = enemy_of(stocked(store={"food": 3, "timber": 2, "coins": 0}), 9)
        self.assertEqual(delegate_prompts.threat_task(town, "Ada", "leader", "Highmere")[1]["answer"]["enum"], ["refuse"])

    def raided(self, guards, health=10, warned=True):
        town = enemy_of(stocked(day=3), 3)
        town = replace(town, people=tuple(replace(p, health=health) for p in town.people))
        return abroad.raid(town, "Highmere", list(guards), [] if warned else list(guards))

    def test_enough_guards_hold_and_too_few_do_not(self):
        need = abroad.raiders(stocked())
        town, held, loot, hurt, dead = self.raided(NAMES[:need])
        self.assertEqual((held, loot, set(hurt.values()), dead), (True, {}, {1}, []))
        town, held, loot, hurt, dead = self.raided(NAMES[:1])
        self.assertEqual((held, loot, hurt), (False, {"food": 6, "timber": 6}, {"Ada": 3}))
        self.assertEqual(town.store["food"], 54)

    def test_a_raid_kills_only_a_guard_who_was_warned(self):
        town, *_, dead = self.raided(NAMES[:1], health=3)
        self.assertEqual([p.name for p in dead], ["Ada"])
        self.assertEqual(town.dead[-1][3], "the raid from Highmere")
        town, *_, dead = self.raided(NAMES[:1], health=3, warned=False)
        self.assertEqual((dead, town.person("Ada").health), ([], 1))

    def test_a_weak_guard_is_warned_that_morning_and_can_die(self):
        town = enemy_of(stocked(), 3)
        town = replace(town, people=tuple(replace(p, health=2 if p.name == "Ada" else 10) for p in town.people))
        after = self.live(town, work=lambda role, prompt: "defend the town" if role.startswith("You are Ada,") else "rest")
        self.assertIn("Ada could die TODAY if they stand guard", self.texts("warning", 3))
        self.assertIsNone(after.person("Ada"))
        self.assertIn("Ada the farmer has died of the raid from Highmere", self.texts("death", 3))

    def test_no_raid_on_a_day_off_or_while_their_delegates_are_here(self):
        town = enemy_of(stocked(day=9), 3)
        off = next(day for day in range(1, 40) if abroad.is_day_off(day))
        self.assertIsNone(abroad.raid_by(town, off))
        town, _ = abroad.plan_visit(town, 9, "highmere", 1, 1, "none", "")
        town, _ = abroad.arrive(town, 9)
        self.assertIsNone(abroad.raid_by(town, 9))
        self.assertEqual(list(abroad.towns(town)), ["Highmere"])

    def test_three_raids_and_then_they_go_home(self):
        town = enemy_of(stocked(day=3), 3)
        for _ in range(3):
            town, *_ = abroad.raid(town, "Highmere", [], [])
        self.assertIsNone(abroad.towns(town)["Highmere"]["war"])

    def test_guarding_is_only_a_job_on_the_day_of_a_raid(self):
        for town, there in ((enemy_of(stocked(day=3), 3), True), (enemy_of(stocked(day=3), 4), False), (stocked(day=3), False)):
            town = mind.prepare(town)
            self.assertEqual("defend the town" in possible_work(town.people[0], town, "clear"), there)
            self.assertEqual("defend the town" in prompts.orders_task(town, ["Ada", "Ben"])[1]["job_1"]["enum"], there)


class Shorten(unittest.TestCase):
    def test_long_text_ends_on_a_whole_sentence(self):
        text = "Day 1: Odo built. Day 2: Corin and Maren argued for hours about timber."
        self.assertEqual(shorten(text, 30), "Day 1: Odo built.")
        self.assertEqual(shorten(text, 200), text)
        self.assertEqual(shorten("one two three four five", 12), "one two…")
        self.assertEqual(shorten("It cost 3.5 coins and more and more", 14), "It cost 3.5…")
        for longest in range(8, 70):
            self.assertLessEqual(len(shorten(text, longest)), longest)


class LongRecord(AbroadTests):
    def test_a_long_town_record_is_asked_for_again_and_never_cut_mid_sentence(self):
        town = stocked()
        town = replace(town, law=replace(town.law, posts={"secretary": ("Ben", "Scribe")}))
        after = self.live(town, record="Odo built a wall today. " * 60)
        self.assertTrue(after.chronicle.endswith("today."))
        self.assertLessEqual(len(after.chronicle), prompts.LONGEST_RECORD)
        self.assertGreater(len(after.chronicle), 700)


if __name__ == "__main__":
    unittest.main()
