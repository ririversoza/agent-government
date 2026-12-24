import unittest
from dataclasses import replace

from town.danger import find_dangers
from town.people import starting_town, welcome_newcomers
from town.weather import DAYS_PER_SEASON, WEATHER, day_luck, plan_weather, season_of, weather_for
from town.sickness import dawn
from town.work import REST, Work, live_day, makes, possible_work, trade
from town.world import COOKING_TIMBER, STORE, Law

LUCKY = staticmethod(lambda: 1.0)


def town_with(**changes):
    """The starting town with Odo changed."""
    town = starting_town()
    return town.with_person(replace(town.person("Odo"), **changes))


def sensible(person, town, weather):
    """A simple cooperative player used to check that the town can survive."""
    jobs = possible_work(person, town, weather)
    wood = town.store["timber"] + sum(p.items["timber"] for p in town.people)
    a_night = COOKING_TIMBER * len(town.people)
    if (person.items["timber"] < COOKING_TIMBER and town.store["timber"] < a_night) or (person.job == "builder" and wood < 3 * a_night):
        return Work("cut timber")
    weak = min(town.people, key=lambda p: p.health)
    food = sum(p.items["food"] for p in town.people) + town.store["food"]
    if weak.health <= 5 and Work("heal", weak.name).label(person.name) in jobs:
        return Work("heal", weak.name)
    if person.job == "builder" and food > 8:
        for label, (work, _) in jobs.items():
            if work.kind in ("shelter", "improve the fields"):
                return work
        return Work("cut timber")
    if person.job == "doctor" and food > 14 and person.items["herbs"] < 4:
        return Work("gather herbs")
    return max((Work("farm"), Work("forage")), key=lambda w: int(jobs[w.label(person.name)][1].split()[1]))


def play(days, choose, law, seed=1):
    town, deaths, unwarned = replace(starting_town(seed), law=law), 0, 0
    for day in range(1, days + 1):
        town, _ = welcome_newcomers(town, day)
        weather = weather_for(town, day)
        town, _ = dawn(replace(town, day=day, weather=weather), day)
        warned = {d.name for d in find_dangers(town, weather)}
        town, reports, _ = live_day(town, weather, {p.name: choose(p, town, weather) for p in town.people},
                                    day_luck(seed, day).random)
        died = {r.name for r in reports if r.died}
        deaths += len(died)
        unwarned += len(died - warned)
        assert min([n for p in town.people for n in p.items.values()] + list(town.store.values())) >= 0
    return town, deaths, unwarned


class Balance(unittest.TestCase):
    SHARING = Law("Wren", "Share", food_share=3, timber_share=2)

    def test_a_cooperative_town_goes_on_for_years_and_every_death_was_warned(self):
        for seed in range(5):
            _, deaths, unwarned = play(1000, sensible, self.SHARING, seed)
            self.assertLess(deaths, 60, seed)      # cooking takes a third of a tiny town's work, so it is a hard life
            self.assertEqual(unwarned, 0)

    def test_a_lazy_town_keeps_dying_but_the_story_goes_on_and_every_death_was_warned(self):
        town, deaths, unwarned = play(1000, lambda *_: REST, Law("x", "x"))
        self.assertGreater(deaths, 50)
        self.assertEqual((unwarned, town.day), (0, 1000))


class Dying(unittest.TestCase):
    def test_hunger_hurts_and_kills(self):
        town, reports, _ = live_day(town_with(items={"food": 0}, health=2), "clear", {}, LUCKY)
        self.assertNotIn("Odo", town.names())
        self.assertEqual(town.dead[0][3], "hunger")
        self.assertTrue(next(r for r in reports if r.name == "Odo").died)

    def test_the_dead_leave_their_things_to_the_store(self):
        town, _, _ = live_day(town_with(items={"food": 0, "timber": 5}, health=1), "clear", {}, LUCKY)
        self.assertEqual(town.store["timber"], 5)

    def test_storm_hurts_without_shelter_and_frost_burns_timber(self):
        after, _, _ = live_day(town_with(shelter=True), "storm", {}, LUCKY)
        self.assertEqual([p.health for p in after.people], [7, 10, 7])
        after, _, _ = live_day(starting_town(), "frost", {}, LUCKY)
        self.assertEqual([p.health for p in after.people], [10, 10, 10])       # the cooking fire keeps them warm
        self.assertEqual(after.person("Odo").items["timber"], 8)
        after, _, _ = live_day(town_with(items={"food": 0, "timber": 1}), "frost", {}, LUCKY)
        self.assertEqual((after.person("Odo").health, after.person("Odo").items["timber"]), (8, 0))      # hungry, not cold
        after, _, _ = live_day(town_with(items={"food": 5, "timber": 0}), "frost", {}, LUCKY)
        self.assertEqual(after.person("Odo").health, 6)

    def test_healing_can_save_a_life(self):
        works = {"Wren": Work("heal", "Odo")}
        after, _, _ = live_day(town_with(items={"food": 0}, health=2), "clear", works, LUCKY)
        self.assertEqual(after.person("Odo").health, 4)


class Warnings(unittest.TestCase):
    def test_hunger_and_weather_warnings(self):
        [danger] = find_dangers(town_with(items={"food": 0, "timber": 0}, health=3), "clear")
        self.assertEqual((danger.name, danger.today, danger.hunger, danger.weather), ("Odo", False, True, None))
        [danger] = find_dangers(town_with(health=3), "storm")
        self.assertEqual((danger.today, danger.hunger, danger.weather), (True, False, "storm"))
        self.assertIn("a shelter", danger.text())

    def test_healthy_people_get_no_warning(self):
        self.assertEqual(find_dangers(starting_town(), "clear"), [])

    def test_nothing_grows_in_a_flood_but_people_can_still_forage(self):
        town = replace(starting_town(), fields=3)
        self.assertEqual([makes(p, "farm", town, "flood") for p in town.people], [0, 0, 0])
        self.assertEqual(makes(town.person("Wren"), "forage", town, "flood"), 2)
        self.assertNotIn("flood", {weather_for(starting_town(s), d) for s in range(5) for d in range(80)})    # only if announced

    def test_an_announced_flood_can_last_six_days(self):
        town = plan_weather(starting_town(), "flood", 2, 6)
        self.assertEqual([weather_for(town, d) for d in range(2, 8)], ["flood"] * 6)
        self.assertNotEqual(weather_for(replace(town, weather="flood", day=8), 8), "flood")

    def test_a_secret_storm_tomorrow_does_not_leak_into_todays_warning(self):
        weak = town_with(health=3)
        self.assertEqual(find_dangers(weak, "clear"), find_dangers(plan_weather(weak, "storm", 1, 3), "clear"))


class Weather(unittest.TestCase):
    def test_seasons_turn_for_ever(self):
        self.assertEqual([season_of(d) for d in (1, 11, 21, 31, 41)], ["spring", "summer", "autumn", "winter", "spring"])

    def test_the_clerks_plan_beats_nature_and_then_ends(self):
        town = plan_weather(starting_town(), "drought", 2, 2)
        self.assertEqual([weather_for(town, d) for d in (2, 3)], ["drought", "drought"])
        for seed in range(50):      # an announced two-day storm lasts two days
            stormy = replace(plan_weather(starting_town(seed), "storm", 2, 2), weather="storm")
            self.assertNotEqual(weather_for(stormy, 4), "storm")
        self.assertEqual(dict(plan_weather(town, "rain", 3, 1).planned), {2: "drought", 3: "rain"})
        self.assertEqual(plan_weather(replace(town, day=9), "rain", 10, 1).planned, ((10, "rain"),))

    def test_a_replayed_day_has_the_same_weather(self):
        self.assertEqual(*[[weather_for(starting_town(), d) for d in range(60)] for _ in range(2)])
        self.assertEqual({weather_for(starting_town(), d) for d in range(4 * DAYS_PER_SEASON)}, set(WEATHER) - {"flood"})


class Sharing(unittest.TestCase):
    def test_shares_leave_todays_meal(self):
        town = replace(town_with(items={"food": 3, "timber": 3}), law=Law("x", "x", food_share=3, timber_share=3))
        _, _, given = live_day(town, "clear", {}, LUCKY)
        self.assertEqual(given["Odo"], {"food": 1, "timber": 1})

    def test_a_givers_only_store_turns_others_away(self):
        hungry = replace(town_with(items={"food": 0, "timber": 2, "coins": 9}), store={"food": 9}, law=Law("x", "x", store_for="givers"))
        self.assertEqual(live_day(hungry, "clear", {}, LUCKY)[0].person("Odo").health, 8)
        giver = hungry.with_person(replace(hungry.person("Odo"), given=1))
        self.assertEqual(live_day(giver, "clear", {}, LUCKY)[0].person("Odo").health, 10)


class Trading(unittest.TestCase):
    def test_swap_gift_and_refusals(self):
        town = trade(starting_town(), "Odo", "Tamsin", {"timber": 3}, {"food": 4})
        self.assertEqual((town.person("Odo").items["food"], town.person("Tamsin").items["timber"]), (10, 7))
        self.assertEqual(trade(town, "Odo", STORE, {"food": 1}, {}).store["food"], 1)
        for give, get, to in (({"food": 99}, {}, "Wren"), ({"food": 1}, {"herbs": 99}, "Wren"), ({"food": -1}, {}, "Wren"),
                              ({"food": 1}, {}, "Ghost"), ({"food": 1}, {}, "Odo"), ({"food": 1}, {"food": 1}, STORE)):
            with self.subTest((give, get, to)), self.assertRaises(ValueError):
                trade(starting_town(), "Odo", to, give, get)

    def test_work_that_became_impossible_turns_into_rest(self):
        _, reports, _ = live_day(town_with(items={"food": 5}), "clear", {"Odo": Work("shelter", "Odo")}, LUCKY)
        self.assertIn("could not build their own shelter", next(r.did for r in reports if r.name == "Odo"))

    def test_burning_your_last_timber_on_a_frost_day_is_pointed_out(self):
        town = town_with(items={"food": 5, "timber": 1})
        self.assertIn("DANGER", possible_work(town.person("Odo"), town, "frost")["make tools"][1])
        self.assertIn("cooking tonight takes 2", possible_work(town.person("Odo"), town, "clear")["make tools"][1])
        town = town_with(items={"food": 5, "timber": 3})
        self.assertNotIn("DANGER", possible_work(town.person("Odo"), town, "frost")["make tools"][1])
